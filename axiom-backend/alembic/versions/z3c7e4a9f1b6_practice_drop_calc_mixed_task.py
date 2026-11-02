"""practice_states: drop the current OGE 12 task of the removed calc_mixed stage (Valentina's 656a2d7)

Её движок больше не знает карточек этапа «Смешанные расчёты»: проверка такого задания отвечает 422, а кнопки
«другое задание» у ученика нет — он застрял бы на №12. Сбрасываем текущее задание: без него клиент сам просит
следующее. Квитанции не трогаем — пройденные этапы засчитываются и дальше.

Revision ID: z3c7e4a9f1b6
Revises: y2b6d3f8e0a5
Create Date: 2026-11-02
"""
from alembic import op


revision = 'z3c7e4a9f1b6'
down_revision = 'y2b6d3f8e0a5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE practice_states SET task = NULL, context_token = NULL, help_token = NULL "
        "WHERE number = 12 AND task->>'skill_id' = 'calc_mixed'"
    )


def downgrade() -> None:
    pass  # сброшенное задание не восстановить и не нужно: этапа больше нет
