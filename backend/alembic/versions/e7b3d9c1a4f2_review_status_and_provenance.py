"""review status on course policies / question papers, and provenance

Revision ID: e7b3d9c1a4f2
Revises: d5c2a8f4e961
Create Date: 2026-10-12 21:00:00.000000

T1.2: review status + provenance (no versioning — replacing a Course Policy
or Question Paper deletes the old one, DEC-27 / DEC-28).

  course_policies.review_status    'DRAFT' | 'APPROVED'; existing rows -> DRAFT
  course_policies.reviewed_by      the user who verified it (SET NULL if removed)
  course_policies.reviewed_at
  assessments.qp_review_status     same, for the assessment's question paper
  assessments.qp_reviewed_by
  assessments.qp_reviewed_at

  provenance (nullable JSONB) on course_outcomes, program_outcomes,
  program_specific_outcomes, co_po_mappings, questions:
    {"method": "llm"|"regex"|"table"|"manual", "page": int|null,
     "source_text": str|null, "original_value": any}
  Rows that already exist keep NULL: how they were extracted is not known.

No new table, so nothing to add for row level security.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e7b3d9c1a4f2'
down_revision: Union[str, None] = 'd5c2a8f4e961'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PROVENANCE_TABLES = (
    'course_outcomes', 'program_outcomes', 'program_specific_outcomes', 'co_po_mappings',
    'questions',
)


def upgrade() -> None:
    op.add_column(
        'course_policies',
        sa.Column('review_status', sa.String(), server_default='DRAFT', nullable=False),
    )
    op.add_column(
        'course_policies', sa.Column('reviewed_by', postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column(
        'course_policies', sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        'course_policies_reviewed_by_fkey', 'course_policies', 'users',
        ['reviewed_by'], ['id'], ondelete='SET NULL',
    )
    op.create_check_constraint(
        'ck_course_policies_review_status', 'course_policies',
        "review_status IN ('DRAFT', 'APPROVED')",
    )

    op.add_column(
        'assessments',
        sa.Column('qp_review_status', sa.String(), server_default='DRAFT', nullable=False),
    )
    op.add_column(
        'assessments', sa.Column('qp_reviewed_by', postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column(
        'assessments', sa.Column('qp_reviewed_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        'assessments_qp_reviewed_by_fkey', 'assessments', 'users',
        ['qp_reviewed_by'], ['id'], ondelete='SET NULL',
    )
    op.create_check_constraint(
        'ck_assessments_qp_review_status', 'assessments',
        "qp_review_status IN ('DRAFT', 'APPROVED')",
    )

    for table in PROVENANCE_TABLES:
        op.add_column(
            table,
            sa.Column('provenance', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )


def downgrade() -> None:
    for table in PROVENANCE_TABLES:
        op.drop_column(table, 'provenance')

    op.drop_constraint('ck_assessments_qp_review_status', 'assessments', type_='check')
    op.drop_constraint('assessments_qp_reviewed_by_fkey', 'assessments', type_='foreignkey')
    op.drop_column('assessments', 'qp_reviewed_at')
    op.drop_column('assessments', 'qp_reviewed_by')
    op.drop_column('assessments', 'qp_review_status')

    op.drop_constraint('ck_course_policies_review_status', 'course_policies', type_='check')
    op.drop_constraint('course_policies_reviewed_by_fkey', 'course_policies', type_='foreignkey')
    op.drop_column('course_policies', 'reviewed_at')
    op.drop_column('course_policies', 'reviewed_by')
    op.drop_column('course_policies', 'review_status')
