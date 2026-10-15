"""dismissed_jobs_and_manual_qp

Revision ID: e4c9a2b7d518
Revises: d2a7c5e8f914
Create Date: 2026-10-15 18:00:00.000000

T2.5 (DEC-73, DEC-74).

  jobs.dismissed_at                  when the teacher dismissed a failed
                                     extraction; until then the class page /
                                     workspace keep showing the failure, also
                                     after a reload or in another browser
  assessments.qp_manual_started_at   when the teacher chose to enter the
                                     question paper by hand: the assessment
                                     has an (empty) DRAFT question set

Both nullable; nothing is backfilled.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e4c9a2b7d518"
down_revision: Union[str, None] = "d2a7c5e8f914"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "assessments", sa.Column("qp_manual_started_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("assessments", "qp_manual_started_at")
    op.drop_column("jobs", "dismissed_at")
