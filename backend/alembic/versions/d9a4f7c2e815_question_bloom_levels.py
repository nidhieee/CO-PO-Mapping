"""questions.bloom_levels: Bloom's levels printed beside a question (M3.3)

Revision ID: d9a4f7c2e815
Revises: c3f8a1d6e924
Create Date: 2026-10-22 23:00:00.000000

  bloom_levels  JSONB, nullable — the list of every Bloom's level printed
                beside the question ("BL-1,3" -> [1, 3]), read from the paper's
                tag line by modules/qp/qp_text_rules.py; NULL when none was
                printed (DEC-111). Edited in the question paper review.

No backfill: questions saved before stay NULL.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'd9a4f7c2e815'
down_revision: Union[str, None] = 'c3f8a1d6e924'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('questions', sa.Column('bloom_levels', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('questions', 'bloom_levels')
