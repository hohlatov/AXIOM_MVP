"""Consent version: which edition of /consent and /privacy the user agreed to

Revision ID: n0c5e2a69f81
Revises: m9b4e1c58d70
Create Date: 2026-10-14

The consent checkbox now links to published documents (frontend /consent, /privacy). Storing the edition lets us
show which text a user accepted. Earlier accounts keep NULL: they consented before the documents were published.
"""
from alembic import op
import sqlalchemy as sa


revision = 'n0c5e2a69f81'
down_revision = 'm9b4e1c58d70'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('consent_version', sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'consent_version')
