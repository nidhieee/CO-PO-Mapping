"""`current_user`: the FastAPI dependency behind every /api/v1 route."""

import logging
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from auth.tokens import InvalidTokenError, verify_access_token
from database import get_db
from models import User
from models.user import ROLE_FACULTY

logger = logging.getLogger("attainx.auth")

_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    # One message for every failure: the response never says why a token was refused
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not signed in, or the session has expired.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _name_from_claims(claims: dict, email: str) -> str:
    metadata = claims.get("user_metadata") or {}
    return str(metadata.get("full_name") or metadata.get("name") or email.split("@")[0]).strip()


def current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """The signed-in user. 401 without a valid Supabase access token.

    The first authenticated request of a new person creates their `users`
    row as FACULTY; only the seed script (or a database edit) makes someone
    ADMIN — the role is never read from the token.
    """
    if credentials is None or not credentials.credentials:
        raise _unauthorized()
    try:
        claims = verify_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        logger.info("Rejected access token: %s", exc)
        raise _unauthorized() from exc

    user_id = UUID(str(claims["sub"]))
    user = db.get(User, user_id)
    if user is None:
        email = str(claims.get("email") or "").strip().lower()
        # ON CONFLICT: a new user's first page fires several requests at once
        db.execute(
            insert(User)
            .values(
                id=user_id, email=email or f"{user_id}@unknown.invalid",
                full_name=_name_from_claims(claims, email), role=ROLE_FACULTY,
            )
            .on_conflict_do_nothing()
        )
        db.commit()
        user = db.get(User, user_id)
        if user is None:
            # Only when the email already belongs to a different users row
            logger.error("Could not create a users row for %s", user_id)
            raise _unauthorized()
    return user
