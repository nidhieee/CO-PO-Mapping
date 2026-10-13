"""users: is_active, must_change_password, last_sign_in_at

Revision ID: e5b1c7d4a236
Revises: c3f8a1d6e925
Create Date: 2026-10-13 18:00:00.000000

T1.6 (admin panel):

  users.is_active             false = deactivated (every API call -> 401);
                              existing users -> true
  users.must_change_password  true after an admin created the account or
                              reset its password; existing users -> false
  users.last_sign_in_at       when the user's session was last seen
                              (refreshed at most once an hour); existing
                              users -> NULL until their next request

No new table, so nothing to add for row level security.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5b1c7d4a236'
down_revision: Union[str, None] = 'c3f8a1d6e925'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users', sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False)
    )
    op.add_column(
        'users',
        sa.Column('must_change_password', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )
    op.add_column('users', sa.Column('last_sign_in_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'last_sign_in_at')
    op.drop_column('users', 'must_change_password')
    op.drop_column('users', 'is_active')
