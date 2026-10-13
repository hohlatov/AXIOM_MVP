"""Reminders: opt-in daily e-mail reminder for «Пятиминутка»

Revision ID: l8a3d0f47b69
Revises: k7f2c9e36a58
Create Date: 2026-10-13

Feature B (docs/product): a student opts in to a reminder at a chosen local hour on study days; last_reminder_date
keeps it to one message a day. Telegram is unreachable from the production server, so the first channel is e-mail.
"""
from alembic import op
import sqlalchemy as sa


revision = 'l8a3d0f47b69'
down_revision = 'k7f2c9e36a58'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('reminders_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('users', sa.Column('reminder_hour', sa.Integer(), nullable=False, server_default='17'))
    op.add_column('users', sa.Column('last_reminder_date', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'last_reminder_date')
    op.drop_column('users', 'reminder_hour')
    op.drop_column('users', 'reminders_enabled')
