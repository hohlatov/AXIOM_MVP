"""Правки заданий командой поверх банков (docs/architecture/admin-panel.md §6.4, находка Н1).

- Правка пишется прямо в задание (её видят все подборки без изменений) и в task_edits — история и откат.
- Импорт банка перезаписывает поля задания только при новой версии банка. После импорта apply_task_edits накатывает
  правки заново: если банк это поле не менял (в задании снова bank_value) — правка возвращается; если менял — правка
  становится «conflict»: в задании остаётся новая версия банка, команда решает в админке.
- «Снято с выдачи» — TrainerTask.disabled_at; банки его не трогают; в подборках — active_task().
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content import TaskEdit
from app.models.trainer import TrainerTask

EDITABLE_FIELDS = ("question", "options", "correct_answer", "explanation")


def active_task():
    """Условие для подборок заданий: снятые с выдачи не попадают никуда."""
    return TrainerTask.disabled_at.is_(None)


async def latest_active_edits(db: AsyncSession, task_ids=None) -> dict[tuple, TaskEdit]:
    query = select(TaskEdit).where(TaskEdit.status == "active").order_by(TaskEdit.created_at)
    if task_ids is not None:
        query = query.where(TaskEdit.task_id.in_(task_ids))
    latest: dict[tuple, TaskEdit] = {}
    for edit in (await db.scalars(query)).all():
        latest[(edit.task_id, edit.field)] = edit   # по времени — последняя побеждает
    return latest


async def apply_task_edits(db: AsyncSession) -> dict[str, int]:
    """После импорта банков: вернуть правки, которые импорт затёр, и пометить конфликты."""
    edits = await latest_active_edits(db)
    tasks = {t.id: t for t in (await db.scalars(select(TrainerTask).where(
        TrainerTask.id.in_({task_id for task_id, _ in edits})))).all()} if edits else {}
    reapplied = conflicts = 0
    for (task_id, field), edit in edits.items():
        task = tasks.get(task_id)
        if task is None:
            continue
        current = getattr(task, field)
        if current == edit.new_value:
            continue
        if current == edit.bank_value:
            setattr(task, field, edit.new_value)
            reapplied += 1
        else:
            edit.status = "conflict"
            conflicts += 1
    await db.commit()
    return {"reapplied": reapplied, "conflicts": conflicts}
