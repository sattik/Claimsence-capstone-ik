"""M4.4: two users, the same claim. Records both requests, both responses and both audit records.

    python3 two_user_test.py [--out FILE]

Runs in process with throwaway keys and calls no model. Tokens are never written out.
"""
import json
import sys
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from api import create_app
from auth import Verifier
from make_token import keypair, token

CLAIM = "CLM-001"


def record() -> str:
    private, public = keypair()
    audit_lines: list[str] = []
    client = TestClient(create_app(verifier=Verifier(public, "claimsense-local", "claimsense-api"),
                                   judge=None, sink=audit_lines.append))
    out = ["# Two-user access test (local, in process)", "",
           f"Recorded {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Same claim, {CLAIM}, two adjusters. "
           "ADJ-101 is assigned to it; ADJ-102 is not. No model call. Tokens are redacted."]
    for user, expected in (("ADJ-101", 200), ("ADJ-102", 403)):
        response = client.get(f"/claims/{CLAIM}", headers={"Authorization": f"Bearer {token(private, user)}"})
        assert response.status_code == expected, (user, response.status_code)
        out += ["", f"## {user}: {response.status_code}", "", "Request:", "", "```http",
                f"GET /claims/{CLAIM}", f"Authorization: Bearer <token for {user}, redacted>", "```", "",
                "Response:", "", "```json", json.dumps(response.json(), indent=2), "```", "",
                "Audit record:", "", "```json", json.dumps(json.loads(audit_lines[-1]), indent=2), "```"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    text = record()
    if "--out" in sys.argv:
        with open(sys.argv[sys.argv.index("--out") + 1], "w") as f:
            f.write(text)
    else:
        print(text)
