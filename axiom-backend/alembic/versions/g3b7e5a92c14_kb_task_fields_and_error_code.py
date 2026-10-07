"""kb task fields on trainer_tasks and mistakes.error_code

Revision ID: g3b7e5a92c14
Revises: f2a9c4d81b36
Create Date: 2026-10-07

Tasks imported from Valentina's knowledge base (docs/architecture/ai-integration.md, phase 2):
external id, catalogue subtopic/skill, content version, per-distractor error hints, notation.
Mistakes get the error code matched from a known distractor. All columns nullable or defaulted,
existing rows are unaffected.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'g3b7e5a92c14'
down_revision = 'f2a9c4d81b36'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('trainer_tasks', sa.Column('external_id', sa.String(length=32), nullable=True))
    op.add_column('trainer_tasks', sa.Column('subtopic_id', sa.String(length=16), nullable=True))
    op.add_column('trainer_tasks', sa.Column('skill_id', sa.String(length=24), nullable=True))
    op.add_column('trainer_tasks', sa.Column('kb_version', sa.String(length=16), nullable=True))
    op.add_column('trainer_tasks', sa.Column('error_hints', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('trainer_tasks', sa.Column('notation', sa.String(length=8), server_default='plain', nullable=False))
    op.create_unique_constraint('uq_trainer_tasks_external_id', 'trainer_tasks', ['external_id'])
    op.add_column('mistakes', sa.Column('error_code', sa.String(length=48), nullable=True))


def downgrade() -> None:
    op.drop_column('mistakes', 'error_code')
    op.drop_constraint('uq_trainer_tasks_external_id', 'trainer_tasks', type_='unique')
    op.drop_column('trainer_tasks', 'notation')
    op.drop_column('trainer_tasks', 'error_hints')
    op.drop_column('trainer_tasks', 'kb_version')
    op.drop_column('trainer_tasks', 'skill_id')
    op.drop_column('trainer_tasks', 'subtopic_id')
    op.drop_column('trainer_tasks', 'external_id')
