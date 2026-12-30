"""Give a test user a new password for the adjuster page, and print it once. Nothing is stored.

    python3 deploy/set_password.py ADJ-101
"""
import os
import secrets
import sys

import boto3

if len(sys.argv) != 2:
    raise SystemExit(__doc__)
user = sys.argv[1]
idp = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "claimsense"), region_name="us-east-1").client("cognito-idp")
pool = next(p["Id"] for p in idp.list_user_pools(MaxResults=60)["UserPools"] if p["Name"] == "claimsense")
password = "Aa1!" + secrets.token_urlsafe(12)
idp.admin_set_user_password(UserPoolId=pool, Username=user, Password=password, Permanent=True)
print(f"{user}  {password}")
