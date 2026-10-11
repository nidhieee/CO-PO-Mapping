"""add URL slugs to courses, classes and assessments

Revision ID: b4e8f1a6d372
Revises: a7d2e5b91c40
Create Date: 2026-10-12 12:00:00.000000

UX-04 / DEC-34: readable URLs (/dm/btech-aids-a/mt-1) instead of UUIDs.

Adds `slug` to courses, classes and assessments, backfills it for existing
rows with the same rules as models/slugs.py (lowercase, hyphenated, from
the abbreviation — or the name; "-2", "-3" on clashes, oldest row keeps the
plain slug), then makes it NOT NULL and adds the unique constraints:

  courses      UNIQUE (slug)
  classes      UNIQUE (course_id, slug)
  assessments  UNIQUE (class_id, slug)
"""
import re
import unicodedata
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e8f1a6d372'
down_revision: Union[str, None] = 'a7d2e5b91c40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Copied from models/slugs.py on purpose: a migration must keep working even
# if the application code changes later.
RESERVED_COURSE_SLUGS = frozenset({"dashboard", "api", "login", "_next"})
SLUG_MAX_LENGTH = 60


def _slugify(text, fallback: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:SLUG_MAX_LENGTH].strip("-") or fallback


def _unique(base: str, taken: set) -> str:
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


def _backfill(bind, table: str, source_sql: str, parent_column, fallback: str, reserved=frozenset()) -> None:
    """Gives every row of `table` a slug that is unique within its parent."""
    parent_sql = parent_column or "NULL"
    rows = bind.execute(sa.text(
        f"SELECT id, {source_sql} AS source, {parent_sql} AS parent FROM {table} ORDER BY created_at, id"
    )).all()
    taken_by_parent: dict = {}
    for row_id, source, parent in rows:
        taken = taken_by_parent.setdefault(parent, set(reserved))
        slug = _unique(_slugify(source, fallback), taken)
        taken.add(slug)
        bind.execute(
            sa.text(f"UPDATE {table} SET slug = :slug WHERE id = :id"), {"slug": slug, "id": row_id}
        )


def upgrade() -> None:
    op.add_column('courses', sa.Column('slug', sa.String(), nullable=True))
    op.add_column('classes', sa.Column('slug', sa.String(), nullable=True))
    op.add_column('assessments', sa.Column('slug', sa.String(), nullable=True))

    bind = op.get_bind()
    _backfill(bind, 'courses', "coalesce(nullif(btrim(abbreviation), ''), name)", None, 'course',
              reserved=RESERVED_COURSE_SLUGS)
    _backfill(bind, 'classes', "coalesce(nullif(btrim(abbreviation), ''), class_name)", 'course_id', 'class')
    _backfill(bind, 'assessments', "name", 'class_id', 'assessment')

    op.alter_column('courses', 'slug', existing_type=sa.String(), nullable=False)
    op.alter_column('classes', 'slug', existing_type=sa.String(), nullable=False)
    op.alter_column('assessments', 'slug', existing_type=sa.String(), nullable=False)

    op.create_unique_constraint('uq_courses_slug', 'courses', ['slug'])
    op.create_unique_constraint('uq_classes_course_slug', 'classes', ['course_id', 'slug'])
    op.create_unique_constraint('uq_assessments_class_slug', 'assessments', ['class_id', 'slug'])


def downgrade() -> None:
    op.drop_constraint('uq_assessments_class_slug', 'assessments', type_='unique')
    op.drop_constraint('uq_classes_course_slug', 'classes', type_='unique')
    op.drop_constraint('uq_courses_slug', 'courses', type_='unique')
    op.drop_column('assessments', 'slug')
    op.drop_column('classes', 'slug')
    op.drop_column('courses', 'slug')
