"""assessments.qp_sets and jobs.mode: Set A / B question papers (M2.5)

Revision ID: c3f8a1d6e924
Revises: b7e4c2a9d361
Create Date: 2026-10-22 21:00:00.000000

D-8 answered (b), DEC-110: the sets of one question paper live on one card.

  assessments.qp_sets  JSONB, nullable — [{label, primary, filename} for the
                       primary set (its questions are the questions rows),
                       {label, primary: false, filename, questions: [...],
                       extracted_at} for each other set]; NULL = one paper
  jobs.mode            String, nullable — NULL for a question paper upload /
                       replace, "add_set" for an extra set (saved to qp_sets
                       only)

No backfill: existing papers stay NULL (one set).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c3f8a1d6e924'
down_revision: Union[str, None] = 'b7e4c2a9d361'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('assessments', sa.Column('qp_sets', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('jobs', sa.Column('mode', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('jobs', 'mode')
    op.drop_column('assessments', 'qp_sets')
