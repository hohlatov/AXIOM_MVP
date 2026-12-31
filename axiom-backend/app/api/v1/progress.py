"""
Прогресс ученика — волна W0 геймификации (docs/product/user-scenarios/README.md):
XP и уровень (M04), журнал ошибок (M07), состояния владения темой (M01).

Правила — чистые функции в app/core/progress.py; здесь только чтение/запись
в БД. record_attempt_progress вызывается из POST /trainer/submit — одна точка,
где попытка превращается в XP, ошибку в журнале или исправление старой ошибки.
"""
import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.practice import _lesson as practice_lesson_out
from app.content.kb_import import visible_clause
from app.content.task_edits import active_task
from app.core import ai_client, card_mistakes, oge_topics, oge_variant
from app.core.error_match import find_by_code
from app.core import progress as rules
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.knowledge import KnowledgeState
from app.models.practice import PracticeAttempt
from app.models.progress import Mistake, XpEvent
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.progress import MistakeExample, MistakeOut, MistakeReviewOut, ProgressOut, ProgressSettingsIn
from app.schemas.practice import PracticeTaskOut
from app.schemas.trainer import TrainerTaskOut

router = APIRouter(tags=["progress"])
logger = logging.getLogger("axiom.progress")


# --- Чтение состояния -------------------------------------------------------


