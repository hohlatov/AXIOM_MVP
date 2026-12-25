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
from app.api.v1.progress import AttemptProgress, record_attempt_progress, state_of, topic_stats, xp_total
from app.core import oge_variant
from app.core import progress as rules
from app.content.kb_import import visible_clause
from app.core import answer_notation as notation
from app.core.answer_check import ambiguity_for_task, task_answer_matches
from app.core.error_match import match_error
from app.core.subjects import require_enabled
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.knowledge import KnowledgeState
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.trainer import SkillMapTopic, SubmitAnswer, SubmitResult, TrainerTaskOut

router = APIRouter(prefix="/trainer", tags=["trainer"])

KNOWLEDGE_STATE_DECAY = 0.8  # EWMA, не ML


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


async def update_topic_knowledge(db: AsyncSession, user: User, subject: str, topic: str, is_correct: bool) -> None:
    """Карта навыков по теме для ответа вне нашего банка (занятие по карточкам Валентины) — та же EWMA."""
    state = await db.scalar(select(KnowledgeState).where(
        KnowledgeState.user_id == user.id, KnowledgeState.subject == subject, KnowledgeState.topic == topic))
    result = 1.0 if is_correct else 0.0
    if state is None:
        db.add(KnowledgeState(user_id=user.id, subject=subject, topic=topic, ability_score=result, attempts_count=1))
    else:
        state.ability_score = state.ability_score * KNOWLEDGE_STATE_DECAY + result * (1 - KNOWLEDGE_STATE_DECAY)
        state.attempts_count += 1


async def _pick_topic(db: AsyncSession, user: User, subject: str) -> str | None:
    all_topics = (
        await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == subject, visible_clause()).distinct())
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
    require_enabled(subject)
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
        await db.scalars(select(TrainerTask).where(TrainerTask.subject == subject, TrainerTask.topic == topic, visible_clause()))
    ).all()
    unsolved = [t for t in candidates if t.id not in solved_ids]
    task = random.choice(unsolved) if unsolved else random.choice(candidates)
    return task


async def record_answer(
    db: AsyncSession, user: User, task: TrainerTask, answer: str | None, *,
    session_id: uuid.UUID | None = None, block: str | None = None, with_progress: bool = True,
    is_correct: bool | None = None,
) -> tuple[TaskAttempt, AttemptProgress]:
    """Единая запись ответа: попытка, карта навыков и — если with_progress — XP и
    журнал ошибок. answer=None — «не знаю»: попытка неверная, но это честный
    сигнал для карты, а не ошибка для журнала.

    with_progress=False — для чека темы и входной диагностики: это разведка, за
    каждый ответ там XP не начисляется и ошибки в журнал не пишутся.

    is_correct задан — результат уже известен (развёрнутое решение ОГЭ проверил ИИ-сервис), сверять ответ не нужно."""
    now = datetime.now(timezone.utc)
    if is_correct is None:
        # Неоднозначная запись числового ответа («-6 0») не оценивается: 422 до любой записи в базу (гипотеза E1)
        notation.raise_if_ambiguous(ambiguity_for_task(answer, task.correct_answer, task.options))
        is_correct = answer is not None and task_answer_matches(answer, task.correct_answer, task.options)
    attempt = TaskAttempt(
        id=uuid.uuid4(), user_id=user.id, task_id=task.id,
        submitted_answer=answer if answer is not None else "не знаю",
        is_correct=is_correct, session_id=session_id, session_block=block,
    )
    db.add(attempt)
    ks = await _knowledge_state(db, user, task)
    error = None if is_correct else match_error(task.error_hints, answer)
    progress = (await record_attempt_progress(db, user, task, attempt, now, error_code=error.code if error else None)
                if with_progress else AttemptProgress(xp_awarded=0, mistake_id=None, mistakes_fixed=0))
    if error:
        progress.error_code, progress.error_title, progress.error_hint = error.code, error.title, error.hint
    await _update_knowledge_state(db, user, task, is_correct, ks)
    return attempt, progress


@router.post("/submit", response_model=SubmitResult, dependencies=[Depends(user_write_limit)])
async def submit_answer(
    payload: SubmitAnswer,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Свободная практика и задания-аналоги из журнала ошибок — вне занятия."""
    task = await db.get(TrainerTask, payload.task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")

    # аналог из журнала может оказаться заданием идущего варианта ОГЭ, а решение здесь приходит сразу
    await oge_variant.mark_solution_seen(db, user.id, task)
    level_before = rules.level_for_xp(await xp_total(db, user.id)).level
    attempt, progress = await record_answer(db, user, task, payload.answer)
    is_correct = attempt.is_correct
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
        error_code=progress.error_code, error_title=progress.error_title, error_hint=progress.error_hint,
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
    require_enabled(subject)
    all_topics = (
        await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == subject, visible_clause()).distinct())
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
