"""The data access boundary: the only way to the client systems and the agents.

    CLAIMSENSE_JWT_PUBLIC_KEY=local_public.pem uvicorn api:create_app --factory

Every request passes through one gate before any handler: verify the token, check entitlement, write the
audit record. A path that is not in ROUTES is refused or answered 404 there, so a new handler cannot be
reached without being listed, with the action it is checked and audited as. The one request served without
a token is GET /, the adjuster page: a fixed file with no claim data, audited like the rest (ADR-015).
"""
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError

import _paths  # noqa: F401
import contracts as c
from grounding import load_corpus
from judge import Judge
from pipeline import adjudicate

import access
import audit
import telemetry
from auth import User, Verifier, load_users
from stores import ClientSystems, Conflict, Draft, Drafts, default_drafts

_CLAIM = r"/claims/(?P<claim_id>CLM-[0-9]{1,10})"
ROUTES = [  # method, path, action
    ("GET", re.compile("/claims"), "LIST_CLAIMS"),
    ("GET", re.compile(_CLAIM), "READ_CLAIM"),
    ("POST", re.compile(_CLAIM + "/adjudicate"), "ADJUDICATE"),
    ("POST", re.compile(_CLAIM + "/confirm"), "CONFIRM"),
    ("POST", re.compile(_CLAIM + "/senior-approval"), "SENIOR_APPROVE"),
]


class Verdict(BaseModel):
    """What the adjuster sends. Who they are comes from the token, never from this body."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    draft_idempotency_key: str
    confirmed_outcome: c.DecisionOutcome
    confirmed_net_payout: Optional[float] = None


def _error(status: int, request_id: str, error: str) -> JSONResponse:
    return JSONResponse({"request_id": request_id, "error": error}, status_code=status)


def load_key_secret(client=None) -> None:
    """On AWS the provider key is read from Secrets Manager, so it is not in the function's settings."""
    name = os.environ.get("CLAIMSENSE_KEY_SECRET")
    if not name or os.environ.get("CLAIMSENSE_JUDGE") == "off":
        return
    try:
        if client is None:
            import boto3
            client = boto3.client("secretsmanager")
        os.environ["ANTHROPIC_API_KEY"] = client.get_secret_value(SecretId=name)["SecretString"].strip()
    except Exception as e:  # stay up without the model: every claim goes to manual review
        logging.getLogger("claimsense.api").warning("no provider key from %s: %s", name, type(e).__name__)


def page_html() -> str:
    """The adjuster page, told how to sign in. A Cognito client ID is public by design."""
    pool, client = os.environ.get("CLAIMSENSE_COGNITO_POOL"), os.environ.get("CLAIMSENSE_COGNITO_CLIENT")
    config = {"region": pool.split("_")[0], "client_id": client} if pool else None
    return (Path(__file__).resolve().parent / "page.html").read_text().replace("__CONFIG__", json.dumps(config))


def default_judge() -> Optional[Judge]:
    """The real agents, unless switched off (CLAIMSENSE_JUDGE=off) or there is no provider key."""
    load_key_secret()
    keys = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY")
    if os.environ.get("CLAIMSENSE_JUDGE") == "off" or not any(os.environ.get(k) for k in keys):
        return None  # kill switch: the pipeline answers MANUAL_REVIEW
    from agents_sdk import SdkJudge
    return SdkJudge()


