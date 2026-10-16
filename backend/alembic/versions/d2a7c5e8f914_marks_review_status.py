"""marks_review_status

Revision ID: d2a7c5e8f914
Revises: c8f1b2d3e4a5
Create Date: 2026-10-15 12:00:00.000000

T2.4 (DEC-70). Teacher sign-off on an assessment's marks, like the question
paper's (T1.2):

  assessments.marks_review_status   DRAFT | APPROVED (default DRAFT)
  assessments.marks_reviewed_by     users.id, ON DELETE SET NULL
  assessments.marks_reviewed_at

Existing rows start as DRAFT; nothing is backfilled.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "d2a7c5e8f914"
down_revision: Union[str, None] = "c8f1b2d3e4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assessments",
        sa.Column("marks_review_status", sa.String(), server_default="DRAFT", nullable=False),
    )
    op.add_column(
        "assessments", sa.Column("marks_reviewed_by", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column(
        "assessments", sa.Column("marks_reviewed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        "assessments_marks_reviewed_by_fkey", "assessments", "users",
        ["marks_reviewed_by"], ["id"], ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_assessments_marks_review_status", "assessments",
        "marks_review_status IN ('DRAFT', 'APPROVED')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assessments_marks_review_status", "assessments", type_="check")
    op.drop_constraint("assessments_marks_reviewed_by_fkey", "assessments", type_="foreignkey")
    op.drop_column("assessments", "marks_reviewed_at")
    op.drop_column("assessments", "marks_reviewed_by")
    op.drop_column("assessments", "marks_review_status")
