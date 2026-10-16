"""Authentication (T1.1): Supabase access tokens -> the acting `User`.

  tokens.py        verifies a Supabase access token (signature, expiry,
                   issuer, audience)
  dependencies.py  `current_user`, the FastAPI dependency every /api/v1
                   route runs behind

What a user may see or change is decided in services/access.py.
"""

from auth.dependencies import current_user

__all__ = ["current_user"]
