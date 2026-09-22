"""trainer_tasks.source: bank vs generated

Revision ID: d5e2a8c41f90
Revises: c3b81f4d5a27
Create Date: 2026-09-22 10:00:00.000000

Generated math tasks (app/content/generators.py) are stored next to the
hand-written bank so attempts, mistakes and analogs work unchanged. The column
tells them apart for content review and analytics. Existing rows are "bank".
"""
from alembic import op
import sqlalchemy as sa


revision = 'd5e2a8c41f90'
down_revision = 'c3b81f4d5a27'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('trainer_tasks', sa.Column('source', sa.String(length=16), server_default='bank', nullable=False))


def downgrade() -> None:
    op.drop_column('trainer_tasks', 'source')
