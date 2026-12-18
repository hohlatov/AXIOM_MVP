"""idempotency_keys: the server recognises a resent answer (hypothesis E3)

Замер E3 (docs/qa/e3-answers-bad-network.md): при обрыве ответ на задание ОГЭ доходит до сервера, но ответ сервера —
нет; ученик обновляет страницу и отправляет снова, и попытка записывается второй раз. Браузер теперь шлёт ключ
Idempotency-Key, сервер хранит его сутки вместе с готовым ответом и на повтор возвращает тот же ответ.

Revision ID: f9c3e7a1b5d2
Revises: e8b2d6f0a4c1
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'f9c3e7a1b5d2'
down_revision = 'e8b2d6f0a4c1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'idempotency_keys',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('key', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('scope', sa.String(32), nullable=False),
        sa.Column('response', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'key', name='uq_idempotency_keys_user_key'),
    )
    op.create_index('ix_idempotency_keys_created_at', 'idempotency_keys', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_idempotency_keys_created_at', table_name='idempotency_keys')
    op.drop_table('idempotency_keys')
