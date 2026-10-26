"""practice_states, practice_attempts: step-by-step practice from Valentina's engine (numbers 6–8 first)

Revision ID: y2b6d3f8e0a5
Revises: x1a5c2e7d9f4
Create Date: 2026-10-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'y2b6d3f8e0a5'
down_revision = 'x1a5c2e7d9f4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'practice_states',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('branch', sa.String(length=30), nullable=False, server_default=''),
        sa.Column('receipts', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('previous_ids', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('progress_token', sa.Text(), nullable=True),
        sa.Column('context_token', sa.Text(), nullable=True),
        sa.Column('help_token', sa.Text(), nullable=True),
        sa.Column('task', postgresql.JSONB(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'number', 'branch', name='uq_practice_state'),
    )
    op.create_index('ix_practice_states_user_id', 'practice_states', ['user_id'])
    op.create_table(
        'practice_attempts',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('branch', sa.String(length=30), nullable=False, server_default=''),
        sa.Column('task_id', sa.String(length=150), nullable=False),
        sa.Column('skill_id', sa.String(length=64), nullable=True),
        sa.Column('difficulty', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('answer', sa.String(length=500), nullable=False),
        sa.Column('assessment', sa.String(length=16), nullable=False),
        sa.Column('assisted', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('ai_used', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_practice_attempts_user_id', 'practice_attempts', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_practice_attempts_user_id', table_name='practice_attempts')
    op.drop_table('practice_attempts')
    op.drop_index('ix_practice_states_user_id', table_name='practice_states')
    op.drop_table('practice_states')
