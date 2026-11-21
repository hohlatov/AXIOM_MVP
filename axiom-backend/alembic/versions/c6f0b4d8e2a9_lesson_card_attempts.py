"""practice_attempts.session_id/session_block: lesson answers on Valentina's cards belong to a lesson

Revision ID: c6f0b4d8e2a9
Revises: b5e9a3c7d1f8
Create Date: 2026-11-21
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'c6f0b4d8e2a9'
down_revision = 'b5e9a3c7d1f8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Ответы занятия по карточкам её банка: к какому занятию и этапу относятся (как task_attempts.session_id)
    op.add_column('practice_attempts', sa.Column('session_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('practice_attempts', sa.Column('session_block', sa.String(length=16), nullable=True))
    op.create_foreign_key('fk_practice_attempts_session', 'practice_attempts', 'learning_sessions',
                          ['session_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_practice_attempts_session_id', 'practice_attempts', ['session_id'])


def downgrade() -> None:
    op.drop_index('ix_practice_attempts_session_id', table_name='practice_attempts')
    op.drop_constraint('fk_practice_attempts_session', 'practice_attempts', type_='foreignkey')
    op.drop_column('practice_attempts', 'session_block')
    op.drop_column('practice_attempts', 'session_id')
