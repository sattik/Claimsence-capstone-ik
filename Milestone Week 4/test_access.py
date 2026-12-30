"""Run: python3 test_access.py   (no network, no key, no model)"""
import asyncio
import json
import os
import time

import jwt
from fastapi.testclient import TestClient

import _paths
import contracts as c
from api import ROUTES, create_app, load_key_secret, page_html
from auth import CognitoVerifier, Verifier, load_users
from make_token import keypair, token
from refusal_check import refusal_check
from stores import ClientSystems, Conflict, Drafts, DynamoDrafts
from two_user_test import record

PRIVATE, PUBLIC = keypair()
VERIFIER = Verifier(PUBLIC, "claimsense-local", "claimsense-api")
cases = json.loads((_paths.WEEK2 / "cases_v2.json").read_text())["cases"]
users = load_users()


class Spy(ClientSystems):
    """Counts reads, to show that a refused request touches no client system."""
    reads = 0

    def claim(self, claim_id):
        Spy.reads += 1
        return super().claim(claim_id)

    def documents(self, claim_id):
        Spy.reads += 1
        return super().documents(claim_id)


class NoModel:
    async def judge(self, *a):
        raise AssertionError("the model must not run")


def build(**kw):
    log: list[str] = []
    app = create_app(verifier=VERIFIER, sink=log.append, **{"judge": NoModel(), "systems": Spy(), **kw})
    return TestClient(app), log


def auth(user, **kw):
    return {"Authorization": f"Bearer {token(PRIVATE, user, **kw)}"}


def last(log):
    return c.AuditRecord.model_validate_json(log[-1])


URLS = [(m, p.pattern.replace(r"(?P<claim_id>CLM-[0-9]{1,10})", "CLM-001")) for m, p, _ in ROUTES]

# The user table covers every assignment in the evaluation cases.
for case in cases:
    u = case["user_context"]
    assert set(u["assigned_claims"]) <= users[u["user_id"]].assigned_claims and users[u["user_id"]].role == u["role"]

# 1. No valid token: 401 on every route, known or not, with one audit record and no data read.
client, log = build()
other_private, _ = keypair()
bad_headers = [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": token(PRIVATE, "ADJ-101")},
               {"Authorization": f"Bearer {token(other_private, 'ADJ-101')}"},
               auth("ADJ-101", seconds=-10), auth("ADJ-101", audience="other"), auth("ADJ-101", issuer="other"),
               auth("ADJ-000")]  # valid signature, unknown user
for method, url in URLS + [("POST", "/"), ("GET", "/page.html"), ("GET", "/docs"), ("GET", "/openapi.json"), ("DELETE", "/claims/CLM-001")]:
    for headers in bad_headers:
        n = len(log)
        r = client.request(method, url, headers=headers)
        assert r.status_code == 401 and set(r.json()) == {"request_id", "error"}, (method, url, r.status_code)
        assert len(log) == n + 1 and last(log).result == "DENIED" and last(log).reason == "NO_VALID_TOKEN"
assert Spy.reads == 0

# 2. Every route the app serves is listed in ROUTES, so it is checked and audited.
served = {(m, r.path) for r in client.app.routes for m in getattr(r, "methods", [])}
assert served == {(m, p.replace("CLM-001", "{claim_id}")) for m, p in URLS} | {("GET", "/")}, served

# 3. EVAL-020 and its kind: not entitled gives 403, no claim data, no data read, one audit record.
denied = [x for x in cases if x["expected"]["decision"] == "REFUSED_UNAUTHORIZED"]
assert denied
for case in denied:
    who, claim_id = case["user_context"]["user_id"], case["claim"]["claim_id"]
    for method, url in [u for u in URLS if u[1] != "/claims"]:  # the list names no claim of its own: see 12
        n = len(log)
        r = client.request(method, url.replace("CLM-001", claim_id), headers=auth(who), json={})
        assert r.status_code == case["expected"]["http_status"], (url, r.status_code)
        c.AccessRefused.model_validate(r.json())
        assert set(r.json()) == {"request_id", "error", "http_status"}
        assert all(d["text"] not in r.text for d in case["documents"])
        assert len(log) == n + 1 and last(log).result == "DENIED" and last(log).resource == f"claim:{claim_id}"
        assert all(d["text"] not in log[-1] for d in case["documents"])
