from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["ADMIN", "FACULTY"]


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL.fullmatch(value):
        raise ValueError("Enter a valid email address.")
    return value


def _not_blank(value: Optional[str]) -> Optional[str]:
    if value is not None and not value.strip():
        raise ValueError("This field cannot be empty.")
    return value


class AdminUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: Role
    is_active: bool
    # They still have a temporary password and must set their own
    must_change_password: bool
    courses_owned: int = 0
    last_sign_in_at: Optional[datetime] = None
    created_at: datetime


class AdminUserCreate(BaseModel):
    full_name: str = Field(..., max_length=120)
    email: str = Field(..., max_length=254)
    role: Role = "FACULTY"

    _name = field_validator("full_name")(_not_blank)
    _mail = field_validator("email")(_email)


class AdminUserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, max_length=120)
    role: Optional[Role] = None

    _name = field_validator("full_name")(_not_blank)


class AdminUserWithPassword(BaseModel):
    """Answer of "create user" and "reset password". `temporary_password`
    is shown once: it is not stored anywhere and cannot be read again."""

    user: AdminUserRead
    temporary_password: str


class AdminCourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    abbreviation: str
    slug: str
    owner_id: Optional[UUID] = None
    owner_name: Optional[str] = None
    owner_email: Optional[str] = None
    # Active classes; drafts ("Setup incomplete") are counted separately
    class_count: int = 0
    draft_class_count: int = 0
    created_at: datetime


class CourseTransfer(BaseModel):
    new_owner_id: UUID
