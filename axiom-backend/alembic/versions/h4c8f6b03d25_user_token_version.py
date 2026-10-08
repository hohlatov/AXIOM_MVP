"""users.token_version: server-side revocation of sessions

Revision ID: h4c8f6b03d25
Revises: g3b7e5a92c14
Create Date: 2026-10-08

Tokens carry the version in the "ver" claim; a password reset bumps it, so earlier tokens stop working.
Existing users start at 0 and tokens issued before this change (no claim) count as version 0, so nobody is logged out.
"""
from alembic import op
import sqlalchemy as sa


revision = 'h4c8f6b03d25'
down_revision = 'g3b7e5a92c14'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('token_version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('users', 'token_version')