def create_app(*, verifier: Verifier | None = None, users: dict[str, User] | None = None,
               systems: ClientSystems | None = None, judge: Judge | None | str = "default",
               drafts: Drafts | None = None, sink: audit.Sink = audit.stdout_sink,
               request_sink: audit.Sink = audit.stdout_sink) -> FastAPI:
    verifier = verifier or Verifier.from_env()
    users = load_users() if users is None else users
    systems = systems or ClientSystems()
    model_expected = judge == "default" and os.environ.get("CLAIMSENSE_JUDGE") == "on"
    judge = default_judge() if judge == "default" else judge
    drafts = default_drafts() if drafts is None else drafts
    corpus = load_corpus()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.middleware("http")
    async def logged(request: Request, call_next):
        """Time every request, refused or not, and write its log line. The gate runs inside."""
        request.state.request_id, request.state.action = str(uuid.uuid4()), "UNKNOWN_ROUTE"
        request.state.resource, request.state.metrics = f"route:{request.method} {request.url.path}", {}
        start, status = time.monotonic(), 500
        try:
            response = await gate(request, call_next)
            status = response.status_code
            return response
        finally:
            request_sink(telemetry.request_line(
                request_id=request.state.request_id, action=request.state.action, resource=request.state.resource,
                status=status, milliseconds=(time.monotonic() - start) * 1000, extra=request.state.metrics))

    async def gate(request: Request, call_next):
        request_id = request.state.request_id
        method, path = request.method, request.url.path
        action, claim_id = "UNKNOWN_ROUTE", None
        for m, pattern, name in ROUTES:
            match = pattern.fullmatch(path)
            if m == method and match:
                action, claim_id = name, match.groupdict().get("claim_id")
                break
        resource = f"claim:{claim_id}" if claim_id else f"route:{method} {path}"
        request.state.action, request.state.resource = action, resource
        if method == "GET" and path == "/":  # the page holds no claim data
            request.state.action = "LOAD_PAGE"
            audit.write(sink, request_id=request_id, user_id="anonymous", role=None, action="LOAD_PAGE",
                        resource=resource, reason=None)
            return await call_next(request)
        record = dict(request_id=request_id, action=action, resource=resource)

        subject = verifier.subject(request.headers.get("authorization"))
        user = users.get(subject) if subject else None
        if user is None:  # no token, a bad token, or a user who has been removed
            audit.write(sink, user_id=subject or "anonymous", role=None, reason="NO_VALID_TOKEN", **record)
            return _error(401, request_id, "NO_VALID_TOKEN")

        reason = None
        if claim_id:
            # Only a senior adjuster's access depends on the workflow state.
            draft = drafts.get(claim_id) if user.role == "senior_adjuster" else None
            awaiting = draft is not None and (draft.status == "AWAITING_SENIOR_APPROVAL"
                                              or draft.senior_approver == user.user_id)
            reason = access.refusal(user, action, claim_id, awaiting)
        audit.write(sink, user_id=user.user_id, role=user.role, reason=reason, **record)
        if reason:  # the same body for a claim that is not yours and a claim that does not exist
            return JSONResponse(c.AccessRefused(request_id=request_id).model_dump(), status_code=403)
        if action == "UNKNOWN_ROUTE":
            return _error(404, request_id, "NOT_FOUND")

        request.state.context = c.RequestContext(request_id=request_id, user_id=user.user_id, role=user.role)
        return await call_next(request)

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict):
        return _error(409, request.state.context.request_id, "CHANGED_TRY_AGAIN")

    page = page_html()

    @app.get("/")
    async def adjuster_page():
        return HTMLResponse(page, headers={
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                       "connect-src 'self' https://cognito-idp.us-east-1.amazonaws.com; "
                                       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

    @app.get("/claims")
    async def list_claims(request: Request):
        """The claim IDs this user may open, with the state of any draft. No claim data."""
        context = request.state.context
        user = users[context.user_id]
        found = drafts.all()
        ids = systems.claim_ids()
        if user.role == "senior_adjuster":  # the same rule as the gate
            ids = [i for i in ids if i in found and (found[i].status == "AWAITING_SENIOR_APPROVAL"
                                                     or found[i].senior_approver == user.user_id)]
        else:
            ids = [i for i in ids if access.refusal(user, "READ_CLAIM", i, False) is None]
        return {"request_id": context.request_id, "user_id": user.user_id, "role": user.role,
                "claims": [{"claim_id": i, "status": found[i].status if i in found else None} for i in ids]}

    def draft_view(draft: Draft) -> dict:
        return {"idempotency_key": draft.key, "status": draft.status,
                "adjudication": draft.response.model_dump(mode="json"),
                "confirmed_outcome": draft.outcome, "confirmed_net_payout": draft.payout}

    @app.get("/claims/{claim_id}")
    async def read_claim(claim_id: str, request: Request):
        claim = systems.claim(claim_id)
        if claim is None:
            return _error(404, request.state.context.request_id, "NOT_FOUND")
        draft = drafts.get(claim_id)
        return {"request_id": request.state.context.request_id,
                "claim": claim.model_dump(mode="json"),
                "policy": systems.policy(claim.policy_id).model_dump(mode="json"),
                "documents": [d.model_dump(mode="json") for d in systems.documents(claim_id)],
                "draft": draft_view(draft) if draft else None}

    @app.post("/claims/{claim_id}/adjudicate")
    async def run(claim_id: str, request: Request):
        request_id = request.state.context.request_id
        claim = systems.claim(claim_id)
        if claim is None:
            return _error(404, request_id, "NOT_FOUND")
        policy, documents = systems.policy(claim.policy_id), systems.documents(claim_id)
        key = c.make_idempotency_key(claim, policy, documents)

        def kept() -> Optional[dict]:
            """Same inputs keep the first draft. An unconfirmed fallback may be replaced by a retry."""
            old = drafts.get(claim_id)
            if old and old.key == key and (old.status != "DRAFT" or old.response.decided_by != "DETERMINISTIC_FALLBACK"):
                return {"request_id": request_id, "write_status": "DUPLICATE_IGNORED", **draft_view(old)}
            return None

        if first := kept():  # do not pay for the model again
            return first
        started = time.monotonic()
        result = await adjudicate(claim, policy, documents, corpus, judge)
        request.state.metrics.update(telemetry.adjudication(result, time.monotonic() - started, model_expected))
        if first := kept():  # another request finished, and may have been confirmed, while the model ran
            return first
        old = drafts.get(claim_id)
        draft = Draft(key, result.response, version=old.version if old else 0)
        drafts.put(claim_id, draft)
        return {"request_id": request_id, "write_status": "CREATED", **draft_view(draft)}

    async def verdict_for(claim_id: str, request: Request, senior: bool):
        """Validate a confirmation against the current draft. Returns (draft, request) or an error response."""
        context = request.state.context
        try:
            body = Verdict.model_validate_json(await request.body())
        except ValidationError:
            return _error(422, context.request_id, "INVALID_REQUEST")
        draft = drafts.get(claim_id)
        if draft is None or draft.key != body.draft_idempotency_key:
            return _error(409, context.request_id, "NO_MATCHING_DRAFT")
        try:
            write = c.ConfirmationWriteRequest(
                context=context, claim_id=claim_id,
                first_approver_id=draft.first_approver if senior else None, **body.model_dump())
        except ValidationError:
            return _error(422, context.request_id, "INVALID_REQUEST")
        return draft, write

    def recorded(claim_id: str, status: str) -> dict:
        return c.ConfirmationWriteResponse(claim_id=claim_id, status=status,
                                           recorded_at=datetime.now(timezone.utc)).model_dump(mode="json")

    @app.post("/claims/{claim_id}/confirm")
    async def confirm(claim_id: str, request: Request):
        checked = await verdict_for(claim_id, request, senior=False)
        if isinstance(checked, JSONResponse):
            return checked
        draft, write = checked
        if draft.status != "DRAFT":
            if draft.first_approver == write.context.user_id:
                return recorded(claim_id, "DUPLICATE_IGNORED")
            return _error(409, write.context.request_id, "ALREADY_CONFIRMED")
        draft.first_approver = write.context.user_id
        draft.outcome, draft.payout = write.confirmed_outcome, write.confirmed_net_payout
        # ADR-005: the limit applies to what the adjuster confirmed, including an override to approve.
        senior = c.needs_senior_approval(draft.outcome, draft.payout)
        draft.status = "AWAITING_SENIOR_APPROVAL" if senior else "FINAL"
        drafts.put(claim_id, draft)
        return recorded(claim_id, draft.status)

    @app.post("/claims/{claim_id}/senior-approval")
    async def senior_approval(claim_id: str, request: Request):
        """To approve, send APPROVE with the amount. To reject, send the outcome that should stand instead."""
        checked = await verdict_for(claim_id, request, senior=True)
        if isinstance(checked, JSONResponse):
            return checked
        draft, write = checked
        if draft.status == "FINAL":
            return recorded(claim_id, "DUPLICATE_IGNORED")
        draft.senior_approver = write.context.user_id
        draft.outcome, draft.payout = write.confirmed_outcome, write.confirmed_net_payout
        draft.status = "FINAL"
        drafts.put(claim_id, draft)
        return recorded(claim_id, "FINAL")

    return app
