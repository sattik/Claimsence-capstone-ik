"""Token verification. The token says who the caller is and nothing else.

Role and claim assignments are looked up on the server (users.json), so a token cannot grant itself access
and removing a user takes effect on the next request.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import jwt

USERS_FILE = Path(__file__).resolve().parent / "users.json"


@dataclass(frozen=True)
class User:
    user_id: str
    role: str
    assigned_claims: frozenset[str]


def load_users(path: Path = USERS_FILE) -> dict[str, User]:
    return {uid: User(uid, u["role"], frozenset(u["assigned_claims"]))
            for uid, u in json.loads(path.read_text()).items()}


@dataclass(frozen=True)
class Verifier:
    public_key: str
    issuer: str
    audience: str

    @classmethod
    def from_env(cls) -> "Verifier":
        path = os.environ.get("CLAIMSENSE_JWT_PUBLIC_KEY")
        if not path:
            raise RuntimeError("set CLAIMSENSE_JWT_PUBLIC_KEY to a PEM public key file (see make_token.py)")
        return cls(Path(path).read_text(), os.environ.get("CLAIMSENSE_JWT_ISSUER", "claimsense-local"),
                   os.environ.get("CLAIMSENSE_JWT_AUDIENCE", "claimsense-api"))

    def subject(self, authorization: Optional[str]) -> Optional[str]:
        """The user ID from a valid `Bearer` token, or None. Never says why a token failed."""
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        try:
            claims = jwt.decode(token, self.public_key, algorithms=["RS256"], issuer=self.issuer,
                                audience=self.audience, options={"require": ["exp", "iss", "aud", "sub"]})
        except jwt.PyJWTError:
            return None
        return claims["sub"] or None
