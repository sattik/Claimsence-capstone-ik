"""Local development tokens. Deployed environments use a real identity provider.

    python3 make_token.py keys                 # writes local_private.pem and local_public.pem (git-ignored)
    python3 make_token.py token ADJ-101        # prints a one-hour token
"""
import sys
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

HERE = Path(__file__).resolve().parent


def keypair() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return private.decode(), public.decode()


def token(private_key: str, user_id: str, *, issuer="claimsense-local", audience="claimsense-api",
          seconds=3600) -> str:
    now = int(time.time())
    return jwt.encode({"sub": user_id, "iss": issuer, "aud": audience, "iat": now, "exp": now + seconds},
                      private_key, algorithm="RS256")


if __name__ == "__main__":
    if sys.argv[1:] == ["keys"]:
        private, public = keypair()
        (HERE / "local_private.pem").write_text(private)
        (HERE / "local_private.pem").chmod(0o600)
        (HERE / "local_public.pem").write_text(public)
        print("wrote local_private.pem and local_public.pem")
    elif len(sys.argv) == 3 and sys.argv[1] == "token":
        print(token((HERE / "local_private.pem").read_text(), sys.argv[2]))
    else:
        raise SystemExit(__doc__)
