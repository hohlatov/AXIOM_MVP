"""Admin panel step 3: content corrections — task edits history and «снять с выдачи»

Revision ID: q3f8b5d9c2e4
Revises: p2e7a4c8b1d3
Create Date: 2026-10-14

docs/architecture/admin-panel.md §6.4. The team fixes tasks without touching bank files: an edit is written into the
task row and into task_edits (history, revert); after a new bank version is imported, edits are re-applied when the bank
did not change that field, otherwise marked «conflict». disabled_at hides a task from every picker; bank imports never
touch it.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'q3f8b5d9c2e4'
down_revision = 'p2e7a4c8b1d3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('trainer_tasks', sa.Column('disabled_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('trainer_tasks', sa.Column('disabled_reason', sa.String(length=300), nullable=True))
    op.create_table(
        'task_edits',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('task_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('trainer_tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('field', sa.String(length=24), nullable=False),
        sa.Column('bank_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('reason', sa.String(length=300), nullable=True),
        sa.Column('status', sa.String(length=12), nullable=False, server_default='active'),
        sa.Column('author_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('author_email', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_task_edits_task_id', 'task_edits', ['task_id'])


def downgrade() -> None:
    op.drop_index('ix_task_edits_task_id', table_name='task_edits')
    op.drop_table('task_edits')
    op.drop_column('trainer_tasks', 'disabled_reason')
    op.drop_column('trainer_tasks', 'disabled_at')
