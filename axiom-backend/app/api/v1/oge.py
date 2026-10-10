"""
«Варианты ОГЭ»: полный вариант части 1 и тренировка по номерам (docs/architecture/valentina-ui-migration.md, фаза 1).

Банк — задания Валентины (source="oge", app/content/oge_import.py). В отличие от её сервиса прогресс хранится у нас:
ответ записывается той же функцией, что и в практике (попытка, XP, журнал ошибок, карта навыков), а вариант —
учебной сессией mode="oge_variant", поэтому его можно продолжить с другого устройства и он попадает в метрики.
"""
import random
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.progress import xp_total
from app.api.v1.trainer import record_answer
from app.core import progress as rules
from app.core.config import settings
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.session import LearningSession
from app.models.trainer import OgeContext, TrainerTask
from app.models.user import User
from app.schemas.oge import (
    OgeAnswerIn, OgeAnswerOut, OgeBlockOut, OgeCatalogOut, OgeContextOut, OgeNumberOut, OgeNumberTasksOut,
    OgeTaskOut, OgeVariantOut,
)

router = APIRouter(prefix="/oge", tags=["oge"])

SOURCE = "oge"
MODE = "oge_variant"
PART1 = range(1, 20)


def require_oge() -> None:
    if not settings.oge_tasks_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Варианты ОГЭ пока недоступны")


def answer_format(task: TrainerTask) -> str | None:
    """Подсказка формата для №13 (интервалы) — как у Валентины: показывает форму записи, не раскрывая ответа."""
    if task.oge_number != 13:
        return None
    answer = task.correct_answer
    if "∪" in answer:
        return "Например: (-∞; -2] ∪ [3; +∞). Границы разделяйте ; или запятой, дробь — 5/2, десятичную — 2,5."
    if any(ch in answer for ch in "()[]"):
        return "Например: (1/2; 3,5). Границы разделяйте ; или запятой, дробь — через /, десятичную — через запятую."
    return "Введите ответ числом. Если значений несколько — через ; или запятую. Дробь — 5/2, десятичная — 2,5."


def task_out(t: TrainerTask) -> OgeTaskOut:
    return OgeTaskOut(id=t.id, number=t.oge_number, topic=t.topic, subtopic=t.subtopic_title, difficulty=t.difficulty,
                      question=t.question, options=t.options, visual=t.visual, answer_format=answer_format(t),
                      context_key=t.context_key)


def context_out(c: OgeContext) -> OgeContextOut:
    return OgeContextOut(key=c.key, topic=c.topic, subtopic=c.subtopic, text=c.text, images=c.images, table=c.table)


async def _oge_task(db: AsyncSession, task_id: uuid.UUID) -> TrainerTask:
    task = await db.get(TrainerTask, task_id)
    if not task or task.source != SOURCE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    return task


@router.get("/catalog", response_model=OgeCatalogOut, dependencies=[Depends(require_oge)])
async def catalog(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(TrainerTask.oge_number, func.min(TrainerTask.topic), func.count())
        .where(TrainerTask.source == SOURCE).group_by(TrainerTask.oge_number).order_by(TrainerTask.oge_number)
    )).all()
    return OgeCatalogOut(numbers=[OgeNumberOut(number=n, title=title, count=count) for n, title, count in rows if n in PART1])


@router.get("/numbers/{number}", response_model=OgeNumberTasksOut, dependencies=[Depends(require_oge)])
async def tasks_by_number(number: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Тренировка по номеру 6–19: все варианты этого номера, в постоянном порядке банка."""
    if not 6 <= number <= 19:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Задания 1–5 решаются блоком с общим условием, 20–25 пока недоступны")
    tasks = (await db.scalars(
        select(TrainerTask).where(TrainerTask.source == SOURCE, TrainerTask.oge_number == number)
        .order_by(TrainerTask.difficulty, TrainerTask.external_id)
    )).all()
    return OgeNumberTasksOut(number=number, tasks=[task_out(t) for t in tasks])


@router.get("/blocks", response_model=list[OgeBlockOut], dependencies=[Depends(require_oge)])
async def blocks(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Задания 1–5: практико-ориентированные блоки с общим условием (все задания блока)."""
    contexts = (await db.scalars(select(OgeContext).order_by(OgeContext.subtopic, OgeContext.key))).all()
    tasks = (await db.scalars(
        select(TrainerTask).where(TrainerTask.source == SOURCE, TrainerTask.context_key.is_not(None))
        .order_by(TrainerTask.oge_number, TrainerTask.external_id)
    )).all()
    by_ctx = defaultdict(list)
    for t in tasks:
        by_ctx[t.context_key].append(t)
    return [OgeBlockOut(context=context_out(c), tasks=[task_out(t) for t in by_ctx[c.key]]) for c in contexts]


async def _variant_out(db: AsyncSession, session: LearningSession) -> OgeVariantOut:
    plan = session.plan
    ids = [uuid.UUID(plan["tasks"][str(n)]) for n in PART1]
    tasks = {t.id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.id.in_(ids)))).all()}
    context = await db.get(OgeContext, plan["context"])
    answers = plan.get("answers", {})
    return OgeVariantOut(
        id=session.id, context=context_out(context), tasks=[task_out(tasks[i]) for i in ids],
        solved=sorted(int(n) for n, ok in answers.items() if ok), answered=sorted(int(n) for n in answers),
        total=len(PART1), finished=session.status != "active",
    )


