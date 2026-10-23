"""Verifies Supabase access tokens.

A token is accepted only when its signature, expiry, issuer
({SUPABASE_URL}/auth/v1) and audience ("authenticated") all check out.

Signing keys: the project's public keys, fetched from
{SUPABASE_URL}/auth/v1/.well-known/jwks.json and cached. Projects that
still sign with the legacy shared secret (HS256) are supported only when
SUPABASE_JWT_SECRET is set. Each kind of key is tied to its own
algorithms, so a token cannot pick a weaker check than its key allows.

Clock skew: `iat`, `nbf` and `exp` are checked with CLOCK_SKEW_SECONDS of
leeway. Without it a laptop whose clock runs a few seconds behind
Supabase's refuses every freshly issued token ("not yet valid (iat)"), so
sign-in bounces straight back to /login (NEW-10).
"""

from functools import lru_cache
from uuid import UUID

import jwt

from config import get_env, get_supabase_url

AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ("ES256", "RS256", "EdDSA")
JWKS_CACHE_SECONDS = 600
JWKS_TIMEOUT_SECONDS = 5
# Tolerated difference between this machine's clock and Supabase's
CLOCK_SKEW_SECONDS = 60


class InvalidTokenError(Exception):
    """The token is missing a claim, expired, or not signed by this project.
    `reason` is a short, token-free phrase for the server log."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# Most specific first: several of these subclass one another
_REASONS: tuple[tuple[type[Exception], str], ...] = (
    (jwt.ExpiredSignatureError, "token expired"),
    (jwt.ImmatureSignatureError, "token not yet valid (check this machine's clock)"),
    (jwt.InvalidIssuerError, "issuer mismatch (token from another Supabase project?)"),
    (jwt.InvalidAudienceError, "audience mismatch"),
    (jwt.MissingRequiredClaimError, "required claim missing"),
    (jwt.InvalidSignatureError, "signature invalid"),
    (jwt.PyJWKClientConnectionError, "JWKS fetch failed"),
    (jwt.PyJWKClientError, "signing key not found in JWKS"),
    (jwt.DecodeError, "malformed token"),
    (ValueError, "subject is not a UUID"),
)


def _reason(exc: Exception) -> str:
    return next((text for kind, text in _REASONS if isinstance(exc, kind)), "token rejected")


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
        raise InvalidTokenError("SUPABASE_URL is not set on the server")
    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm in ASYMMETRIC_ALGORITHMS:
            key, algorithms = _jwks_signing_key(token), list(ASYMMETRIC_ALGORITHMS)
        elif algorithm == "HS256" and get_env("SUPABASE_JWT_SECRET"):
            key, algorithms = get_env("SUPABASE_JWT_SECRET"), ["HS256"]
        else:
            raise InvalidTokenError("unsupported algorithm (HS256 needs SUPABASE_JWT_SECRET)")
        claims = jwt.decode(
            token, key, algorithms=algorithms, audience=AUDIENCE, issuer=issuer(),
            leeway=CLOCK_SKEW_SECONDS, options={"require": ["exp", "sub", "aud", "iss"]},
        )
        UUID(str(claims["sub"]))
    except InvalidTokenError:
        raise
    except (jwt.PyJWTError, ValueError) as exc:
        # PyJWKClientError (key not found / JWKS unreachable) is a PyJWTError too
        raise InvalidTokenError(_reason(exc)) from exc
    return claims
