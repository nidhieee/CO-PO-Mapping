"""question_groups: optional-question groups ("attempt k of n")

Revision ID: b9e2d4f7a813
Revises: f8d3a6b2c417
Create Date: 2026-10-14 12:00:00.000000

T2.1. A question paper's optional groups get their own table instead of
the free-text `questions.choice_group` the extraction writes (that column
stays, untouched):

  question_groups   id, assessment_id (FK assessments, CASCADE), label,
                    choose_count (>= 1; the "at most members - 1" rule is
                    checked by the API and the validator), created_at
  questions.group_id  nullable; composite FK (group_id, assessment_id) ->
                    question_groups (id, assessment_id), RESTRICT, so a
                    question can only join a group of its own assessment

Existing questions get group_id NULL (compulsory), so nothing changes for
data already saved. Row level security is switched on for the new table,
with no policies, like every other table (see d5c2a8f4e961).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b9e2d4f7a813'
down_revision: Union[str, None] = 'f8d3a6b2c417'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'question_groups',
        sa.Column('assessment_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('choose_count', sa.Integer(), nullable=False),
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('choose_count >= 1', name='ck_question_groups_choose_count'),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('id', 'assessment_id', name='uq_question_groups_id_assessment_id'),
    )
    op.create_index('ix_question_groups_assessment_id', 'question_groups', ['assessment_id'], unique=False)
    op.execute('ALTER TABLE "question_groups" ENABLE ROW LEVEL SECURITY')

    op.add_column('questions', sa.Column('group_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index('ix_questions_group_id', 'questions', ['group_id'], unique=False)
    op.create_foreign_key(
        'fk_questions_group_same_assessment', 'questions', 'question_groups',
        ['group_id', 'assessment_id'], ['id', 'assessment_id'], ondelete='RESTRICT',
    )


def downgrade() -> None:
    op.drop_constraint('fk_questions_group_same_assessment', 'questions', type_='foreignkey')
    op.drop_index('ix_questions_group_id', table_name='questions')
    op.drop_column('questions', 'group_id')
    op.drop_index('ix_question_groups_assessment_id', table_name='question_groups')
    op.drop_table('question_groups')
