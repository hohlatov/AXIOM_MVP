"""
Учебная сессия «План AXIOM» (M03) и её итог (M21) — сценарий S03,
docs/product/user-scenarios/02-scenarios-core.md.

Сессия ведётся сервером: он собирает план (темы разминки, тема фокуса и ещё
2 варианта на замену), выдаёт задания по блокам (разминка → фокус → работа над
ошибками), считает
активное время по меткам попыток и решает, засчитывается ли сессия в ритм.
Клиент только показывает задания и отправляет ответы.

Выданное задание запоминается в plan["pending"] — так POST /trainer/submit
знает, к какому блоку относится ответ, не пересчитывая выбор задания заново.

Если сессию бросили, она закрывается «лениво» через 24 часа без активности —
при следующем старте сессии или запросе ритма (без фоновых задач: для ~100
учеников отдельный воркер — лишняя инфраструктура).
"""
import random
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.progress import state_of, topic_stats, xp_total
from app.api.v1.rhythm import compute_rhythm, local_now
from app.core import progress as progress_rules
from app.core import rhythm as rhythm_rules
from app.db.session import get_db
from app.models.knowledge import KnowledgeState
from app.models.progress import Mistake, XpEvent
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.session import (
    BlockProgress, FocusIn, FocusOption, NextTaskOut, RhythmOut, SessionOut, SessionProgress,
    SessionStartIn, SessionSummaryOut, TopicChange,
)
from app.schemas.trainer import TrainerTaskOut

router = APIRouter(tags=["sessions"])

WARMUP_MAX = 3
FOCUS_TARGET = 10
FIX_MAX = 3
STALE_AFTER = timedelta(hours=24)
MISTAKE_READY_FOR_WARMUP = timedelta(days=1)

_STATE_ORDER = {
    progress_rules.INTRO: 0, progress_rules.PRACTICE: 0, progress_rules.NOT_STARTED: 1,
    progress_rules.CONFIDENT: 2, progress_rules.MASTERED: 3,
}


# --- Снимок карты навыков ------------------------------------------------------


async def _skills_snapshot(db: AsyncSession, user: User, subject: str) -> dict[str, dict]:
    topics = (await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == subject).distinct())).all()
    states = {s.topic: s for s in (await db.scalars(
        select(KnowledgeState).where(KnowledgeState.user_id == user.id, KnowledgeState.subject == subject)
    )).all()}
    stats = await topic_stats(db, user.id, subject)
    now = datetime.now(timezone.utc)
    snapshot = {}
    for topic in topics:
        ks = states.get(topic)
        state = state_of(ks, stats.get(topic))
        snapshot[topic] = {
            "ability": ks.ability_score if ks else None,
            "attempts": ks.attempts_count if ks else 0,
            "state": state,
            "review_due": progress_rules.review_due(state, ks.updated_at if ks else None, now),
            "updated_at": ks.updated_at.isoformat() if ks and ks.updated_at else None,
        }
    return snapshot


def _focus_options(snapshot: dict[str, dict]) -> list[dict]:
    def reason(info: dict) -> str:
        if info["state"] == progress_rules.NOT_STARTED:
            return "Ещё не начинал — новая тема"
        if info["state"] in (progress_rules.INTRO, progress_rules.PRACTICE):
            return f"Владение {round((info['ability'] or 0) * 100)}% — здесь быстрее всего растёт"
        if info["state"] == progress_rules.CONFIDENT:
            return "Уже уверенно — закрепи до «Освоено»"
        return "Освоено — поддержать форму"

    ranked = sorted(
        snapshot.items(),
        key=lambda kv: (_STATE_ORDER[kv[1]["state"]], kv[1]["ability"] if kv[1]["ability"] is not None else 0, kv[0]),
    )
    return [
        {"topic": topic, "state": info["state"], "ability_score": info["ability"], "reason": reason(info)}
        for topic, info in ranked[:3]
    ]


async def _warmup_topics(db: AsyncSession, user: User, subject: str, snapshot: dict[str, dict], now: datetime) -> list[str]:
    """Разминка — интервальное повторение: темы старых ошибок (есть шанс их
    исправить), темы «требует повторения», потом давно не тренированные уверенные."""
    topics: list[str] = []
    mistake_topics = (await db.scalars(
        select(Mistake.topic).where(
            Mistake.user_id == user.id, Mistake.subject == subject, Mistake.status != "fixed",
            Mistake.created_at <= now - MISTAKE_READY_FOR_WARMUP,
        ).order_by(Mistake.created_at)
    )).all()
    review = [t for t, i in snapshot.items() if i["review_due"]]
    confident = sorted(
        (t for t, i in snapshot.items() if i["state"] in (progress_rules.CONFIDENT, progress_rules.MASTERED)),
        key=lambda t: snapshot[t]["updated_at"] or "",
    )
    for topic in [*mistake_topics, *review, *confident]:
        if topic not in topics:
            topics.append(topic)
        if len(topics) == WARMUP_MAX:
            break
    return topics


