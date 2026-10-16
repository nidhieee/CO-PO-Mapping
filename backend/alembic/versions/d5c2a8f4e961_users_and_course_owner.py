"""users table, courses.owner_id and row level security

Revision ID: d5c2a8f4e961
Revises: b4e8f1a6d372
Create Date: 2026-10-12 18:00:00.000000

T1.1 (fixes S-01, S-10): login and ownership.

  users             one row per person who has signed in; `id` is the
                    Supabase auth user id
  courses.owner_id  the teacher a course belongs to. Nullable: courses that
                    already exist stay ownerless (visible to ADMIN only)
                    until `scripts/seed_users.py` — or an admin — assigns
                    them. `users` is created empty by this migration, so
                    there is nobody to assign them to yet.

Course `code` and `slug` become unique per owner instead of across all
courses:

  courses  UNIQUE (owner_id, code)   was UNIQUE (code)
  courses  UNIQUE (owner_id, slug)   was UNIQUE (slug)

Row Level Security is switched on for every table, with no policies. The
frontend now ships the Supabase anon key (for sign-in), and without RLS
that key could read and write these tables directly through Supabase's
auto-generated REST API, skipping the backend's ownership checks. With
RLS on and no policy, the `anon` and `authenticated` roles get nothing;
the backend is unaffected because it connects as the tables' owner.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'd5c2a8f4e961'
down_revision: Union[str, None] = 'b4e8f1a6d372'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Every table as of this revision (listed, not read from the models, so the
# migration keeps working when the models change later).
RLS_TABLES = (
    'alembic_version', 'assessments', 'attainment_calculations', 'classes', 'co_attainment',
    'co_po_mappings', 'course_outcomes', 'course_policies', 'courses', 'documents',
    'marks_uploads', 'program_outcomes', 'program_specific_outcomes', 'question_attainment',
    'question_co_mappings', 'questions', 'reports', 'student_marks', 'students', 'users',
)


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('full_name', sa.String(), server_default='', nullable=False),
        sa.Column('role', sa.String(), server_default='FACULTY', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email', name='uq_users_email'),
        sa.CheckConstraint("role IN ('ADMIN', 'FACULTY')", name='ck_users_role'),
    )

    op.add_column('courses', sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'courses_owner_id_fkey', 'courses', 'users', ['owner_id'], ['id'], ondelete='SET NULL'
    )
    op.create_index('ix_courses_owner_id', 'courses', ['owner_id'])

    op.drop_constraint('uq_courses_code', 'courses', type_='unique')
    op.drop_constraint('uq_courses_slug', 'courses', type_='unique')
    op.create_unique_constraint('uq_courses_owner_code', 'courses', ['owner_id', 'code'])
    op.create_unique_constraint('uq_courses_owner_slug', 'courses', ['owner_id', 'slug'])

    for table in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    """Fails if two owners share a course code or slug: rename one first."""
    for table in RLS_TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')

    op.drop_constraint('uq_courses_owner_slug', 'courses', type_='unique')
    op.drop_constraint('uq_courses_owner_code', 'courses', type_='unique')
    op.create_unique_constraint('uq_courses_slug', 'courses', ['slug'])
    op.create_unique_constraint('uq_courses_code', 'courses', ['code'])

    op.drop_index('ix_courses_owner_id', table_name='courses')
    op.drop_constraint('courses_owner_id_fkey', 'courses', type_='foreignkey')
    op.drop_column('courses', 'owner_id')
    op.drop_table('users')
