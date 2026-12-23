"""Почта уникальна без учёта регистра букв

Иначе адрес администратора с другой заглавной буквой регистрировался вторым аккаунтом и получал права владельца.

Revision ID: c5a9d3e7f2b4
Revises: b4f8c2d6e1a3
Create Date: 2026-12-23
"""
from alembic import op
import sqlalchemy as sa

revision = 'c5a9d3e7f2b4'
down_revision = 'b4f8c2d6e1a3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    duplicates = op.get_bind().scalar(sa.text(
        "SELECT count(*) FROM (SELECT lower(email) FROM users WHERE email IS NOT NULL "
        "GROUP BY lower(email) HAVING count(*) > 1) t"))
    if duplicates:
        raise RuntimeError(f"Адресов, повторяющихся без учёта регистра: {duplicates}. "
                           "Объедините или переименуйте эти аккаунты и повторите миграцию.")
    op.create_index('uq_users_email_lower', 'users', [sa.text('lower(email)')], unique=True)


def downgrade() -> None:
    op.drop_index('uq_users_email_lower', table_name='users')
