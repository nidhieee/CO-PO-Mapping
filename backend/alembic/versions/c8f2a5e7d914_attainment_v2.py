"""attainment_v2

Revision ID: c8f2a5e7d914
Revises: b7e4c1d9a352
Create Date: 2026-10-16 18:00:00.000000

T4.1 (attainment engine v2, DEC-84–DEC-90).

  question_attainment.attainment_percentage   now NULL-able: a question no
                                              student attempted has no %
  assessment_course_outcomes                  the COs a marks-only
                                              assessment tests (chosen on
                                              its card; all the CP's COs by default)

The cards data step that was here (T4.1) moved to d4a7e2c9b153 (T4.1b),
which keeps ICA cards and handles only the term-end exam (TEE).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "c8f2a5e7d914"
down_revision: Union[str, None] = "b7e4c1d9a352"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.alter_column("question_attainment", "attainment_percentage", existing_type=sa.Numeric(), nullable=True)

    op.create_table(
        "assessment_course_outcomes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("co_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("class_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id", "class_id"], ["assessments.id", "assessments.class_id"],
            name="fk_assessment_course_outcomes_assessment_class", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["co_id", "class_id"], ["course_outcomes.id", "course_outcomes.class_id"],
            name="fk_assessment_course_outcomes_co_class", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assessment_id", "co_id", name="uq_assessment_course_outcomes_assessment_co"),
    )
    op.create_index("ix_assessment_course_outcomes_co_id", "assessment_course_outcomes", ["co_id"])


def downgrade() -> None:
    op.drop_index("ix_assessment_course_outcomes_co_id", table_name="assessment_course_outcomes")
    op.drop_table("assessment_course_outcomes")
    # A question nobody attempted has no % to go back to NOT NULL with
    op.execute("DELETE FROM question_attainment WHERE attainment_percentage IS NULL")
    op.alter_column("question_attainment", "attainment_percentage", existing_type=sa.Numeric(), nullable=False)
