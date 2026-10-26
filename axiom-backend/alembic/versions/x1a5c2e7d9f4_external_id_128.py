"""trainer_tasks.external_id: 32 → 128 characters

Revision ID: x1a5c2e7d9f4
Revises: w0f4b1d6c8e3
Create Date: 2026-10-26

Valentina's skills bank (23.10) has task ids up to 60 characters, e.g. «skill:E-1.1.4-coverage-distance_between_negative_coordinates».
"""
from alembic import op
import sqlalchemy as sa


revision = 'x1a5c2e7d9f4'
down_revision = 'w0f4b1d6c8e3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('trainer_tasks', 'external_id', type_=sa.String(length=128), existing_type=sa.String(length=32),
                    existing_nullable=True)


def downgrade() -> None:
    op.alter_column('trainer_tasks', 'external_id', type_=sa.String(length=32), existing_type=sa.String(length=128),
                    existing_nullable=True)