async def xp_total(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(await db.scalar(select(func.coalesce(func.sum(XpEvent.amount), 0)).where(XpEvent.user_id == user_id)))


@dataclass
class TopicStats:
    first_attempt_at: datetime | None
    last_correct_at: datetime | None


async def topic_stats(
    db: AsyncSession, user_id: uuid.UUID, subject: str, exclude_attempt_id: uuid.UUID | None = None
) -> dict[str, TopicStats]:
    conditions = [TaskAttempt.user_id == user_id, TrainerTask.subject == subject]
    if exclude_attempt_id:
        conditions.append(TaskAttempt.id != exclude_attempt_id)
    rows = (
        await db.execute(
            select(
                TrainerTask.topic,
                func.min(TaskAttempt.created_at),
                func.max(case((TaskAttempt.is_correct.is_(True), TaskAttempt.created_at))),
            )
            .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
            .where(*conditions)
            .group_by(TrainerTask.topic)
        )
    ).all()
    return {topic: TopicStats(first, last_correct) for topic, first, last_correct in rows}


def state_of(ks: KnowledgeState | None, stats: TopicStats | None) -> str:
    return rules.skill_state(
        ks.ability_score if ks else None,
        ks.attempts_count if ks else 0,
        stats.first_attempt_at if stats else None,
        stats.last_correct_at if stats else None,
    )


async def active_seconds_today(
    db: AsyncSession, user: User, now: datetime, exclude_attempt_id: uuid.UUID | None = None
) -> int:
    day_start = rules.local_day_start(now, rules.resolve_timezone(user.timezone))
    conditions = [TaskAttempt.user_id == user.id, TaskAttempt.created_at >= day_start]
    if exclude_attempt_id:
        conditions.append(TaskAttempt.id != exclude_attempt_id)
    stamps = (await db.scalars(select(TaskAttempt.created_at).where(*conditions))).all()
    return rules.active_seconds([*stamps, now])


# --- Запись результата попытки ------------------------------------------------


async def card_answer_xp(db: AsyncSession, user: User, card_id: str, now: datetime,
                         session_id: uuid.UUID | None = None) -> int:
    """XP за верный ответ на карточку — те же правила, что на нашем банке. Считается до записи текущей попытки."""
    previous = (await db.scalars(select(PracticeAttempt.assessment).where(
        PracticeAttempt.user_id == user.id, PracticeAttempt.task_id == card_id))).all()
    daily = rules.daily_multiplier(await active_seconds_today(db, user, now))
    base, bonus = rules.xp_for_answer(is_correct=True, already_solved="correct" in previous,
                                      first_attempt_on_task=not previous, daily=daily)
    for amount, reason in ((base, "correct_answer"), (bonus, "first_try_bonus")):
        if amount:
            db.add(XpEvent(user_id=user.id, amount=amount, reason=reason, session_id=session_id))
    return base + bonus


@dataclass
class AttemptProgress:
    xp_awarded: int
    mistake_id: uuid.UUID | None
    mistakes_fixed: int
    # Опознанная типовая ошибка (app/core/error_match.py): код, название и подсказка к ответу.
    error_code: str | None = None
    error_title: str | None = None
    error_hint: str | None = None


async def record_attempt_progress(
    db: AsyncSession, user: User, task: TrainerTask, attempt: TaskAttempt, now: datetime,
    error_code: str | None = None,
) -> AttemptProgress:
    """Вызывается до commit, после того как attempt добавлен в сессию."""
    previous = (
        await db.execute(
            select(TaskAttempt.is_correct).where(
                TaskAttempt.user_id == user.id, TaskAttempt.task_id == task.id, TaskAttempt.id != attempt.id
            )
        )
    ).scalars().all()
    already_solved = any(previous)
    first_attempt_on_task = not previous

    daily = rules.daily_multiplier(await active_seconds_today(db, user, now, exclude_attempt_id=attempt.id))
    base, bonus = rules.xp_for_answer(
        is_correct=attempt.is_correct, already_solved=already_solved,
        first_attempt_on_task=first_attempt_on_task, daily=daily,
    )
    awarded = 0
    for amount, reason in ((base, "correct_answer"), (bonus, "first_try_bonus")):
        if amount:
            db.add(XpEvent(user_id=user.id, amount=amount, reason=reason, attempt_id=attempt.id))
            awarded += amount

    mistake_id = None
    fixed = 0
    if not attempt.is_correct:
        existing = await db.scalar(
            select(Mistake).where(Mistake.user_id == user.id, Mistake.task_id == task.id, Mistake.status != "fixed")
        )
        if existing:
            mistake_id = existing.id
            if error_code and not existing.error_code:
                existing.error_code = error_code  # причина стала известна при повторной ошибке
        else:
            mistake = Mistake(
                id=uuid.uuid4(), user_id=user.id, task_id=task.id, subject=task.subject, topic=task.topic,
                status="open", submitted_answer=attempt.submitted_answer, attempt_id=attempt.id, created_at=now,
                error_code=error_code,
            )
            db.add(mistake)
            mistake_id = mistake.id
    elif first_attempt_on_task:
        # Исправление засчитывается только по *другому* заданию темы и только с первой
        # попытки: верный ответ на то же задание после показанного решения — это память,
        # а не понимание.
        to_fix = await db.scalar(
            select(Mistake)
            .where(
                Mistake.user_id == user.id, Mistake.topic == task.topic, Mistake.subject == task.subject,
                Mistake.status != "fixed", Mistake.task_id != task.id,
                Mistake.created_at < card_mistakes.fixable_before(user, now),
            )
            .order_by(Mistake.created_at)
            .limit(1)
        )
        if to_fix:
            to_fix.status = "fixed"
            to_fix.fixed_at = now
            to_fix.fixed_by_attempt_id = attempt.id
            fixed = 1
            fix_xp = round(rules.XP_MISTAKE_FIXED * daily)
            if fix_xp:
                db.add(XpEvent(user_id=user.id, amount=fix_xp, reason="mistake_fixed", attempt_id=attempt.id))
                awarded += fix_xp

    return AttemptProgress(xp_awarded=awarded, mistake_id=mistake_id, mistakes_fixed=fixed)


# --- API ----------------------------------------------------------------------


async def _progress_out(db: AsyncSession, user: User) -> ProgressOut:
    info = rules.level_for_xp(await xp_total(db, user.id))
    open_mistakes = await db.scalar(
        select(func.count()).select_from(Mistake).where(Mistake.user_id == user.id, Mistake.status != "fixed")
    )
    has_answers = await db.scalar(select(TaskAttempt.id).where(TaskAttempt.user_id == user.id).limit(1)) is not None
    return ProgressOut(
        level=info.level, xp_total=info.xp_total, xp_into_level=info.xp_into_level,
        xp_for_next_level=info.xp_for_next_level, open_mistakes=open_mistakes or 0, timezone=user.timezone,
        has_answers=has_answers,
    )


@router.get("/progress/me", response_model=ProgressOut)
async def read_progress(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await _progress_out(db, user)


@router.patch("/progress/settings", response_model=ProgressOut)
async def update_progress_settings(
    payload: ProgressSettingsIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    if payload.timezone is not None:
        if not rules.is_valid_timezone(payload.timezone):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Неизвестный часовой пояс")
        user.timezone = payload.timezone
    if payload.rhythm_goal is not None:
        # импорт внутри функции: progress.py импортируется из sessions.py, а тот —
        # из rhythm.py; на уровне модуля это дало бы циклический импорт
        from app.api.v1.rhythm import set_rhythm_goal

        set_rhythm_goal(user, payload.rhythm_goal)
    await db.commit()
    return await _progress_out(db, user)


def _card_mistake_out(m: Mistake) -> MistakeOut:
    return MistakeOut(
        id=m.id, task_id=None, subject=m.subject, topic=m.topic, status=m.status, question=m.card["statement"],
        submitted_answer=m.submitted_answer, created_at=m.created_at, reviewed_at=m.reviewed_at, fixed_at=m.fixed_at,
        oge_number=m.number, subtopic=m.card.get("skill") or None, card=PracticeTaskOut.model_validate(m.card),
    )


def _mistake_out(m: Mistake, task: TrainerTask | None) -> MistakeOut:
    if m.card is not None:
        return _card_mistake_out(m)
    error = find_by_code(task.error_hints, m.error_code)
    oge = task.source == "oge" and task.oge_number is not None
    return MistakeOut(
        oge_number=task.oge_number if oge else None,
        subtopic=oge_topics.subtopic_label(task.oge_number, task.subtopic_title) if oge and task.subtopic_title else None,
        id=m.id, task_id=m.task_id, subject=m.subject, topic=m.topic, status=m.status,
        question=task.question, submitted_answer=m.submitted_answer,
        created_at=m.created_at, reviewed_at=m.reviewed_at, fixed_at=m.fixed_at,
        error_code=m.error_code, error_title=error.title if error else None,
        error_hint=error.hint if error else None,
    )


@router.get("/mistakes", response_model=list[MistakeOut])
async def list_mistakes(
    status_filter: str = Query("active", alias="status", pattern="^(active|fixed|all)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Mistake, TrainerTask).outerjoin(TrainerTask, TrainerTask.id == Mistake.task_id).where(
        Mistake.user_id == user.id
    )
    if status_filter == "active":
        query = query.where(Mistake.status != "fixed")
    elif status_filter == "fixed":
        query = query.where(Mistake.status == "fixed")
    rows = (await db.execute(query.order_by(Mistake.created_at.desc()))).all()
    return [_mistake_out(m, t) for m, t in rows]


async def pick_analog_task(db: AsyncSession, user: User, task: TrainerTask) -> TrainerTask | None:
    """Задание-аналог — другое задание той же темы. Предпочтение: ни разу не
    решавшиеся → решавшиеся, но не решённые верно → любые.
    Для заданий вариантов ОГЭ аналог — задание того же номера, на каждой ступени сначала той же подтемы; у заданий 1–5
    аналога нет: без общего условия блока их не решить. Для навыков — задание той же подтемы с кратким ответом."""
    if task.source == "oge":
        if task.context_key:
            return None
        same = [TrainerTask.source == "oge", TrainerTask.oge_number == task.oge_number, TrainerTask.id != task.id]
    elif task.source == "skills":
        # Навыки: другое задание той же подтемы, и только с кратким ответом — журнал проверяет аналог сам, без модели.
        same = [TrainerTask.source == "skills", TrainerTask.subtopic_id == task.subtopic_id, TrainerTask.id != task.id,
                TrainerTask.auto_check.is_(True)]
    else:
        same = [TrainerTask.subject == task.subject, TrainerTask.topic == task.topic, TrainerTask.id != task.id,
                visible_clause()]
    candidates = (await db.scalars(select(TrainerTask).where(*same, active_task()))).all()
    if task.source == "skills":   # координатная прямая в банке навыков рисует ответ — такое задание аналогом не даём
        candidates = [c for c in candidates if not (c.visual and c.visual.get("type") == "number_line")]
    if task.source == "oge":   # в банке есть одинаковые задания под разными id: копия — это то же задание, а не похожее
        candidates = [c for c in candidates
                      if (c.question, c.options, c.visual) != (task.question, task.options, task.visual)]
    if not candidates:
        return None
    attempts = (
        await db.execute(
            select(TaskAttempt.task_id, TaskAttempt.is_correct).where(
                TaskAttempt.user_id == user.id, TaskAttempt.task_id.in_([c.id for c in candidates])
            )
        )
    ).all()
    attempted = {t for t, _ in attempts}
    solved = {t for t, ok in attempts if ok}
    for pool in ([c for c in candidates if c.id not in attempted], [c for c in candidates if c.id not in solved], candidates):
        if task.source == "oge":      # новое задание номера важнее решённого своей подтемы: повтор ошибку не закроет
            pool = [c for c in pool if c.subtopic_title == task.subtopic_title] or pool
        if pool:
            return random.choice(pool)
    return None


async def _review_card_mistake(db: AsyncSession, user: User, mistake: Mistake) -> MistakeReviewOut:
    """Разбор ошибки по карточке: правило, шаги, пример и похожая карточка. Сервис карточек не ответил — журнал
    открывается без разбора, ошибка остаётся «ждёт разбора»."""
    theory = example = repeat = None
    unavailable, explained, shown = False, False, []
    before = card_mistakes.issued(mistake)
    try:
        theory, worked = await card_mistakes.explain(mistake)
        theory, explained = practice_lesson_out(theory), True
        if worked:
            shown = [str(worked["id"])]
            example = MistakeExample(question=str(worked.get("statement") or ""), answer=str(worked.get("answer") or ""),
                                     explanation=str(worked.get("solution") or ""))
        if mistake.status != "fixed":
            repeat = await card_mistakes.pick_repeat(db, user, mistake, shown)
    except ai_client.PracticeRejected as e:         # навыка больше нет в банке: ждать и повторять бесполезно
        logger.warning("card mistake review rejected: %s", e)
    except ai_client.AIServiceError as e:
        logger.warning("card mistake review: %s", e)
        unavailable, repeat = True, before
    repeat = await card_mistakes.store_repeat(db, mistake, before, repeat, shown)
    if explained and mistake.status == "open":
        mistake.status, mistake.reviewed_at = "reviewed", datetime.now(timezone.utc)
    await db.commit()
    return MistakeReviewOut(
        mistake=_card_mistake_out(mistake), correct_answer="", explanation="", analog_task=None, theory=theory,
        example=example, analog_card=PracticeTaskOut.model_validate(repeat["card"]) if repeat else None,
        unavailable=unavailable)


@router.post("/mistakes/{mistake_id}/review", response_model=MistakeReviewOut, dependencies=[Depends(user_write_limit)])
async def review_mistake(
    mistake_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    mistake = await db.get(Mistake, mistake_id)
    if not mistake or mistake.user_id != user.id:
        # 404, а не 403: не подтверждаем существование чужой ошибки
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ошибка не найдена")
    if mistake.card is not None:
        return await _review_card_mistake(db, user, mistake)
    task = await db.get(TrainerTask, mistake.task_id)
    await oge_variant.mark_solution_seen(db, user.id, task)   # решение задания из идущего варианта: дальше без балла
    if mistake.status == "open":
        mistake.status = "reviewed"
        mistake.reviewed_at = datetime.now(timezone.utc)
    analog = await pick_analog_task(db, user, task)
    await db.commit()
    return MistakeReviewOut(
        mistake=_mistake_out(mistake, task),
        correct_answer=task.correct_answer,
        explanation=task.explanation,
        analog_task=TrainerTaskOut.model_validate(analog) if analog else None,
    )
