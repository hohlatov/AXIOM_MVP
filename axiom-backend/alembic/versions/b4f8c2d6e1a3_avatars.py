"""Картинка аватара на сервере

Revision ID: b4f8c2d6e1a3
Revises: a2d7e4c9b1f6
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'b4f8c2d6e1a3'
down_revision = 'a2d7e4c9b1f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'avatars',
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('image', sa.LargeBinary(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('avatars')