async def _active_variant(db: AsyncSession, user: User) -> LearningSession | None:
    return await db.scalar(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.mode == MODE,
                                      LearningSession.status == "active").order_by(LearningSession.started_at.desc())
    )


@router.post("/variants", response_model=OgeVariantOut, dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def new_variant(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Новый вариант части 1: случайный полный блок 1–5 и по одному случайному заданию 6–19.
    Незаконченный прошлый вариант закрывается — одновременно идёт только один."""
    contexts = (await db.scalars(select(OgeContext).where(OgeContext.complete.is_(True)))).all()
    if not contexts:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Банк вариантов не загружен")
    context = random.choice(contexts)
    pool = defaultdict(list)
    for t in (await db.scalars(select(TrainerTask).where(TrainerTask.source == SOURCE))).all():
        if t.oge_number in PART1 and (t.oge_number > 5 or t.context_key == context.key):
            pool[t.oge_number].append(t)
    missing = [n for n in PART1 if not pool[n]]
    if missing:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"В банке нет заданий № {missing}")

    now = datetime.now(timezone.utc)
    previous = await _active_variant(db, user)
    if previous:
        previous.status, previous.finished_at = "abandoned", now
    session = LearningSession(
        id=uuid.uuid4(), user_id=user.id, subject="math", mode=MODE, status="active", started_at=now,
        plan={"context": context.key, "tasks": {str(n): str(random.choice(pool[n]).id) for n in PART1}, "answers": {}},
    )
    db.add(session)
    await db.commit()
    return await _variant_out(db, session)


@router.get("/variants/current", response_model=OgeVariantOut | None, dependencies=[Depends(require_oge)])
async def current_variant(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await _active_variant(db, user)
    return await _variant_out(db, session) if session else None


@router.post("/variants/{variant_id}/finish", response_model=OgeVariantOut,
             dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def finish_variant(variant_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await db.get(LearningSession, variant_id)
    if not session or session.user_id != user.id or session.mode != MODE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Вариант не найден")
    if session.status == "active":
        session.status, session.finished_at = "completed", datetime.now(timezone.utc)
        await db.commit()
    return await _variant_out(db, session)


@router.post("/answer", response_model=OgeAnswerOut, dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def answer(payload: OgeAnswerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Ответ на задание ОГЭ — из варианта или из тренировки по номерам. В варианте номер засчитывается решённым
    после первого верного ответа; повторные попытки разрешены, как на тренировке."""
    task = await _oge_task(db, payload.task_id)
    session = None
    if payload.variant_id:
        session = await db.get(LearningSession, payload.variant_id)
        if (not session or session.user_id != user.id or session.mode != MODE or session.status != "active"
                or session.plan["tasks"].get(str(task.oge_number)) != str(task.id)):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание не из текущего варианта")

    level_before = rules.level_for_xp(await xp_total(db, user.id)).level
    attempt, progress = await record_answer(db, user, task, payload.answer, session_id=session.id if session else None,
                                            block="oge")
    solved = None
    if session:
        answers = dict(session.plan.get("answers", {}))
        key = str(task.oge_number)
        answers[key] = bool(answers.get(key)) or attempt.is_correct
        session.plan = {**session.plan, "answers": answers}   # новый dict: JSONB отслеживается по присваиванию
        solved = sum(1 for ok in answers.values() if ok)
    await db.commit()

    level_after = rules.level_for_xp(await xp_total(db, user.id))
    return OgeAnswerOut(
        is_correct=attempt.is_correct, correct_answer=task.correct_answer, explanation=task.explanation,
        xp_awarded=progress.xp_awarded, xp_total=level_after.xp_total, level=level_after.level,
        level_up=level_after.level > level_before, mistake_id=progress.mistake_id, mistakes_fixed=progress.mistakes_fixed,
        error_code=progress.error_code, error_title=progress.error_title, error_hint=progress.error_hint,
        variant_solved=solved,
    )
