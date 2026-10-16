"""jobs table for background extraction

Revision ID: a9c4e2f7b618
Revises: e7b3d9c1a4f2
Create Date: 2026-10-13 10:00:00.000000

T1.3: Course Policy and Question Paper uploads become background jobs. The
upload request inserts a `queued` row; the worker (`python -m worker`)
claims it with SELECT ... FOR UPDATE SKIP LOCKED, runs the extraction and
marks it `succeeded` or `failed`.

  kind     'cp_extract' | 'qp_extract'
  status   'queued' | 'running' | 'succeeded' | 'failed'

At most one queued/running job per class (cp_extract) and per assessment
(qp_extract): the two partial unique indexes.

Row level security is switched on for the new table, with no policies,
like every other table (see d5c2a8f4e961).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a9c4e2f7b618'
down_revision: Union[str, None] = 'e7b3d9c1a4f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'jobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('status', sa.String(), server_default='queued', nullable=False),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('class_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('assessment_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('replace', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('temp_file_path', sa.String(), nullable=True),
        sa.Column('original_filename', sa.String(), nullable=False),
        sa.Column('step', sa.Text(), nullable=True),
        sa.Column('steps_total', sa.Integer(), server_default='0', nullable=False),
        sa.Column('step_index', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['class_id'], ['classes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
        sa.CheckConstraint("kind IN ('cp_extract', 'qp_extract')", name='ck_jobs_kind'),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')", name='ck_jobs_status'
        ),
    )
    op.create_index('ix_jobs_status_created_at', 'jobs', ['status', 'created_at'])
    op.create_index('ix_jobs_owner_id', 'jobs', ['owner_id'])
    op.create_index(
        'uq_jobs_active_cp_per_class', 'jobs', ['class_id'], unique=True,
        postgresql_where=sa.text("kind = 'cp_extract' AND status IN ('queued', 'running')"),
    )
    op.create_index(
        'uq_jobs_active_qp_per_assessment', 'jobs', ['assessment_id'], unique=True,
        postgresql_where=sa.text("kind = 'qp_extract' AND status IN ('queued', 'running')"),
    )
    op.execute('ALTER TABLE "jobs" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_index('uq_jobs_active_qp_per_assessment', table_name='jobs')
    op.drop_index('uq_jobs_active_cp_per_class', table_name='jobs')
    op.drop_index('ix_jobs_owner_id', table_name='jobs')
    op.drop_index('ix_jobs_status_created_at', table_name='jobs')
    op.drop_table('jobs')
