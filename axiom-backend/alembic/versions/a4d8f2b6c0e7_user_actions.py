"""user_actions: server-side log of every state-changing request of a signed-in user

Revision ID: a4d8f2b6c0e7
Revises: z3c7e4a9f1b6
Create Date: 2026-11-03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'a4d8f2b6c0e7'
down_revision = 'z3c7e4a9f1b6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'user_actions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('method', sa.String(length=8), nullable=False),
        sa.Column('route', sa.String(length=160), nullable=False),
        sa.Column('params', postgresql.JSONB(), nullable=False, server_default='{}'),
        sa.Column('status', sa.Integer(), nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_user_actions_user_time', 'user_actions', ['user_id', 'created_at'])
    op.create_index('ix_user_actions_created_at', 'user_actions', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_user_actions_created_at', table_name='user_actions')
    op.drop_index('ix_user_actions_user_time', table_name='user_actions')
    op.drop_table('user_actions')
