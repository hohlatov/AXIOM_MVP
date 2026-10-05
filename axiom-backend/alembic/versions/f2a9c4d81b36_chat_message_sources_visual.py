"""chat messages: sources and visual_spec of assistant answers

Revision ID: f2a9c4d81b36
Revises: e8f1b3c62d04
Create Date: 2026-10-05

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'f2a9c4d81b36'
down_revision = 'e8f1b3c62d04'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('chat_messages', sa.Column('sources', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('chat_messages', sa.Column('visual_spec', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('chat_messages', 'visual_spec')
    op.drop_column('chat_messages', 'sources')
