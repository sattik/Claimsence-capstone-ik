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


def bearer(authorization: Optional[str]) -> Optional[str]:
    scheme, _, token = (authorization or "").partition(" ")
    return token if scheme.lower() == "bearer" and token else None


@dataclass(frozen=True)
class Verifier:
    public_key: str
    issuer: str
    audience: str

    @classmethod
    def from_env(cls):
        """Cognito when a user pool is configured, otherwise a local public key."""
        if os.environ.get("CLAIMSENSE_COGNITO_POOL"):
            return CognitoVerifier.from_env()
        path = os.environ.get("CLAIMSENSE_JWT_PUBLIC_KEY")
        if not path:
            raise RuntimeError("set CLAIMSENSE_JWT_PUBLIC_KEY to a PEM public key file (see make_token.py)")
        return cls(Path(path).read_text(), os.environ.get("CLAIMSENSE_JWT_ISSUER", "claimsense-local"),
                   os.environ.get("CLAIMSENSE_JWT_AUDIENCE", "claimsense-api"))

    def subject(self, authorization: Optional[str]) -> Optional[str]:
        """The user ID from a valid `Bearer` token, or None. Never says why a token failed."""
        token = bearer(authorization)
        if not token:
            return None
        try:
            claims = jwt.decode(token, self.public_key, algorithms=["RS256"], issuer=self.issuer,
                                audience=self.audience, options={"require": ["exp", "iss", "aud", "sub"]})
        except jwt.PyJWTError:
            return None
        return claims["sub"] or None


class CognitoVerifier:
    """Cognito access tokens. They carry `client_id` and `username` instead of `aud` and a readable `sub`."""

    def __init__(self, issuer: str, client_id: str, key_for):
        self.issuer, self.client_id, self.key_for = issuer, client_id, key_for

    @classmethod
    def from_env(cls) -> "CognitoVerifier":
        pool = os.environ["CLAIMSENSE_COGNITO_POOL"]
        issuer = f"https://cognito-idp.{pool.split('_')[0]}.amazonaws.com/{pool}"
        keys = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json")
        return cls(issuer, os.environ["CLAIMSENSE_COGNITO_CLIENT"],
                   lambda token: keys.get_signing_key_from_jwt(token).key)

    def subject(self, authorization: Optional[str]) -> Optional[str]:
        token = bearer(authorization)
        if not token:
            return None
        try:
            claims = jwt.decode(token, self.key_for(token), algorithms=["RS256"], issuer=self.issuer,
                                options={"require": ["exp", "iss"]})
        except jwt.PyJWTError:  # includes an unknown signing key and a failure to fetch the keys
            return None
        if claims.get("token_use") != "access" or claims.get("client_id") != self.client_id:
            return None
        return claims.get("username") or None
