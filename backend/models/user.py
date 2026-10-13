"""User (T1.1).

One row per person who has signed in. `id` is the Supabase auth user id
(the access token's `sub`), so no password or credential is stored here —
Supabase Auth owns those.

Roles: ADMIN sees and changes everything; FACULTY only the courses they
own and everything under them (services/access.py).

Admin panel (T1.6):
  is_active             False = deactivated: every API call answers 401,
                        even with a valid token (auth/dependencies.py)
  must_change_password  True after an admin created the account or reset
                        its password: the user has a temporary password
                        and must set their own before using the app
  last_sign_in_at       when the user's session was last seen, refreshed
                        at most once an hour
"""

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from database import Base
from models.base import CreatedAtMixin

ROLE_ADMIN = "ADMIN"
ROLE_FACULTY = "FACULTY"


class DeletedUser(Base):
    """A user an admin deleted (T1.6 follow-up). Their access token can
    stay valid for up to an hour after the sign-in account is gone; this
    row is why it is refused (401) and why the "first request creates the
    users row" rule never brings them back. Plain columns, no foreign key:
    the user it names no longer exists."""

    __tablename__ = "deleted_users"

    user_id = Column(UUID(as_uuid=True), primary_key=True)
    email = Column(String, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base, CreatedAtMixin):
    __tablename__ = "users"

    # Supplied by Supabase Auth, never generated here
    id = Column(UUID(as_uuid=True), primary_key=True)
    email = Column(String, nullable=False)
    full_name = Column(String, nullable=False, default="", server_default="")
    role = Column(String, nullable=False, default=ROLE_FACULTY, server_default=ROLE_FACULTY)
    is_active = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    must_change_password = Column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    last_sign_in_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("role IN ('ADMIN', 'FACULTY')", name="ck_users_role"),
    )
