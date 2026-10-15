"""Parent weekly report: parent e-mail with confirmation

Revision ID: t7c1e8a3f5b9
Revises: s5b0d7f2e4a6
Create Date: 2026-10-15

docs/product/growth-features.md A2. A student adds a parent's e-mail; reports go only after the parent confirms it
from the e-mail (a page with a button — link scanners must not confirm on their own). One report a week.
"""
from alembic import op
import sqlalchemy as sa


revision = 't7c1e8a3f5b9'
down_revision = 's5b0d7f2e4a6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('parent_email', sa.String(length=255), nullable=True))
    op.add_column('users', sa.Column('parent_confirmed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('parent_report_last_sent', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'parent_report_last_sent')
    op.drop_column('users', 'parent_confirmed_at')
    op.drop_column('users', 'parent_email')