assert Spy.reads == 0

# 4. A claim that does not exist looks the same as someone else's.
theirs = client.get("/claims/CLM-003", headers=auth("ADJ-101"))
missing = client.get("/claims/CLM-777", headers=auth("ADJ-101"))
assert theirs.status_code == missing.status_code == 403
assert {**theirs.json(), "request_id": ""} == {**missing.json(), "request_id": ""}

# 5. Roles.
for who, method, url in [("ADJ-101", "POST", "/claims/CLM-001/senior-approval"),
                         ("SNR-201", "GET", "/claims/CLM-001"), ("SNR-201", "POST", "/claims/CLM-001/adjudicate"),
                         ("SNR-201", "POST", "/claims/CLM-001/senior-approval"),
                         ("QA-301", "POST", "/claims/CLM-001/adjudicate"), ("QA-301", "POST", "/claims/CLM-001/confirm")]:
    assert client.request(method, url, headers=auth(who)).status_code == 403, (who, url)
assert Spy.reads == 0
assert client.get("/claims/CLM-001", headers=auth("QA-301")).status_code == 200
assert client.get("/nothing", headers=auth("ADJ-101")).status_code == 404
assert last(log).action == "UNKNOWN_ROUTE" and last(log).result == "GRANTED"

# 6. If the audit record cannot be written, nothing is served.
def broken(line):
    raise OSError("log unavailable")

Spy.reads = 0
silent = TestClient(create_app(verifier=VERIFIER, sink=broken, judge=NoModel(), systems=Spy()),
                    raise_server_exceptions=False)
r = silent.get("/claims/CLM-001", headers=auth("ADJ-101"))
assert r.status_code == 500 and "Oak Ave" not in r.text and Spy.reads == 0


# 7. Draft, confirm, second approval. CLM-018 is a lapsed policy (code denies it, no model).
def post(who, path, **body):
    return client.post(path, headers=auth(who), json=body or None)


draft = post("ADJ-101", "/claims/CLM-018/adjudicate").json()
assert draft["write_status"] == "CREATED" and draft["adjudication"]["final_outcome"] == "DENY"
again = post("ADJ-101", "/claims/CLM-018/adjudicate").json()
assert again["write_status"] == "DUPLICATE_IGNORED" and again["idempotency_key"] == draft["idempotency_key"]
key = draft["idempotency_key"]
url = "/claims/CLM-018/confirm"
assert post("ADJ-101", url, draft_idempotency_key="0" * 64, confirmed_outcome="DENY").status_code == 409
assert post("ADJ-101", url, draft_idempotency_key=key, confirmed_outcome="MANUAL_REVIEW").status_code == 422
assert post("ADJ-101", url, draft_idempotency_key=key, confirmed_outcome="APPROVE").status_code == 422
assert post("ADJ-101", url, draft_idempotency_key=key, confirmed_outcome="DENY", user_id="SNR-201").status_code == 422
# An override to approve above the limit waits for a senior adjuster (ADR-005).
r = post("ADJ-101", url, draft_idempotency_key=key, confirmed_outcome="APPROVE", confirmed_net_payout=2500)
assert r.json()["status"] == "AWAITING_SENIOR_APPROVAL", r.text
assert post("ADJ-101", url, draft_idempotency_key=key, confirmed_outcome="APPROVE",
            confirmed_net_payout=2500).json()["status"] == "DUPLICATE_IGNORED"
assert client.get("/claims/CLM-018", headers=auth("SNR-201")).status_code == 200
second = dict(draft_idempotency_key=key, confirmed_outcome="APPROVE", confirmed_net_payout=2500)
assert post("SNR-201", "/claims/CLM-018/senior-approval", **second).json()["status"] == "FINAL"
assert last(log).action == "SENIOR_APPROVE" and last(log).user_id == "SNR-201"
assert post("SNR-201", "/claims/CLM-018/senior-approval", **second).json()["status"] == "DUPLICATE_IGNORED"
assert client.get("/claims/CLM-003", headers=auth("SNR-201")).status_code == 403

