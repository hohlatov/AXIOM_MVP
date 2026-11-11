"""users.experiment_group: two groups for the experiment — full functionality and control without help

Revision ID: b5e9a3c7d1f8
Revises: a4d8f2b6c0e7
Create Date: 2026-11-11
"""
from alembic import op
import sqlalchemy as sa


revision = 'b5e9a3c7d1f8'
down_revision = 'a4d8f2b6c0e7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Зарегистрированные до эксперимента — full: их опыт не меняется; новым группу назначает сервер
    op.add_column('users', sa.Column('experiment_group', sa.String(length=16), nullable=False, server_default='full'))
    op.add_column('users', sa.Column('experiment_assigned_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'experiment_assigned_at')
    op.drop_column('users', 'experiment_group')
