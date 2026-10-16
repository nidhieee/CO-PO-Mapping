"""deleted_users: ids of users an admin deleted

Revision ID: f8d3a6b2c417
Revises: e5b1c7d4a236
Create Date: 2026-10-13 20:00:00.000000

T1.6 security follow-up. A deleted user's access token can stay valid for
up to an hour. `current_user` looks the token's subject up here: found ->
401, and the "first request creates the users row" rule does not recreate
them.

  user_id     the deleted users.id (= the Supabase auth user id); plain
              UUID, no foreign key — the user it names is gone
  email       as it was when deleted
  deleted_at

Row level security is switched on for the new table, with no policies,
like every other table (see d5c2a8f4e961).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f8d3a6b2c417'
down_revision: Union[str, None] = 'e5b1c7d4a236'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'deleted_users',
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('user_id'),
    )
    op.execute('ALTER TABLE "deleted_users" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table('deleted_users')
