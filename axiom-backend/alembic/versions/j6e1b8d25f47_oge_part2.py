"""OGE part 2: private grading data on trainer_tasks and oge_submissions

Revision ID: j6e1b8d25f47
Revises: i5d9a7c14e36
Create Date: 2026-10-10

Tasks 20-25 (docs/architecture/valentina-ui-migration.md, phase 2): trainer_tasks.grading keeps criteria, reference
solution and the reference graph / construction (never sent to students); oge_submissions keeps a student's extended
solution and the grading result. Submissions are deleted with the user.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'j6e1b8d25f47'
down_revision = 'i5d9a7c14e36'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('trainer_tasks', sa.Column('grading', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_table(
        'oge_submissions',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('task_id', sa.UUID(), sa.ForeignKey('trainer_tasks.id'), nullable=False),
        sa.Column('session_id', sa.UUID(), sa.ForeignKey('learning_sessions.id', ondelete='SET NULL'), nullable=True),
        sa.Column('work', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('score', sa.Integer(), nullable=True),
        sa.Column('max_score', sa.Integer(), nullable=False),
        sa.Column('ai_used', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_oge_submissions_user_id', 'oge_submissions', ['user_id'])
    op.create_index('ix_oge_submissions_task_id', 'oge_submissions', ['task_id'])


def downgrade() -> None:
    op.drop_index('ix_oge_submissions_task_id', table_name='oge_submissions')
    op.drop_index('ix_oge_submissions_user_id', table_name='oge_submissions')
    op.drop_table('oge_submissions')
    op.drop_column('trainer_tasks', 'grading')