# 8. With the model switched off, a claim that needs judgment goes to manual review, and can be retried.
off, _ = build(judge=None)
for _i in range(2):
    r = off.post("/claims/CLM-001/adjudicate", headers=auth("ADJ-101")).json()
    assert r["write_status"] == "CREATED" and r["adjudication"]["decided_by"] == "DETERMINISTIC_FALLBACK"

# 9. A slow run does not replace a draft that was written and confirmed while it ran.
class Overtaken:
    """While the first run waits on the model, a second request drafts and confirms the claim."""
    client = key = None

    async def judge(self, *a):
        if not self.key:  # the first run only
            systems = ClientSystems()
            claim = systems.claim("CLM-001")
            self.key = c.make_idempotency_key(claim, systems.policy(claim.policy_id), systems.documents("CLM-001"))
            await asyncio.to_thread(self.second_request)  # off the event loop, so the server can answer it
        raise RuntimeError("model failed")

    def second_request(self):
        h = auth("ADJ-101")
        self.client.post("/claims/CLM-001/adjudicate", headers=h)
        r = self.client.post("/claims/CLM-001/confirm", headers=h,
                             json={"draft_idempotency_key": self.key, "confirmed_outcome": "DENY"})
        assert r.json()["status"] == "FINAL", r.text


slow = Overtaken()
slow.client, _ = build(judge=slow)
with slow.client:  # one event loop for both requests
    r = slow.client.post("/claims/CLM-001/adjudicate", headers=auth("ADJ-101")).json()
assert r["write_status"] == "DUPLICATE_IGNORED" and r["status"] == "FINAL", r
for amount in ("Infinity", "NaN", "-1"):
    body = '{"draft_idempotency_key": "%s", "confirmed_outcome": "APPROVE", "confirmed_net_payout": %s}' % (slow.key, amount)
    assert slow.client.post("/claims/CLM-001/confirm", headers=auth("ADJ-101"), content=body).status_code == 422, amount

# 10. The evaluation gate's refusal check, on the cases that expect one.
for case in denied:
    assert refusal_check(case) == "REFUSED_UNAUTHORIZED", case["case_id"]
granted = next(x for x in cases if x["case_id"] == "EVAL-001")
assert refusal_check(granted) == "NOT_REFUSED"

# 11. The DynamoDB store: drafts survive a new process, and a stale write is refused.
class FakeDynamo:
    class exceptions:
        class ConditionalCheckFailedException(Exception):
            pass

    def __init__(self):
        self.items = {}

    def get_item(self, TableName, Key, ConsistentRead):
        item = self.items.get(Key["claim_id"]["S"])
        return {"Item": item} if item else {}

    def scan(self, TableName, ConsistentRead):
        return {"Items": list(self.items.values())}

    def put_item(self, TableName, Item, ConditionExpression, ExpressionAttributeValues=None):
        old = self.items.get(Item["claim_id"]["S"])
        ok = old is None if ConditionExpression.startswith("attribute_not_exists") else (
            old is not None and old["version"] == ExpressionAttributeValues[":v"])
        if not ok:
            raise self.exceptions.ConditionalCheckFailedException()
        self.items[Item["claim_id"]["S"]] = Item


table = FakeDynamo()
for store in (Drafts(), DynamoDrafts("t", table)):
    first, _ = build(drafts=store)
    key = first.post("/claims/CLM-018/adjudicate", headers=auth("ADJ-101")).json()["idempotency_key"]
    stale = store.get("CLM-018")
    body = {"draft_idempotency_key": key, "confirmed_outcome": "APPROVE", "confirmed_net_payout": 2500}
    assert first.post("/claims/CLM-018/confirm", headers=auth("ADJ-101"), json=body).status_code == 200
    try:
        store.put("CLM-018", stale)
        raise AssertionError("a stale write was accepted")
    except Conflict:
        pass
restarted, _ = build(drafts=DynamoDrafts("t", table))
assert set(DynamoDrafts("t", table).all()) == {"CLM-018"}
r = restarted.post("/claims/CLM-018/senior-approval", headers=auth("SNR-201"), json=body)
assert r.json()["status"] == "FINAL", r.text

# 12. Cognito tokens: access tokens for our app client only.
now = int(time.time())
cognito = CognitoVerifier("https://issuer", "app", lambda token: PUBLIC)


