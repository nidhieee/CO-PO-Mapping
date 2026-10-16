"""Verifies Supabase access tokens.

A token is accepted only when its signature, expiry, issuer
({SUPABASE_URL}/auth/v1) and audience ("authenticated") all check out.

Signing keys: the project's public keys, fetched from
{SUPABASE_URL}/auth/v1/.well-known/jwks.json and cached. Projects that
still sign with the legacy shared secret (HS256) are supported only when
SUPABASE_JWT_SECRET is set. Each kind of key is tied to its own
algorithms, so a token cannot pick a weaker check than its key allows.
"""

from functools import lru_cache
from uuid import UUID

import jwt

from config import get_env, get_supabase_url

AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ("ES256", "RS256", "EdDSA")
JWKS_CACHE_SECONDS = 600
JWKS_TIMEOUT_SECONDS = 5


class InvalidTokenError(Exception):
    """The token is missing a claim, expired, or not signed by this project."""


def issuer() -> str:
    return f"{get_supabase_url()}/auth/v1"


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        jwks_url, cache_keys=True, lifespan=JWKS_CACHE_SECONDS, timeout=JWKS_TIMEOUT_SECONDS
    )


def _jwks_signing_key(token: str):
    """The project's public key that signed `token` (looked up by its `kid`)."""
    return _jwks_client(f"{issuer()}/.well-known/jwks.json").get_signing_key_from_jwt(token).key


def verify_access_token(token: str) -> dict:
    """The token's claims, or InvalidTokenError. Never returns unverified data."""
    if not get_supabase_url():
        raise InvalidTokenError("SUPABASE_URL is not set on the server.")
    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm in ASYMMETRIC_ALGORITHMS:
            key, algorithms = _jwks_signing_key(token), list(ASYMMETRIC_ALGORITHMS)
        elif algorithm == "HS256" and get_env("SUPABASE_JWT_SECRET"):
            key, algorithms = get_env("SUPABASE_JWT_SECRET"), ["HS256"]
        else:
            raise InvalidTokenError("Unsupported token algorithm.")
        claims = jwt.decode(
            token, key, algorithms=algorithms, audience=AUDIENCE, issuer=issuer(),
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        UUID(str(claims["sub"]))
    except InvalidTokenError:
        raise
    except (jwt.PyJWTError, ValueError) as exc:
        # PyJWKClientError (key not found / JWKS unreachable) is a PyJWTError too
        raise InvalidTokenError(str(exc)) from exc
    return claims
