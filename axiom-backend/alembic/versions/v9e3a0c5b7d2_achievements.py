"""Achievements: OGE task number mastered (kept even if the state drops later)

Revision ID: v9e3a0c5b7d2
Revises: u8d2f9b4a6c1
Create Date: 2026-10-16

docs/product/growth-features.md R6.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'v9e3a0c5b7d2'
down_revision = 'u8d2f9b4a6c1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'achievements',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('earned_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('seen_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('uq_achievements_user_number', 'achievements', ['user_id', 'number'], unique=True)


def downgrade() -> None:
    op.drop_index('uq_achievements_user_number', table_name='achievements')
    op.drop_table('achievements')
