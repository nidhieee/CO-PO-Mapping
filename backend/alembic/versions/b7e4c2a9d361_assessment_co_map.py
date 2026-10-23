"""course_policies.assessment_co_map: the CO x assessment table (M2.4)

Revision ID: b7e4c2a9d361
Revises: d4a7e2c9b153
Create Date: 2026-10-22 18:00:00.000000

The course policy's "Assessments and Mapping to Course Outcomes" table,
read from the PDF without an LLM (modules/cp/assessment_co_map.py) and
editable in the course policy review:

  assessment_co_map  JSONB, nullable — [{component, scheme_index, card,
                     co_codes, provenance}]; NULL when the course policy
                     has no such table (no-paper cards then test all COs)

No backfill: existing course policies stay NULL until they are uploaded
again or the table is filled in in the review.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b7e4c2a9d361'
down_revision: Union[str, None] = 'd4a7e2c9b153'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'course_policies',
        sa.Column('assessment_co_map', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('course_policies', 'assessment_co_map')
