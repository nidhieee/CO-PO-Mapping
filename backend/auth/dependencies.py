"""`current_user`: the FastAPI dependency behind every /api/v1 route."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from auth.tokens import InvalidTokenError, verify_access_token
from database import get_db
from models import DeletedUser, User
from models.user import ROLE_FACULTY
from services.errors import PasswordChangeRequiredError

logger = logging.getLogger("attainx.auth")

# What a user who must still replace their temporary password may call
# (method, path below /api/v1): read who they are, and report it done
PASSWORD_CHANGE_ALLOWED = frozenset({("GET", "/me"), ("POST", "/me/password-changed")})
PASSWORD_CHANGE_REQUIRED_MESSAGE = "Password change required"
API_PREFIX = "/api/v1"

# users.last_sign_in_at is refreshed at most this often
LAST_SIGN_IN_REFRESH = timedelta(hours=1)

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


def _touch_last_sign_in(db: Session, user: User, claims: dict) -> None:
    """Copies when the session's token was issued into users.last_sign_in_at
    — a write at most once an hour per user, not on every request."""
    now = datetime.now(timezone.utc)
    issued = claims.get("iat")
    seen = (
        min(datetime.fromtimestamp(issued, timezone.utc), now)
        if isinstance(issued, (int, float)) else now
    )
    last = user.last_sign_in_at
    if last is None or seen - last >= LAST_SIGN_IN_REFRESH:
        user.last_sign_in_at = seen
        db.commit()


def _allowed_before_password_change(request: Request) -> bool:
    path = request.url.path
    if path.startswith(API_PREFIX):
        path = path[len(API_PREFIX):]
    return (request.method.upper(), path.rstrip("/") or "/") in PASSWORD_CHANGE_ALLOWED


def current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """The signed-in user. 401 without a valid Supabase access token.

    The first authenticated request of a new person creates their `users`
    row as FACULTY; only an admin (or the seed script) makes someone ADMIN
    — the role is never read from the token.

    A deactivated user (users.is_active = false, T1.6) gets the same 401,
    however valid their token still is — and so does a user an admin
    deleted (`deleted_users`): their row is never created again.

    A user who must still replace a temporary password
    (users.must_change_password) gets 403 on everything except GET /me and
    POST /me/password-changed.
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
        if db.get(DeletedUser, user_id) is not None:
            # Deleted by an admin; the token just has not expired yet
            logger.info("Rejected deleted user %s", user_id)
            raise _unauthorized()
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
    if not user.is_active:
        logger.info("Rejected deactivated user %s", user_id)
        raise _unauthorized()
    _touch_last_sign_in(db, user, claims)
    if user.must_change_password and not _allowed_before_password_change(request):
        raise PasswordChangeRequiredError(PASSWORD_CHANGE_REQUIRED_MESSAGE)
    return user
