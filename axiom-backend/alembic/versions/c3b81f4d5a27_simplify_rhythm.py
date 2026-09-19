"""simplify rhythm: goal on users, drop goal history

Revision ID: c3b81f4d5a27
Revises: b7e4d2a91c3f
Create Date: 2026-09-19 12:00:00.000000

Simplification pass after team feedback that the design was over-complicated
(docs/product/core-loop.md). The weekly goal now lives on `users` and applies
immediately; the goal history table is gone, and so are shields (they were
never stored — derived in code).

Existing goals are carried over: the latest change that has already taken
effect wins, otherwise the default 3.
"""
from alembic import op
import sqlalchemy as sa


revision = 'c3b81f4d5a27'
down_revision = 'b7e4d2a91c3f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('rhythm_goal', sa.Integer(), server_default='3', nullable=False))
    op.execute("""
        UPDATE users u
        SET rhythm_goal = latest.goal
        FROM (
            SELECT DISTINCT ON (user_id) user_id, goal
            FROM rhythm_goal_changes
            WHERE effective_from <= CURRENT_DATE
            ORDER BY user_id, effective_from DESC
        ) AS latest
        WHERE u.id = latest.user_id
    """)
    op.drop_index(op.f('ix_rhythm_goal_changes_user_id'), table_name='rhythm_goal_changes')
    op.drop_table('rhythm_goal_changes')


def downgrade() -> None:
    op.create_table('rhythm_goal_changes',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('goal', sa.Integer(), nullable=False),
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rhythm_goal_changes_user_id'), 'rhythm_goal_changes', ['user_id'], unique=False)
    op.drop_column('users', 'rhythm_goal')
