"""practice_attempts.task_text: the task as the student saw it, for the action log

Журнал действий (docs/security/user-action-log.md) показывает ответ в практике и в занятиях «Пути», но задание — только
id карточки её банка: что именно решал ученик, не понять. Храним начало условия (до 300 символов). Старые попытки —
без текста.

Revision ID: e8b2d6f0a4c1
Revises: d7a1c5e9f3b2
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa


revision = 'e8b2d6f0a4c1'
down_revision = 'd7a1c5e9f3b2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('practice_attempts', sa.Column('task_text', sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column('practice_attempts', 'task_text')
