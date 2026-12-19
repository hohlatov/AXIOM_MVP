"""«Моя страница»: профиль, журнал коинов, подарки

Revision ID: a2d7e4c9b1f6
Revises: f9c3e7a1b5d2
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a2d7e4c9b1f6'
down_revision = 'f9c3e7a1b5d2'
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _user(name='user_id', **kw):
    return sa.Column(name, UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), **kw)


def _json(name, default):
    return sa.Column(name, postgresql.JSONB(), server_default=default, nullable=False)


def _created():
    return sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        'game_profiles',
        _user(primary_key=True),
        sa.Column('nickname', sa.String(24), server_default='', nullable=False),
        sa.Column('motto', sa.String(80), server_default='', nullable=False),
        _json('look', '{}'), _json('settings', '{}'), _json('showcase', '[]'), _json('stickers', '[]'),
        sa.Column('freezes', sa.Integer(), server_default='0', nullable=False),
        _json('frozen_days', '[]'),
        sa.Column('last_level', sa.Integer(), server_default='0', nullable=False),
        sa.Column('allow_pranks', sa.Boolean(), server_default='false', nullable=False),
        _created(),
    )
    op.create_table(
        'coin_events',
        sa.Column('id', UUID, primary_key=True),
        _user(nullable=False),
        sa.Column('ref', sa.String(200), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(160), nullable=False),
        _created(),
        sa.UniqueConstraint('user_id', 'ref', name='uq_coin_events_user_ref'),
    )
    op.create_index('ix_coin_events_user_created', 'coin_events', ['user_id', 'created_at'])
    op.create_table(
        'gifts',
        sa.Column('id', UUID, primary_key=True),
        _user(nullable=False),
        sa.Column('request_id', UUID, nullable=False),
        sa.Column('item_id', sa.String(40), nullable=False),
        sa.Column('code', sa.String(16), nullable=False, unique=True),
        _user('recipient_id', nullable=True),
        sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('effect_id', sa.String(40), nullable=True),
        sa.Column('dismissed', sa.Boolean(), server_default='false', nullable=False),
        _created(),
        sa.UniqueConstraint('user_id', 'request_id', name='uq_gifts_user_request'),
    )
    op.create_index('ix_gifts_user_id', 'gifts', ['user_id'])
    op.create_index('ix_gifts_recipient_id', 'gifts', ['recipient_id'])


def downgrade() -> None:
    op.drop_table('gifts')
    op.drop_table('coin_events')
    op.drop_table('game_profiles')
