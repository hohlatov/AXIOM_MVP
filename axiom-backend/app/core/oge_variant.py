"""Правило балла в идущем варианте ОГЭ: засчитывается только самостоятельный ответ.

  - часть 1, ответ вписывают — верный ответ дан до просмотра решения (описки исправлять можно);
  - часть 1, ответ выбирают  — верен первый выбор: дальше это перебор;
  - часть 2                  — лучший балл из проверок до просмотра образца.

Просмотр решения отмечается в plan["seen"] варианта: номер → время. Полученный балл отметка не отнимает.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import LearningSession
from app.models.trainer import TrainerTask

MODE = "oge_variant"
FIRST_PART2 = 20

NoPoint = Literal["solution", "choice"]


def max_score(task: TrainerTask) -> int:
    if task.oge_number < FIRST_PART2:
        return 1
    return int(((task.grading or {}).get("grading_focus") or {}).get("max_score", 2))


def scored_full(plan: dict[str, Any], task: TrainerTask) -> bool:
    """Весь балл за номер уже получен — решение можно показывать свободно."""
    num = str(task.oge_number)
    if task.oge_number < FIRST_PART2:
        return bool(plan.get("answers", {}).get(num))
    score = plan.get("part2", {}).get(num)
    return score is not None and score >= max_score(task)


def no_point(plan: dict[str, Any], task: TrainerTask) -> NoPoint | None:
    """Почему новый ответ на номер балла уже не даст; None — балл получен или его ещё можно получить."""
    num = str(task.oge_number)
    if scored_full(plan, task):
        return None
    if num in plan.get("seen", {}):
        return "solution"
    if task.options and num in plan.get("answers", {}):
        return "choice"
    return None


def solution_open(plan: dict[str, Any], task: TrainerTask) -> bool:
    return scored_full(plan, task) or str(task.oge_number) in plan.get("seen", {})


def with_seen(plan: dict[str, Any], task: TrainerTask) -> dict[str, Any]:
    """План с отметкой о просмотре. Новый dict: JSONB отслеживается по присваиванию."""
    if solution_open(plan, task):
        return plan
    return {**plan, "seen": {**plan.get("seen", {}), str(task.oge_number): datetime.now(timezone.utc).isoformat()}}


async def active_variant(db: AsyncSession, user_id: uuid.UUID) -> LearningSession | None:
    return await db.scalar(
        select(LearningSession).where(LearningSession.user_id == user_id, LearningSession.mode == MODE,
                                      LearningSession.status == "active")
        .order_by(LearningSession.started_at.desc()).limit(1)
    )


async def running_with_task(db: AsyncSession, user_id: uuid.UUID, task: TrainerTask) -> LearningSession | None:
    """Идущий вариант ученика, если задание — из него."""
    session = await active_variant(db, user_id) if task.oge_number else None
    if session and session.plan.get("tasks", {}).get(str(task.oge_number)) == str(task.id):
        return session
    return None


async def mark_solution_seen(db: AsyncSession, user_id: uuid.UUID, task: TrainerTask) -> None:
    """Решение задания показано вне варианта (журнал ошибок, тренировка, полный разбор в подсказке). Commit — за роутом.
    Вызывать до других записей роута: ответ в варианте блокирует сначала вариант, затем журнал и карту навыков."""
    session = await running_with_task(db, user_id, task)
    if not session:
        return
    await db.refresh(session, with_for_update=True)
    if session.status == "active":
        session.plan = with_seen(session.plan, task)
