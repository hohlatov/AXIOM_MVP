"""Class challenge: a shared goal of correct answers for a period

Revision ID: w0f4b1d6c8e3
Revises: v9e3a0c5b7d2
Create Date: 2026-10-16

docs/product/growth-features.md R7.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'w0f4b1d6c8e3'
down_revision = 'v9e3a0c5b7d2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'class_challenges',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('class_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('classrooms.id', ondelete='CASCADE'), nullable=False),
        sa.Column('goal', sa.Integer(), nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_class_challenges_class_id', 'class_challenges', ['class_id'])


def downgrade() -> None:
    op.drop_index('ix_class_challenges_class_id', table_name='class_challenges')
    op.drop_table('class_challenges')
