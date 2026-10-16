"""append-only audit_log

Revision ID: c3f8a1d6e925
Revises: a9c4e2f7b618
Create Date: 2026-10-13 15:00:00.000000

T1.5: one row per write (who, what, when), kept in the same transaction as
the change.

  * course_id / class_id / entity_id are plain UUID columns, no foreign
    keys: entries survive the cascading deletes of what they describe.
  * actor_id -> users (SET NULL); actor_email is a copy that survives.
  * Append-only: the trigger below raises on UPDATE and DELETE. The one
    update it lets through is actor_id becoming NULL with nothing else
    changed, which is what removing a user does through the foreign key.
    TRUNCATE (scripts/reset_data.py) fires no row trigger and stays allowed.

Row level security is switched on for the new table, with no policies,
like every other table (see d5c2a8f4e961).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c3f8a1d6e925'
down_revision: Union[str, None] = 'a9c4e2f7b618'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'audit_log',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('actor_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('actor_email', sa.String(), nullable=True),
        sa.Column('action', sa.String(), nullable=False),
        sa.Column('entity_type', sa.String(), nullable=False),
        sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('course_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('class_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('before', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('after', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('request_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
    )
    op.create_index(
        'ix_audit_log_class_occurred', 'audit_log', ['class_id', sa.text('occurred_at DESC')]
    )
    op.create_index('ix_audit_log_entity', 'audit_log', ['entity_type', 'entity_id'])
    op.create_index('ix_audit_log_actor', 'audit_log', ['actor_id'])

    op.execute("""
        CREATE FUNCTION audit_log_append_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'UPDATE'
               AND NEW.actor_id IS NULL
               AND (to_jsonb(NEW) - 'actor_id') = (to_jsonb(OLD) - 'actor_id') THEN
                RETURN NEW;  -- the user was removed: users.id -> SET NULL
            END IF;
            RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP;
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER audit_log_append_only
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION audit_log_append_only()
    """)
    op.execute('ALTER TABLE "audit_log" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS audit_log_append_only ON audit_log')
    op.execute('DROP FUNCTION IF EXISTS audit_log_append_only()')
    op.drop_index('ix_audit_log_actor', table_name='audit_log')
    op.drop_index('ix_audit_log_entity', table_name='audit_log')
    op.drop_index('ix_audit_log_class_occurred', table_name='audit_log')
    op.drop_table('audit_log')
