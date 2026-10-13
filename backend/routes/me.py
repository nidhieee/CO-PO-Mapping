"""The signed-in user."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.user import UserRead

router = APIRouter(tags=["Account"])


@router.get(
    "/me", response_model=UserRead,
    summary="Get the signed-in user",
    description="The user the access token belongs to: id, email, full name and role (ADMIN or FACULTY).",
)
def get_me(user: User = Depends(current_user)) -> UserRead:
    return user


@router.post(
    "/me/password-changed", response_model=UserRead,
    summary="Confirm the temporary password was replaced",
    description=(
        "Called by the app right after the user has set their own password in Supabase: "
        "clears `must_change_password`, which an admin's \"create user\" or \"reset password\" set."
    ),
)
def password_changed(db: Session = Depends(get_db), user: User = Depends(current_user)) -> UserRead:
    if user.must_change_password:
        user.must_change_password = False
        db.commit()
        db.refresh(user)
    return user
