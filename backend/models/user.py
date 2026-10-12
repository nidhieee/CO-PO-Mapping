"""User (T1.1).

One row per person who has signed in. `id` is the Supabase auth user id
(the access token's `sub`), so no password or credential is stored here —
Supabase Auth owns those.

Roles: ADMIN sees and changes everything; FACULTY only the courses they
own and everything under them (services/access.py).
"""

from sqlalchemy import CheckConstraint, Column, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from database import Base
from models.base import CreatedAtMixin

ROLE_ADMIN = "ADMIN"
ROLE_FACULTY = "FACULTY"


class User(Base, CreatedAtMixin):
    __tablename__ = "users"

    # Supplied by Supabase Auth, never generated here
    id = Column(UUID(as_uuid=True), primary_key=True)
    email = Column(String, nullable=False)
    full_name = Column(String, nullable=False, default="", server_default="")
    role = Column(String, nullable=False, default=ROLE_FACULTY, server_default=ROLE_FACULTY)

    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint("role IN ('ADMIN', 'FACULTY')", name="ck_users_role"),
    )
