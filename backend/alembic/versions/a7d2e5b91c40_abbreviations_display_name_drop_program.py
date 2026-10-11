"""abbreviations, display_name, drop courses.program, backfills

Revision ID: a7d2e5b91c40
Revises: f3a9c4d7b215
Create Date: 2026-10-12 00:30:00.000000

T0.15 / DEC-33:

1. courses: add display_name ('full' | 'abbreviation', default 'full');
   backfill abbreviation (existing value, else the name cut to 15 characters)
   and make it NOT NULL; drop program.
2. classes: add abbreviation (backfilled as division + semester, e.g. "A-S3")
   and display_name.
3. classes.year_of_study backfilled from semester (1-2 -> 1, 3-4 -> 2,
   5-6 -> 3, 7-8 -> 4).
4. Assessments created from a course policy that have no date get the date
   their course policy was created (when its extraction finished).

⚠ Dropping courses.program is irreversible: downgrade() re-adds the column
empty.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7d2e5b91c40'
down_revision: Union[str, None] = 'f3a9c4d7b215'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ABBREVIATION_MAX_LENGTH = 15


def upgrade() -> None:
    # ── courses ──
    op.add_column(
        'courses',
        sa.Column('display_name', sa.String(), nullable=False, server_default='full')
    )
    op.execute(
        f"UPDATE courses SET abbreviation = left(btrim(name), {ABBREVIATION_MAX_LENGTH}) "
        "WHERE abbreviation IS NULL OR btrim(abbreviation) = ''"
    )
    op.alter_column('courses', 'abbreviation', existing_type=sa.String(), nullable=False)
    op.drop_column('courses', 'program')

    # ── classes ──
    op.add_column('classes', sa.Column('abbreviation', sa.String(), nullable=True))
    # division + semester ("A-S3"); falls back to whichever exists, then the name
    op.execute(
        "UPDATE classes SET abbreviation = left(btrim("
        "  CASE"
        "    WHEN nullif(btrim(division), '') IS NOT NULL AND nullif(btrim(semester), '') IS NOT NULL"
        "      THEN btrim(division) || '-S' || btrim(semester)"
        "    WHEN nullif(btrim(division), '') IS NOT NULL THEN btrim(division)"
        "    WHEN nullif(btrim(semester), '') IS NOT NULL THEN 'S' || btrim(semester)"
        "    ELSE class_name"
        f"  END), {ABBREVIATION_MAX_LENGTH})"
    )
    op.alter_column('classes', 'abbreviation', existing_type=sa.String(), nullable=False)
    op.add_column(
        'classes',
        sa.Column('display_name', sa.String(), nullable=False, server_default='full')
    )

    # year_of_study is derived from semester: 1-2 -> 1, 3-4 -> 2, 5-6 -> 3, 7-8 -> 4
    op.execute(
        "UPDATE classes SET year_of_study = (btrim(semester)::int + 1) / 2 "
        "WHERE btrim(semester) ~ '^[0-9]+$' AND btrim(semester)::int >= 1"
    )

    # ── assessments created from a course policy (T0.12) with no date ──
    # Their ids are the keys of course_policies.raw_extraction -> 'auto_assessments'.
    op.execute(
        "UPDATE assessments AS a SET date = cp.created_at::date "
        "FROM course_policies AS cp "
        "WHERE cp.class_id = a.class_id AND a.date IS NULL "
        "AND jsonb_typeof(cp.raw_extraction -> 'auto_assessments') = 'object' "
        "AND jsonb_exists(cp.raw_extraction -> 'auto_assessments', a.id::text)"
    )


def downgrade() -> None:
    # Backfilled values (year_of_study, assessment dates) are left in place.
    op.drop_column('classes', 'display_name')
    op.drop_column('classes', 'abbreviation')
    # Re-added empty: the dropped program values cannot be restored.
    op.add_column('courses', sa.Column('program', sa.String(), nullable=True))
    op.alter_column('courses', 'abbreviation', existing_type=sa.String(), nullable=True)
    op.drop_column('courses', 'display_name')
