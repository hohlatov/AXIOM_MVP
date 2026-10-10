"""OGE variant bank: oge_contexts and OGE fields on trainer_tasks

Revision ID: i5d9a7c14e36
Revises: h4c8f6b03d25
Create Date: 2026-10-10

Part 1 of the OGE task bank from Valentina's service (docs/architecture/valentina-ui-migration.md, phase 1):
shared contexts for tasks 1–5, and on trainer_tasks the OGE task number, subtopic title, drawing data and context link.
All new columns are nullable, existing rows are unaffected.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'i5d9a7c14e36'
down_revision = 'h4c8f6b03d25'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'oge_contexts',
        sa.Column('key', sa.String(length=32), primary_key=True),
        sa.Column('topic', sa.String(length=128), nullable=True),
        sa.Column('subtopic', sa.String(length=128), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('images', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('table', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('complete', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('bank_version', sa.String(length=16), nullable=False),
    )
    op.add_column('trainer_tasks', sa.Column('oge_number', sa.Integer(), nullable=True))
    op.add_column('trainer_tasks', sa.Column('subtopic_title', sa.String(length=128), nullable=True))
    op.add_column('trainer_tasks', sa.Column('visual', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('trainer_tasks', sa.Column('context_key', sa.String(length=32), nullable=True))
    op.create_index('ix_trainer_tasks_oge_number', 'trainer_tasks', ['oge_number'])
    op.create_foreign_key('fk_trainer_tasks_context_key', 'trainer_tasks', 'oge_contexts', ['context_key'], ['key'])


def downgrade() -> None:
    op.drop_constraint('fk_trainer_tasks_context_key', 'trainer_tasks', type_='foreignkey')
    op.drop_index('ix_trainer_tasks_oge_number', table_name='trainer_tasks')
    op.drop_column('trainer_tasks', 'context_key')
    op.drop_column('trainer_tasks', 'visual')
    op.drop_column('trainer_tasks', 'subtopic_title')
    op.drop_column('trainer_tasks', 'oge_number')
    op.drop_table('oge_contexts')