# --- Прогресс по блокам ------------------------------------------------------------


async def _session_attempts(db: AsyncSession, session: LearningSession) -> list[TaskAttempt]:
    return list((await db.scalars(
        select(TaskAttempt).where(TaskAttempt.session_id == session.id).order_by(TaskAttempt.created_at)
    )).all())


async def _session_mistakes(db: AsyncSession, attempts: list[TaskAttempt]) -> list[Mistake]:
    if not attempts:
        return []
    return list((await db.scalars(
        select(Mistake).where(Mistake.attempt_id.in_([a.id for a in attempts])).order_by(Mistake.created_at)
    )).all())


async def _progress(db: AsyncSession, session: LearningSession, attempts: list[TaskAttempt] | None = None) -> SessionProgress:
    attempts = attempts if attempts is not None else await _session_attempts(db, session)
    plan = session.plan
    done = {block: sum(1 for a in attempts if a.session_block == block) for block in ("warmup", "focus", "fix")}
    opened = len(await _session_mistakes(db, attempts))
    fix_target = done["fix"] if plan.get("fix_exhausted") else min(FIX_MAX, opened)
    return SessionProgress(
        warmup=BlockProgress(done=done["warmup"], target=plan["warmup_target"]),
        focus=BlockProgress(done=done["focus"], target=plan["focus_target"]),
        fix=BlockProgress(done=done["fix"], target=max(fix_target, done["fix"])),
        active_seconds=progress_rules.active_seconds([a.created_at for a in attempts]),
    )


def _blocks_completed(p: SessionProgress) -> bool:
    return p.warmup.done >= p.warmup.target and p.focus.done >= p.focus.target and p.fix.done >= p.fix.target


# --- Подбор заданий ------------------------------------------------------------------


async def _pick_task(db: AsyncSession, user: User, subject: str, topic: str, exclude: set[uuid.UUID]) -> TrainerTask | None:
    """Задание темы, которого ещё не было в этой сессии и по которому у ученика нет
    незакрытой ошибки (исправить ошибку можно только другим заданием). Сначала —
    ещё не решённые верно."""
    unfixed = set((await db.scalars(
        select(Mistake.task_id).where(Mistake.user_id == user.id, Mistake.status != "fixed")
    )).all())
    candidates = [
        t for t in (await db.scalars(
            select(TrainerTask).where(TrainerTask.subject == subject, TrainerTask.topic == topic)
        )).all()
        if t.id not in exclude and t.id not in unfixed
    ]
    if not candidates:
        return None
    solved = set((await db.scalars(
        select(TaskAttempt.task_id).where(TaskAttempt.user_id == user.id, TaskAttempt.is_correct.is_(True))
    )).all())
    fresh = [t for t in candidates if t.id not in solved]
    return random.choice(fresh or candidates)


def _next_focus_topic(skills_before: dict[str, dict], used: list[str]) -> str | None:
    """Соседняя тема, когда задания фокуса закончились: следующая по тому же
    приоритету, что и варианты фокуса, среди ещё не использованных в сессии."""
    ranked = sorted(
        (t for t in skills_before if t not in used),
        key=lambda t: (_STATE_ORDER[skills_before[t]["state"]], skills_before[t]["ability"] or 0, t),
    )
    return ranked[0] if ranked else None