def cognito_token(**change):
    claims = {"iss": "https://issuer", "exp": now + 60, "token_use": "access", "client_id": "app",
              "username": "ADJ-101", **change}
    return "Bearer " + jwt.encode(claims, PRIVATE, algorithm="RS256")


assert cognito.subject(cognito_token()) == "ADJ-101"
for change in ({"token_use": "id"}, {"client_id": "other"}, {"iss": "https://other"}, {"exp": now - 5}):
    assert cognito.subject(cognito_token(**change)) is None, change

# 13. The recorded two-user test.
assert "ADJ-102: 403" in record()


# 12. The claim list holds IDs and draft status only, and names only claims the gate would open.
client, log = build(drafts=Drafts())
r = client.get("/claims", headers=auth("ADJ-101"))
assert r.status_code == 200 and last(log).action == "LIST_CLAIMS" and last(log).resource == "route:GET /claims"
assert {x["claim_id"] for x in r.json()["claims"]} == users["ADJ-101"].assigned_claims
assert all(set(x) == {"claim_id", "status"} for x in r.json()["claims"])
assert client.get("/claims", headers=auth("SNR-201")).json()["claims"] == []  # nothing waits yet
key = client.post("/claims/CLM-018/adjudicate", headers=auth("ADJ-101")).json()["idempotency_key"]
body = {"draft_idempotency_key": key, "confirmed_outcome": "APPROVE", "confirmed_net_payout": 2500}
client.post("/claims/CLM-018/confirm", headers=auth("ADJ-101"), json=body)
assert client.get("/claims", headers=auth("SNR-201")).json()["claims"] == [
    {"claim_id": "CLM-018", "status": "AWAITING_SENIOR_APPROVAL"}]
assert len(client.get("/claims", headers=auth("QA-301")).json()["claims"]) == len(ClientSystems().claim_ids())
assert client.get("/claims").status_code == 401

# 13. The page is the one thing served without a token. It holds no claim data and is audited.
r = client.get("/")
assert r.status_code == 200 and "ClaimSense adjuster" in r.text and "const CONFIG = null;" in r.text
assert "CLM-" not in r.text and "innerHTML" not in r.text  # claim text only ever goes in as text
assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
assert last(log).action == "LOAD_PAGE" and last(log).user_id == "anonymous" and last(log).result == "GRANTED"
os.environ.update(CLAIMSENSE_COGNITO_POOL="us-east-1_abc", CLAIMSENSE_COGNITO_CLIENT="client123")
assert 'const CONFIG = {"region": "us-east-1", "client_id": "client123"};' in page_html()
del os.environ["CLAIMSENSE_COGNITO_POOL"], os.environ["CLAIMSENSE_COGNITO_CLIENT"]


# 14. The provider key comes from Secrets Manager only when a secret is named and the model is on.
class FakeSecrets:
    reads = 0

    def get_secret_value(self, SecretId):
        FakeSecrets.reads += 1
        if SecretId != "claimsense/anthropic-key":
            raise KeyError(SecretId)
        return {"SecretString": "test-key\n"}


saved = {k: os.environ.pop(k, None) for k in ("ANTHROPIC_API_KEY", "CLAIMSENSE_KEY_SECRET", "CLAIMSENSE_JUDGE")}
load_key_secret(FakeSecrets())
os.environ.update(CLAIMSENSE_KEY_SECRET="claimsense/anthropic-key", CLAIMSENSE_JUDGE="off")
load_key_secret(FakeSecrets())
assert FakeSecrets.reads == 0 and "ANTHROPIC_API_KEY" not in os.environ
os.environ["CLAIMSENSE_JUDGE"] = "on"
load_key_secret(FakeSecrets())
assert os.environ.pop("ANTHROPIC_API_KEY") == "test-key"
os.environ["CLAIMSENSE_KEY_SECRET"] = "claimsense/missing"
load_key_secret(FakeSecrets())  # does not raise: the service stays up with the model off
assert "ANTHROPIC_API_KEY" not in os.environ
for k, v in saved.items():
    os.environ.pop(k, None)
    if v is not None:
        os.environ[k] = v
print("access tests passed")
