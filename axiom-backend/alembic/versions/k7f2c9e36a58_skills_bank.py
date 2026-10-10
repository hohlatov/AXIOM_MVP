"""Skills bank: skill fields on trainer_tasks and cached skill theory

Revision ID: k7f2c9e36a58
Revises: j6e1b8d25f47
Create Date: 2026-10-10

Phase 3 of the Valentina migration (docs/architecture/valentina-ui-migration.md): tasks of the skills bank
(source="skills") need the skill title, answer type, whether a written solution is required and the student's
workspace (short / solution / graph / geometry); skill ids in her catalogue are up to 37 chars. skill_theory keeps
the theory generated once per skill by her model, so it is not paid for (and not different) on every opening.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'k7f2c9e36a58'
down_revision = 'j6e1b8d25f47'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('trainer_tasks', 'skill_id', type_=sa.String(64), existing_type=sa.String(24), existing_nullable=True)
    op.add_column('trainer_tasks', sa.Column('skill_title', sa.String(128), nullable=True))
    op.add_column('trainer_tasks', sa.Column('answer_type', sa.String(16), nullable=True))
    op.add_column('trainer_tasks', sa.Column('requires_solution', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('trainer_tasks', sa.Column('workspace_type', sa.String(16), nullable=True))
    op.add_column('trainer_tasks', sa.Column('auto_check', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index('ix_trainer_tasks_subtopic_id', 'trainer_tasks', ['subtopic_id'])
    op.create_table(
        'skill_theory',
        sa.Column('skill_id', sa.String(64), primary_key=True),
        sa.Column('subtopic_id', sa.String(16), nullable=False),
        sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('skill_theory')
    op.drop_index('ix_trainer_tasks_subtopic_id', table_name='trainer_tasks')
    op.drop_column('trainer_tasks', 'auto_check')
    op.drop_column('trainer_tasks', 'workspace_type')
    op.drop_column('trainer_tasks', 'requires_solution')
    op.drop_column('trainer_tasks', 'answer_type')
    op.drop_column('trainer_tasks', 'skill_title')
    # Задания навыков с длинными skill_id удаляются вместе с их попытками до сужения столбца (откат — только на стенде).
    op.execute("DELETE FROM mistakes WHERE task_id IN (SELECT id FROM trainer_tasks WHERE source = 'skills')")
    op.execute("DELETE FROM task_attempts WHERE task_id IN (SELECT id FROM trainer_tasks WHERE source = 'skills')")
    op.execute("DELETE FROM trainer_tasks WHERE source = 'skills'")
    op.alter_column('trainer_tasks', 'skill_id', type_=sa.String(24), existing_type=sa.String(64), existing_nullable=True)
