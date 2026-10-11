"""add setup_status and archived_at

Revision ID: c0e8a71d2b34
Revises: 7edff4725479
Create Date: 2026-10-11 17:40:00.000000

Adds setup_status ('draft' | 'active') to classes, and archived_at (nullable timestamp)
to classes and assessments.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c0e8a71d2b34'
down_revision: Union[str, None] = '7edff4725479'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'classes',
        sa.Column('setup_status', sa.String(), nullable=False, server_default='active')
    )
    op.add_column(
        'classes',
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        'assessments',
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index('ix_classes_setup_status', 'classes', ['setup_status'])
    op.create_index('ix_classes_archived_at', 'classes', ['archived_at'])
    op.create_index('ix_assessments_archived_at', 'assessments', ['archived_at'])


def downgrade() -> None:
    op.drop_index('ix_assessments_archived_at', table_name='assessments')
    op.drop_index('ix_classes_archived_at', table_name='classes')
    op.drop_index('ix_classes_setup_status', table_name='classes')
    op.drop_column('assessments', 'archived_at')
    op.drop_column('classes', 'archived_at')
    op.drop_column('classes', 'setup_status')
