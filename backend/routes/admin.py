"""Admin panel endpoints (T1.6): users and course ownership.

Everything under /admin is for ADMIN users only. Anyone else gets 404 —
the same answer as for anything outside their scope, so the routes cannot
even be told to exist.
"""

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.admin import (
    AdminCourseRead,
    AdminUserCreate,
    AdminUserRead,
    AdminUserUpdate,
    AdminUserWithPassword,
    CourseTransfer,
    Role,
)
from services import admin_service


def require_admin(user: User = Depends(current_user)) -> User:
    admin_service.require_admin(user)
    return user


router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


def _finish(db: Session, action):
    """Runs a change and commits it; on any error nothing is left half done."""
    try:
        result = action()
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.get(
    "/users", response_model=list[AdminUserRead],
    summary="List users",
    description="Every user with role, status, how many courses they own and their last sign-in.",
)
def list_users(
    search: Optional[str] = Query(None, description="Part of a name or email."),
    role: Optional[Role] = None,
    status_: Optional[Literal["active", "inactive"]] = Query(None, alias="status"),
    db: Session = Depends(get_db),
) -> list[AdminUserRead]:
    return admin_service.list_users(db, search=search, role=role, status=status_)


@router.post(
    "/users", response_model=AdminUserWithPassword, status_code=status.HTTP_201_CREATED,
    summary="Create a user",
    description=(
        "Creates the sign-in account with a generated temporary password and the user's row. "
        "The password is in this response only — it is not stored and cannot be read again — "
        "and the user must change it on first sign-in. 409 if the email is already used."
    ),
)
def create_user(
    body: AdminUserCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> AdminUserWithPassword:
    user, password = _finish(db, lambda: admin_service.create_user(
        db, admin, full_name=body.full_name, email=str(body.email), role=body.role,
    ))
    return AdminUserWithPassword(user=admin_service.get_user(db, user.id), temporary_password=password)


@router.patch(
    "/users/{user_id}", response_model=AdminUserRead,
    summary="Edit a user's name or role",
    description="409 when it would demote yourself or the last active admin.",
)
def update_user(
    user_id: UUID, body: AdminUserUpdate, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminUserRead:
    _finish(db, lambda: admin_service.update_user(
        db, admin, user_id, **body.model_dump(exclude_unset=True)
    ))
    return admin_service.get_user(db, user_id)


@router.post(
    "/users/{user_id}/deactivate", response_model=AdminUserRead,
    summary="Deactivate a user",
    description=(
        "Bans the sign-in account and makes every API call of the user answer 401, even with a "
        "token that is still valid. Their courses and data stay. 409 for yourself or the last "
        "active admin."
    ),
)
def deactivate_user(
    user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> AdminUserRead:
    _finish(db, lambda: admin_service.set_active(db, admin, user_id, False))
    return admin_service.get_user(db, user_id)


@router.post(
    "/users/{user_id}/reactivate", response_model=AdminUserRead,
    summary="Reactivate a user",
)
def reactivate_user(
    user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> AdminUserRead:
    _finish(db, lambda: admin_service.set_active(db, admin, user_id, True))
    return admin_service.get_user(db, user_id)


@router.post(
    "/users/{user_id}/reset-password", response_model=AdminUserWithPassword,
    summary="Reset a user's password",
    description=(
        "Sets a new generated temporary password, returned in this response only; the user "
        "must change it when they next sign in."
    ),
)
def reset_password(
    user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> AdminUserWithPassword:
    _, password = _finish(db, lambda: admin_service.reset_password(db, admin, user_id))
    return AdminUserWithPassword(user=admin_service.get_user(db, user_id), temporary_password=password)


@router.delete(
    "/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user",
    description=(
        "Deletes the sign-in account and the user. Only for a user who owns no courses "
        "(409 \"Transfer their N courses first.\"); 409 for yourself or the last active admin. "
        "Their audit entries stay, with their email."
    ),
)
def delete_user(
    user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> None:
    _finish(db, lambda: admin_service.delete_user(db, admin, user_id))


@router.get(
    "/courses", response_model=list[AdminCourseRead],
    summary="List every course",
    description="All courses of all owners, with the owner and the number of classes.",
)
def list_courses(db: Session = Depends(get_db)) -> list[AdminCourseRead]:
    return admin_service.list_courses(db)


@router.post(
    "/courses/{course_id}/transfer", response_model=AdminCourseRead,
    summary="Transfer a course to another user",
    description=(
        "Changes the course's owner; the new owner must be an active user. Everything under the "
        "course goes with it and the old owner no longer sees it. If the new owner already has "
        "the course's URL slug it gets a -2 suffix; the same course code twice is a 409."
    ),
)
def transfer_course(
    course_id: UUID, body: CourseTransfer, db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminCourseRead:
    course = _finish(db, lambda: admin_service.transfer_course(db, admin, course_id, body.new_owner_id))
    admin_service.annotate_course(db, course)  # the commit expired the row
    return course
