"""Shared mixins for the SQLAlchemy models in this package.

UUIDPKMixin: every table's primary key is a client-generated UUID (not a
database identity/sequence, and never a business identifier such as a
course code or student roll number).

CreatedAtMixin / TimestampMixin: consistent TIMESTAMPTZ created_at /
updated_at columns, defaulted at the database (server_default) so the
timestamp is correct regardless of which process/session writes the row.
"""

import uuid

from sqlalchemy import Column, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func


class UUIDPKMixin:
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class CreatedAtMixin:
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class TimestampMixin(CreatedAtMixin):
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
