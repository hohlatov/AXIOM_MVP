"""Feedback reports: category, task link, context, triage status

Revision ID: o1d6f3b7a092
Revises: n0c5e2a69f81
Create Date: 2026-10-14

«Сообщить об ошибке» on tasks and assistant answers (docs/product/pilot-metrics.md neighbour: pilot feedback loop).
A report without the task it is about is hard to act on, so it keeps the task id and a short context; the operator
triages reports on /admin/feedback (status new → done). Old rows are general feedback: category NULL, status new.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'o1d6f3b7a092'
down_revision = 'n0c5e2a69f81'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('feedback', sa.Column('category', sa.String(length=24), nullable=True))
    op.add_column('feedback', sa.Column('task_id', sa.String(length=64), nullable=True))
    op.add_column('feedback', sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('feedback', sa.Column('status', sa.String(length=12), nullable=False, server_default='new'))
    op.create_index('ix_feedback_status_created', 'feedback', ['status', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_feedback_status_created', table_name='feedback')
    op.drop_column('feedback', 'status')
    op.drop_column('feedback', 'context')
    op.drop_column('feedback', 'task_id')
    op.drop_column('feedback', 'category')
