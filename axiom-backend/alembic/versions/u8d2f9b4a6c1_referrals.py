"""Invite a friend: referral code, who invited, when the reward was given

Revision ID: u8d2f9b4a6c1
Revises: t7c1e8a3f5b9
Create Date: 2026-10-15

docs/product/growth-features.md A4. Reward only after the friend answers 10 tasks (against fake accounts).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'u8d2f9b4a6c1'
down_revision = 't7c1e8a3f5b9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('ref_code', sa.String(length=12), nullable=True))
    op.create_index('ix_users_ref_code', 'users', ['ref_code'], unique=True)
    op.add_column('users', sa.Column('referred_by', postgresql.UUID(as_uuid=True),
                                     sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
    op.add_column('users', sa.Column('referral_rewarded_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'referral_rewarded_at')
    op.drop_column('users', 'referred_by')
    op.drop_index('ix_users_ref_code', table_name='users')
    op.drop_column('users', 'ref_code')
