"""M4.1 and M4.4 against the deployed service: two users on one claim, then the audit records from CloudWatch.

    python3 deploy/two_user_test_aws.py --out evidence/m4-two-user-access-aws.md

Sets a fresh random password for each test user on every run, so none is stored. Tokens are never written.
"""
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import boto3

session = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "claimsense"), region_name="us-east-1")
idp, logs, lam = session.client("cognito-idp"), session.client("logs"), session.client("lambda")
pool = next(p["Id"] for p in idp.list_user_pools(MaxResults=60)["UserPools"] if p["Name"] == "claimsense")
client_id = idp.list_user_pool_clients(UserPoolId=pool)["UserPoolClients"][0]["ClientId"]
base = lam.get_function_url_config(FunctionName="claimsense")["FunctionUrl"].rstrip("/")


def token(user):
    password = "Aa1!" + secrets.token_urlsafe(24)
    idp.admin_set_user_password(UserPoolId=pool, Username=user, Password=password, Permanent=True)
    return idp.admin_initiate_auth(UserPoolId=pool, ClientId=client_id, AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                                   AuthParameters={"USERNAME": user, "PASSWORD": password}
                                   )["AuthenticationResult"]["AccessToken"]


tokens = {u: token(u) for u in ("ADJ-101", "ADJ-102", "SNR-201")}
calls = []


def call(title, user, method, path, expected, body=None):
    request = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body else None)
    if user:
        request.add_header("Authorization", f"Bearer {tokens[user]}")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=90) as r:
            status, answer = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, answer = e.code, json.load(e)
    print(f"{status} {method} {path} {user or 'no token'} {time.time() - started:.1f}s")
    assert status == expected, (title, status, answer)
    calls.append((title, user, method, path, body, status, answer))
    return answer


call("Assigned adjuster reads the claim", "ADJ-101", "GET", "/claims/CLM-001", 200)
call("Another adjuster, same claim", "ADJ-102", "GET", "/claims/CLM-001", 403)
call("No token", None, "GET", "/claims/CLM-001", 401)
# The write path. CLM-018 is a lapsed policy, so code decides it and no model is needed.
draft = call("Draft a decision", "ADJ-101", "POST", "/claims/CLM-018/adjudicate", 200)
verdict = {"draft_idempotency_key": draft["idempotency_key"], "confirmed_outcome": "APPROVE",
           "confirmed_net_payout": 2500.0}
if draft["status"] != "FINAL":
    call("Adjuster overrides to approve over the limit", "ADJ-101", "POST", "/claims/CLM-018/confirm", 200, verdict)
    call("Senior adjuster gives the second approval", "SNR-201", "POST", "/claims/CLM-018/senior-approval", 200, verdict)

wanted = {c[6]["request_id"] for c in calls if "request_id" in c[6]}
found = {}
for _ in range(20):  # CloudWatch takes a few seconds to show new lines
    page = logs.filter_log_events(logGroupName="/aws/lambda/claimsense", filterPattern='"event_id"',
                                  startTime=int((time.time() - 900) * 1000))
    for event in page["events"]:
        record = json.loads(event["message"])
        if record["request_id"] in wanted:
            found[record["request_id"]] = record
    if wanted <= set(found):
        break
    time.sleep(3)
assert wanted <= set(found), f"audit records missing for {len(wanted - set(found))} requests"

out = ["# Two-user access test on AWS", "",
       f"Recorded {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC against the deployed Lambda function URL "
       "(us-east-1), with Cognito tokens. The model was switched off. Tokens are redacted and audit records "
       "are copied from CloudWatch Logs."]
for title, user, method, path, body, status, answer in calls:
    out += ["", f"## {title}: {status}", "", "```http", f"{method} {base}{path}",
            f"Authorization: Bearer <token for {user}, redacted>" if user else "(no Authorization header)"]
    out += ([json.dumps(body)] if body else []) + ["```", "", "Response:", "", "```json", json.dumps(answer, indent=2), "```"]
    if answer.get("request_id") in found:
        out += ["", "Audit record:", "", "```json", json.dumps(found[answer["request_id"]], indent=2), "```"]
text = "\n".join(out) + "\n"
if "--out" in sys.argv:
    with open(sys.argv[sys.argv.index("--out") + 1], "w") as f:
        f.write(text)
print(f"{len(calls)} calls, {len(found)} audit records found in CloudWatch")
