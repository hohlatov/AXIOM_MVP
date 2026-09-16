"""
Адаптивный тренажёр с разбором ошибок — базовая версия (п. 4.3 ТЗ).

Подбор задания ориентируется на knowledge_state (живая карта навыков, EWMA
по попыткам этого пользователя в тренажёре — см. _update_knowledge_state) —
темы, которых ученик ещё не касался, и темы с низким ability_score получают
приоритет. Диагностика (CAT/IRT) пока замокана и не участвует в выборе (см.
TODO ниже) — контракт эндпоинтов при её подключении меняться не должен.
"""
import random
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.progress import record_attempt_progress, state_of, topic_stats, xp_total
from app.api.v1.sessions import pending_block
from app.core import progress as rules
from app.core.answer_check import answers_match
from app.db.session import get_db
from app.models.knowledge import KnowledgeState
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.trainer import SkillMapTopic, SubmitAnswer, SubmitResult, TrainerTaskOut

router = APIRouter(prefix="/trainer", tags=["trainer"])

KNOWLEDGE_STATE_DECAY = 0.8  # см. docs/architecture/adaptive-learning-engine.md — EWMA, не ML


async def _knowledge_state(db: AsyncSession, user: User, task: TrainerTask) -> KnowledgeState | None:
    return await db.scalar(
        select(KnowledgeState).where(
            KnowledgeState.user_id == user.id,
            KnowledgeState.subject == task.subject,
            KnowledgeState.topic == task.topic,
        )
    )


async def _update_knowledge_state(
    db: AsyncSession, user: User, task: TrainerTask, is_correct: bool, state: KnowledgeState | None
) -> None:
    """Живая карта навыков (killer feature) — детерминированная EWMA-оценка
    владения темой, обновляемая после каждой попытки. new = old*0.8 + result*0.2;
    на первой попытке по теме — просто сам результат, без фиктивной базовой линии."""
    result = 1.0 if is_correct else 0.0
    if state is None:
        db.add(KnowledgeState(
            user_id=user.id, subject=task.subject, topic=task.topic,
            ability_score=result, attempts_count=1,
        ))
    else:
        state.ability_score = state.ability_score * KNOWLEDGE_STATE_DECAY + result * (1 - KNOWLEDGE_STATE_DECAY)
        state.attempts_count += 1


async def _pick_topic(db: AsyncSession, user: User, subject: str) -> str | None:
    all_topics = (
        await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == subject).distinct())
    ).all()
    if not all_topics:
        return None

    # Карта навыков этого пользователя — тот же ability_score, что видит
    # ученик на дашборде (GET /trainer/skill-map), а не отдельно посчитанная
    # accuracy: один источник правды для «насколько ученик владеет темой».
    states = (
        await db.scalars(
            select(KnowledgeState).where(KnowledgeState.user_id == user.id, KnowledgeState.subject == subject)
        )
    ).all()
    ability_by_topic = {s.topic: s.ability_score for s in states}

    # TODO: когда появится настоящая (не mock) диагностика — темы, помеченные
    # там как "weak", должны получать приоритет независимо от knowledge_state.

    unattempted = [t for t in all_topics if t not in ability_by_topic]
    if unattempted:
        return random.choice(unattempted)

    # тема с наименьшим уровнем владения — приоритет
    return min(all_topics, key=lambda topic: ability_by_topic[topic])


@router.get("/next-task", response_model=TrainerTaskOut)
async def next_task(
    subject: str = Query(pattern="^(math|russian)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    topic = await _pick_topic(db, user, subject)
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Для этого предмета пока нет заданий")

    # среди задач темы предпочитаем те, что пользователь ещё не решил верно
    solved_ids = (
        await db.scalars(
            select(TaskAttempt.task_id).where(TaskAttempt.user_id == user.id, TaskAttempt.is_correct.is_(True))
        )
    ).all()

    candidates = (
        await db.scalars(select(TrainerTask).where(TrainerTask.subject == subject, TrainerTask.topic == topic))
    ).all()
    unsolved = [t for t in candidates if t.id not in solved_ids]
    task = random.choice(unsolved) if unsolved else random.choice(candidates)
    return task


@router.post("/submit", response_model=SubmitResult)
async def submit_answer(
    payload: SubmitAnswer,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(TrainerTask, payload.task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")

    session = None
    if payload.session_id:
        session = await db.get(LearningSession, payload.session_id)
        if not session or session.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
        if session.status != "active":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Сессия уже завершена")
        if session.subject != task.subject:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Задание другого предмета")

    is_correct = answers_match(payload.answer, task.correct_answer)
    now = datetime.now(timezone.utc)
    level_before = rules.level_for_xp(await xp_total(db, user.id)).level

    attempt = TaskAttempt(
        id=uuid.uuid4(),
        user_id=user.id,
        task_id=task.id,
        submitted_answer=payload.answer,
        is_correct=is_correct,
        session_id=session.id if session else None,
        session_block=pending_block(session, task.id) if session else None,
    )
    db.add(attempt)
    if session and attempt.session_block:
        # Выданное задание отвечено: повторная попытка («Ещё раз») остаётся в сессии
        # (активное время), но не засчитывается в блок второй раз.
        session.plan = {**session.plan, "pending": None}
    ks = await _knowledge_state(db, user, task)
    ks_before = KnowledgeState(ability_score=ks.ability_score, attempts_count=ks.attempts_count) if ks else None
    progress = await record_attempt_progress(db, user, task, attempt, ks_before, now)
    await _update_knowledge_state(db, user, task, is_correct, ks)
    await db.commit()

    level_after = rules.level_for_xp(await xp_total(db, user.id))
    return SubmitResult(
        is_correct=is_correct,
        correct_answer=task.correct_answer,
        explanation=task.explanation,
        xp_awarded=progress.xp_awarded,
        xp_total=level_after.xp_total,
        level=level_after.level,
        level_up=level_after.level > level_before,
        mistake_id=progress.mistake_id,
        mistakes_fixed=progress.mistakes_fixed,
    )


@router.get("/skill-map", response_model=list[SkillMapTopic])
async def skill_map(
    subject: str = Query(pattern="^(math|russian)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Живая карта навыков ученика — по каждой теме предмета: уровень владения
    (EWMA по попыткам в тренажёре) и число попыток. Темы, которых ученик ещё
    не касался, тоже возвращаются (ability_score=null, attempts_count=0), чтобы
    UI мог честно показать «не начато», а не молчать о существовании темы."""
    all_topics = (
        await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == subject).distinct())
    ).all()

    states = (
        await db.scalars(
            select(KnowledgeState).where(KnowledgeState.user_id == user.id, KnowledgeState.subject == subject)
        )
    ).all()
    by_topic = {s.topic: s for s in states}
    stats = await topic_stats(db, user.id, subject)
    now = datetime.now(timezone.utc)

    result = []
    for topic in sorted(all_topics):
        ks = by_topic.get(topic)
        state = state_of(ks, stats.get(topic))
        result.append(SkillMapTopic(
            topic=topic,
            ability_score=ks.ability_score if ks else None,
            attempts_count=ks.attempts_count if ks else 0,
            state=state,
            review_due=rules.review_due(state, ks.updated_at if ks else None, now),
        ))
    return result
