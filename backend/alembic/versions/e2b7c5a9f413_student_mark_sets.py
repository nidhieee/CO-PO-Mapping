"""student_mark_sets: the set (A / B) each student wrote (M2.5b)

Revision ID: e2b7c5a9f413
Revises: d9a4f7c2e815
Create Date: 2026-10-23 10:00:00.000000

DEC-112: with several sets on one card, each student is scored with their
own set's CO tags. One row per (marks upload, student) on cards with more
than one set:

  marks_upload_id, assessment_id, class_id   tie it to its upload (CASCADE:
                                             marks replace / delete, and the
                                             assessment and class cascades,
                                             remove it)
  student_id                                 the student (CASCADE)
  set_label                                  "A", "B" …

Row level security on, no policies, like every table (see d5c2a8f4e961).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'e2b7c5a9f413'
down_revision: Union[str, None] = 'd9a4f7c2e815'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'student_mark_sets',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('marks_upload_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('student_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('assessment_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('class_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('set_label', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('marks_upload_id', 'student_id', name='uq_student_mark_sets_upload_student'),
        sa.ForeignKeyConstraint(
            ['marks_upload_id', 'assessment_id'], ['marks_uploads.id', 'marks_uploads.assessment_id'],
            name='fk_student_mark_sets_upload_assessment', ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['marks_upload_id', 'class_id'], ['marks_uploads.id', 'marks_uploads.class_id'],
            name='fk_student_mark_sets_upload_class', ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['student_id', 'class_id'], ['students.id', 'students.class_id'],
            name='fk_student_mark_sets_student_class', ondelete='CASCADE',
        ),
    )
    op.create_index('ix_student_mark_sets_assessment_id', 'student_mark_sets', ['assessment_id'])
    op.execute('ALTER TABLE "student_mark_sets" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_index('ix_student_mark_sets_assessment_id', table_name='student_mark_sets')
    op.drop_table('student_mark_sets')
