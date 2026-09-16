"""progress: xp events, mistakes journal, user timezone

Revision ID: a1f3c7d92e10
Revises: 459b7728b9ef
Create Date: 2026-09-16 12:00:00.000000

Gamification wave W0 (docs/product/user-scenarios/05-gamification-system.md):
- xp_events — ledger of XP awards (M04); level is derived from the sum.
- mistakes — mistake journal (M07): open -> reviewed -> fixed. At most one
  unfixed mistake per (user, task), enforced by a partial unique index.
- users.timezone — day/week boundaries for daily XP caps and weekly rhythm.

All user-owned rows cascade on user deletion (same policy as 459b7728b9ef, H5).
"""
from alembic import op
import sqlalchemy as sa


revision = 'a1f3c7d92e10'
down_revision = '459b7728b9ef'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('timezone', sa.String(length=64), server_default='Europe/Moscow', nullable=False))

    op.create_table('xp_events',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('amount', sa.Integer(), nullable=False),
    sa.Column('reason', sa.String(length=32), nullable=False),
    sa.Column('attempt_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['attempt_id'], ['task_attempts.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_xp_events_user_id'), 'xp_events', ['user_id'], unique=False)

    op.create_table('mistakes',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('subject', sa.String(length=32), nullable=False),
    sa.Column('topic', sa.String(length=128), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('submitted_answer', sa.String(length=255), nullable=False),
    sa.Column('attempt_id', sa.UUID(), nullable=False),
    sa.Column('fixed_by_attempt_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('fixed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['attempt_id'], ['task_attempts.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['fixed_by_attempt_id'], ['task_attempts.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['task_id'], ['trainer_tasks.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_mistakes_user_status', 'mistakes', ['user_id', 'status'], unique=False)
    op.create_index('uq_mistakes_user_task_unfixed', 'mistakes', ['user_id', 'task_id'], unique=True,
                    postgresql_where=sa.text("status <> 'fixed'"))


def downgrade() -> None:
    op.drop_index('uq_mistakes_user_task_unfixed', table_name='mistakes', postgresql_where=sa.text("status <> 'fixed'"))
    op.drop_index('ix_mistakes_user_status', table_name='mistakes')
    op.drop_table('mistakes')
    op.drop_index(op.f('ix_xp_events_user_id'), table_name='xp_events')
    op.drop_table('xp_events')
    op.drop_column('users', 'timezone')
