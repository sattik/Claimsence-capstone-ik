"""Run: python3 test_telemetry.py   (no network, no key, no model)"""
import asyncio
import json

from fastapi.testclient import TestClient

import _paths  # noqa: F401
from api import create_app
from auth import Verifier
from make_token import keypair, token
from stores import Drafts

PRIVATE, PUBLIC = keypair()
VERIFIER = Verifier(PUBLIC, "claimsense-local", "claimsense-api")


class Broken:
    async def judge(self, claim, policy, documents, code_clauses, search):
        raise RuntimeError("provider said: Oak Ave secret")


def build(**kw):
    lines: list[str] = []
    app = create_app(verifier=VERIFIER, sink=lambda line: None, request_sink=lines.append,
                     drafts=kw.pop("drafts", Drafts()), **kw)
    return TestClient(app, raise_server_exceptions=False), lines


def auth(user):
    return {"Authorization": f"Bearer {token(PRIVATE, user)}"}


def metrics(line):
    """The fields CloudWatch will turn into metrics, with their values."""
    data = json.loads(line)
    declared = data["_aws"]["CloudWatchMetrics"][0]
    assert declared["Namespace"] == "ClaimSense" and declared["Dimensions"] == [[]]
    return data, {m["Name"]: data[m["Name"]] for m in declared["Metrics"]}


# 1. Every request gets one line, refused ones too, and a refusal is not an error.
client, lines = build(judge=None)
for url, headers, status in [("/", {}, 200), ("/claims/CLM-001", {}, 401), ("/claims/CLM-003", auth("ADJ-101"), 403),
                             ("/claims/CLM-001", auth("ADJ-101"), 200)]:
    n = len(lines)
    assert client.get(url, headers=headers).status_code == status and len(lines) == n + 1
    data, m = metrics(lines[-1])
    assert data["status"] == status and data["duration_ms"] >= 0 and m == {"Requests": 1, "Errors": 0, "Failures": 0}
    assert "event_id" not in lines[-1]  # the audit records are found by that word

# 2. A broken model step is a fallback and a failure. The log names the error type and holds no claim text.
client, lines = build(judge=Broken())
client.post("/claims/CLM-001/adjudicate", headers=auth("ADJ-101"))
data, m = metrics(lines[-1])
assert data["action"] == "ADJUDICATE" and data["resource"] == "claim:CLM-001"
assert data["fallback"] == "model_failed" and data["model_error"] == "RuntimeError"
assert m["Adjudications"] == m["Fallbacks"] == m["ModelFailures"] == m["Failures"] == 1 and m["Errors"] == 0
assert "Oak Ave" not in lines[-1]

# 3. A model switched off on purpose, a flagged file and a code decision are not failures.
client, lines = build(judge=None)
for claim_id, fallback in [("CLM-001", "model_off"), ("CLM-021", "input_flagged"), ("CLM-018", None)]:
    client.post(f"/claims/{claim_id}/adjudicate", headers=auth("ADJ-101"))
    data, m = metrics(lines[-1])
    assert data["fallback"] == fallback and m["Failures"] == 0 and "ModelLatency" not in m, data
# Asking again keeps the first draft and runs nothing, so it is not counted as an adjudication.
client.post("/claims/CLM-018/adjudicate", headers=auth("ADJ-101"))
assert "Adjudications" not in metrics(lines[-1])[1]


# 4. A server error is logged as one.
class NoStore(Drafts):
    def get(self, claim_id):
        raise OSError("table unavailable")


client, lines = build(judge=None, drafts=NoStore())
assert client.get("/claims/CLM-001", headers=auth("ADJ-101")).status_code == 500
data, m = metrics(lines[-1])
assert data["status"] == 500 and m["Errors"] == m["Failures"] == 1
print("telemetry tests passed")
