"""learning sessions and weekly rhythm

Revision ID: b7e4d2a91c3f
Revises: a1f3c7d92e10
Create Date: 2026-09-16 18:00:00.000000

Gamification wave W0, step 2 (docs/product/user-scenarios/05-gamification-system.md):
- learning_sessions — "План AXIOM" session (M03): plan and skill snapshot in
  JSONB, server-side active time, counted flag. At most one counted session per
  local day (partial unique index).
- rhythm_goal_changes — weekly goal history (2/3/4), effective from a Monday,
  so past weeks are judged by the goal that applied then (M06).
- rhythm_pauses — holiday/illness pauses that keep the streak (M06).
- task_attempts.session_id/session_block and xp_events.session_id link answers
  and the session bonus to a session.

User-owned rows cascade on user deletion (policy from 459b7728b9ef, H5).
task_attempts.session_id is SET NULL: an attempt is still a real answer even if
its session row is gone.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'b7e4d2a91c3f'
down_revision = 'a1f3c7d92e10'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('learning_sessions',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('subject', sa.String(length=32), nullable=False),
    sa.Column('mode', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('plan', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('skills_before', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('active_seconds', sa.Integer(), nullable=False),
    sa.Column('counted', sa.Boolean(), nullable=False),
    sa.Column('counted_local_date', sa.Date(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_learning_sessions_user_status', 'learning_sessions', ['user_id', 'status'], unique=False)
    op.create_index('uq_learning_sessions_user_counted_day', 'learning_sessions', ['user_id', 'counted_local_date'],
                    unique=True, postgresql_where=sa.text('counted'))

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

    op.create_table('rhythm_pauses',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rhythm_pauses_user_id'), 'rhythm_pauses', ['user_id'], unique=False)

    op.add_column('task_attempts', sa.Column('session_id', sa.UUID(), nullable=True))
    op.add_column('task_attempts', sa.Column('session_block', sa.String(length=16), nullable=True))
    op.create_index(op.f('ix_task_attempts_session_id'), 'task_attempts', ['session_id'], unique=False)
    op.create_foreign_key('task_attempts_session_id_fkey', 'task_attempts', 'learning_sessions',
                          ['session_id'], ['id'], ondelete='SET NULL')

    op.add_column('xp_events', sa.Column('session_id', sa.UUID(), nullable=True))
    op.create_foreign_key('xp_events_session_id_fkey', 'xp_events', 'learning_sessions',
                          ['session_id'], ['id'], ondelete='CASCADE')


def downgrade() -> None:
    op.drop_constraint('xp_events_session_id_fkey', 'xp_events', type_='foreignkey')
    op.drop_column('xp_events', 'session_id')
    op.drop_constraint('task_attempts_session_id_fkey', 'task_attempts', type_='foreignkey')
    op.drop_index(op.f('ix_task_attempts_session_id'), table_name='task_attempts')
    op.drop_column('task_attempts', 'session_block')
    op.drop_column('task_attempts', 'session_id')
    op.drop_index(op.f('ix_rhythm_pauses_user_id'), table_name='rhythm_pauses')
    op.drop_table('rhythm_pauses')
    op.drop_index(op.f('ix_rhythm_goal_changes_user_id'), table_name='rhythm_goal_changes')
    op.drop_table('rhythm_goal_changes')
    op.drop_index('uq_learning_sessions_user_counted_day', table_name='learning_sessions',
                  postgresql_where=sa.text('counted'))
    op.drop_index('ix_learning_sessions_user_status', table_name='learning_sessions')
    op.drop_table('learning_sessions')
