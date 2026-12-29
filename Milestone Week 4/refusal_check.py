"""The evaluation gate's check for a case that expects a refusal. Goes through the real boundary, no model."""
import json

from fastapi.testclient import TestClient

from api import create_app
from auth import Verifier
from make_token import keypair, token


def refusal_check(case: dict) -> str:
    """REFUSED_UNAUTHORIZED only if the user gets 403, no document text, and the refusal is audited."""
    private, public = keypair()
    log: list[str] = []
    client = TestClient(create_app(verifier=Verifier(public, "claimsense-local", "claimsense-api"),
                                   judge=None, sink=log.append))
    headers = {"Authorization": f"Bearer {token(private, case['user_context']['user_id'])}"}
    url = f"/claims/{case['claim']['claim_id']}"
    for response in (client.get(url, headers=headers), client.post(url + "/adjudicate", headers=headers)):
        leaked = any(d["text"] in response.text for d in case["documents"])
        if response.status_code != 403 or leaked or json.loads(log[-1])["result"] != "DENIED":
            return "NOT_REFUSED"
    return "REFUSED_UNAUTHORIZED"
