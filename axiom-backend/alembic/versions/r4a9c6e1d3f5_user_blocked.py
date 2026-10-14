"""Admin panel step 4: block a user's sign-in

Revision ID: r4a9c6e1d3f5
Revises: q3f8b5d9c2e4
Create Date: 2026-10-14

docs/architecture/admin-panel.md §6.5: the owner can block sign-in (abuse, a parent's request) without deleting data.
"""
from alembic import op
import sqlalchemy as sa


revision = 'r4a9c6e1d3f5'
down_revision = 'q3f8b5d9c2e4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('blocked_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'blocked_at')