async def _serve_next(db: AsyncSession, user: User, session: LearningSession) -> NextTaskOut:
    attempts = await _session_attempts(db, session)
    exclude = {a.task_id for a in attempts}
    plan = dict(session.plan)
    switched_from = None

    pending = plan.get("pending")
    if pending and uuid.UUID(pending["task_id"]) not in exclude:
        # задание уже выдано и ещё не отвечено (например, перезагрузили страницу) — отдаём его же
        task = await db.get(TrainerTask, uuid.UUID(pending["task_id"]))
        return NextTaskOut(block=pending["block"], task=TrainerTaskOut.model_validate(task),
                           progress=await _progress(db, session, attempts))

    progress = await _progress(db, session, attempts)
    block, task = "done", None

    if progress.warmup.done < progress.warmup.target:
        topics = plan["warmup_topics"]
        topic = topics[progress.warmup.done % len(topics)]
        task = await _pick_task(db, user, session.subject, topic, exclude)
        if task:
            block = "warmup"
        else:
            plan["warmup_target"] = progress.warmup.done

    if task is None and progress.focus.done < plan["focus_target"]:
        topic = plan["focus_topic"]
        while topic is not None:
            task = await _pick_task(db, user, session.subject, topic, exclude)
            if task:
                block = "focus"
                break
            # задания темы в банке закончились — переходим на соседнюю (сигнал контент-команде)
            switched_from = switched_from or topic
            topic = _next_focus_topic(session.skills_before, plan["focus_topics_used"])
            if topic:
                plan["focus_topic"] = topic
                plan["focus_topics_used"] = [*plan["focus_topics_used"], topic]
        if task is None:
            plan["focus_target"] = progress.focus.done  # предмет исчерпан — блок фокуса завершён

    if task is None:
        opened = await _session_mistakes(db, attempts)
        fix_target = min(FIX_MAX, len(opened))
        if not plan.get("fix_exhausted") and progress.fix.done < fix_target:
            topic = opened[progress.fix.done].topic
            task = await _pick_task(db, user, session.subject, topic, exclude)
            if task:
                block = "fix"
            else:
                plan["fix_exhausted"] = True

    plan["pending"] = {"task_id": str(task.id), "block": block} if task else None
    session.plan = plan
    await db.commit()
    return NextTaskOut(
        block=block,
        task=TrainerTaskOut.model_validate(task) if task else None,
        switched_focus_from=switched_from,
        progress=await _progress(db, session),
    )


def pending_block(session: LearningSession, task_id: uuid.UUID) -> str | None:
    pending = session.plan.get("pending")
    if pending and pending["task_id"] == str(task_id):
        return pending["block"]
    return None


# --- Завершение и итог ---------------------------------------------------------------


async def _finalize(db: AsyncSession, user: User, session: LearningSession, now: datetime) -> None:
    attempts = await _session_attempts(db, session)
    progress = await _progress(db, session, attempts)
    session.active_seconds = progress.active_seconds
    session.finished_at = now
    plan = dict(session.plan)
    plan["pending"] = None

    if not attempts:
        session.status = "abandoned"
        plan["not_counted_reason"] = "empty"
    else:
        session.status = "completed"
        local_day = local_now(user, attempts[-1].created_at).date()
        if not rhythm_rules.is_counted(progress.active_seconds, _blocks_completed(progress)):
            plan["not_counted_reason"] = "too_short"
        elif await db.scalar(select(LearningSession.id).where(
            LearningSession.user_id == user.id, LearningSession.counted.is_(True),
            LearningSession.counted_local_date == local_day,
        )):
            plan["not_counted_reason"] = "already_counted_today"
        else:
            session.counted = True
            session.counted_local_date = local_day
            plan["not_counted_reason"] = None
            db.add(XpEvent(user_id=user.id, amount=progress_rules.XP_SESSION_COUNTED,
                           reason="session_counted", session_id=session.id))
    session.plan = plan
    await db.commit()


async def finalize_stale_sessions(db: AsyncSession, user: User, now: datetime) -> None:
    active = (await db.scalars(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.status == "active")
    )).all()
    for session in active:
        last = await db.scalar(select(func.max(TaskAttempt.created_at)).where(TaskAttempt.session_id == session.id))
        if now - (last or session.started_at) > STALE_AFTER:
            await _finalize(db, user, session, now)


async def _summary(db: AsyncSession, user: User, session: LearningSession, now: datetime) -> SessionSummaryOut:
    attempts = await _session_attempts(db, session)
    attempt_ids = [a.id for a in attempts]
    xp_filter = XpEvent.session_id == session.id
    if attempt_ids:
        xp_filter = or_(xp_filter, XpEvent.attempt_id.in_(attempt_ids))
    xp_earned = int(await db.scalar(select(func.coalesce(func.sum(XpEvent.amount), 0)).where(xp_filter)))
    total = await xp_total(db, user.id)
    level_now = progress_rules.level_for_xp(total).level

    after = await _skills_snapshot(db, user, session.subject)
    touched = sorted(set((await db.scalars(
        select(TrainerTask.topic).where(TrainerTask.id.in_([a.task_id for a in attempts]))
    )).all())) if attempts else []
    topics = [
        TopicChange(
            topic=t,
            state_before=session.skills_before.get(t, {}).get("state", progress_rules.NOT_STARTED),
            state_after=after[t]["state"],
            ability_before=session.skills_before.get(t, {}).get("ability"),
            ability_after=after[t]["ability"],
        )
        for t in touched if t in after
    ]
    mistakes_fixed = await db.scalar(
        select(func.count()).select_from(Mistake).where(Mistake.fixed_by_attempt_id.in_(attempt_ids))
    ) if attempt_ids else 0

    return SessionSummaryOut(
        session_id=session.id,
        active_minutes=round(session.active_seconds / 60),
        tasks_answered=len(attempts),
        correct_answers=sum(1 for a in attempts if a.is_correct),
        xp_earned=xp_earned,
        counted=session.counted,
        not_counted_reason=session.plan.get("not_counted_reason"),
        topics=topics,
        mistakes_opened=len(await _session_mistakes(db, attempts)),
        mistakes_fixed=mistakes_fixed or 0,
        level=level_now,
        level_up=progress_rules.level_for_xp(total - xp_earned).level < level_now,
        rhythm=await compute_rhythm(db, user, now),
    )


