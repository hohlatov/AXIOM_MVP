"""user goal: target grade, study days, goal_set_at

Revision ID: e8f1b3c62d04
Revises: d5e2a8c41f90
Create Date: 2026-09-22 12:00:00.000000

Student path, step 02: three questions right after registration. goal_set_at
marks that the goal screen was answered or skipped, so it is shown once.
Existing users get NULL and will see the screen on their next visit.
"""
from alembic import op
import sqlalchemy as sa


revision = 'e8f1b3c62d04'
down_revision = 'd5e2a8c41f90'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('target_grade', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('study_days', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('goal_set_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'goal_set_at')
    op.drop_column('users', 'study_days')
    op.drop_column('users', 'target_grade')
