"""The signed-in user."""

from fastapi import APIRouter, Depends

from auth import current_user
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