# --- API ---------------------------------------------------------------------------------


async def _own_session(db: AsyncSession, user: User, session_id: uuid.UUID) -> LearningSession:
    session = await db.get(LearningSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
    return session


async def _session_out(db: AsyncSession, session: LearningSession, resumed: bool = False) -> SessionOut:
    plan = session.plan
    return SessionOut(
        id=session.id, subject=session.subject, status=session.status, resumed=resumed,
        focus_topic=plan.get("focus_topic"),
        focus_options=[FocusOption(**o) for o in plan["focus_options"]],
        warmup_topics=plan["warmup_topics"],
        progress=await _progress(db, session),
    )


@router.post("/sessions", response_model=SessionOut)
async def start_session(
    payload: SessionStartIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    now = datetime.now(timezone.utc)
    await finalize_stale_sessions(db, user, now)

    active = await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.status == "active"
    ))
    if active:
        return await _session_out(db, active, resumed=True)

    snapshot = await _skills_snapshot(db, user, payload.subject)
    if not snapshot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Для этого предмета пока нет заданий")
    warmup = await _warmup_topics(db, user, payload.subject, snapshot, now)
    options = _focus_options(snapshot)
    session = LearningSession(
        id=uuid.uuid4(), user_id=user.id, subject=payload.subject, mode="plan", status="active",
        skills_before=snapshot,
        plan={
            "warmup_topics": warmup, "warmup_target": len(warmup),
            # Тема фокуса выбирается сразу — лучшая по тому же приоритету, что и варианты.
            # Отдельного экрана «на чём сфокусируемся» нет (упрощение 19.09.2026): это
            # лишний шаг до первого задания, сменить тему можно в любой момент.
            "focus_options": options, "focus_topic": options[0]["topic"], "focus_topics_used": [options[0]["topic"]],
            "focus_target": FOCUS_TARGET, "fix_exhausted": False, "pending": None,
        },
    )
    db.add(session)
    await db.commit()
    return await _session_out(db, session)


@router.get("/sessions/current", response_model=SessionOut | None)
async def current_session(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await finalize_stale_sessions(db, user, datetime.now(timezone.utc))
    active = await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.status == "active"
    ))
    return await _session_out(db, active, resumed=True) if active else None


@router.post("/sessions/{session_id}/focus", response_model=SessionOut)
async def choose_focus(
    session_id: uuid.UUID, payload: FocusIn,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
):
    session = await _own_session(db, user, session_id)
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Сессия уже завершена")
    # Выбор не ограничен тремя вариантами — автономия ученика; но тема должна существовать
    if payload.topic not in session.skills_before:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Такой темы нет в этом предмете")
    plan = dict(session.plan)
    plan["focus_topic"] = payload.topic
    plan["focus_topics_used"] = [*plan.get("focus_topics_used", []), payload.topic]
    if plan.get("pending") and plan["pending"]["block"] == "focus":
        plan["pending"] = None  # смена фокуса — ранее выданное задание фокуса больше не актуально
    session.plan = plan
    await db.commit()
    return await _session_out(db, session)


@router.get("/sessions/{session_id}/next-task", response_model=NextTaskOut)
async def next_session_task(
    session_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    session = await _own_session(db, user, session_id)
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Сессия уже завершена")
    return await _serve_next(db, user, session)


@router.post("/sessions/{session_id}/finish", response_model=SessionSummaryOut)
async def finish_session(
    session_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Идемпотентно: повторный вызов для завершённой сессии возвращает тот же итог
    и не начисляет XP повторно."""
    now = datetime.now(timezone.utc)
    session = await _own_session(db, user, session_id)
    if session.status == "active":
        await _finalize(db, user, session, now)
    return await _summary(db, user, session, now)


@router.get("/progress/rhythm", response_model=RhythmOut)
async def read_rhythm(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    await finalize_stale_sessions(db, user, now)
    return await compute_rhythm(db, user, now)
