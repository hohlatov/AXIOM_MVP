"""
«Путь» — главный экран ученика (шаг 03), цель (шаг 02) и входная диагностика
(шаги 04–05).

Диагностика честная и без ИИ (решение 22.09.2026): по два задания на каждую
ступень пути — базовое и посложнее — из банка и генераторов. Верность ответов
по ходу не показываем, «не знаю» — нормальный ответ. Реплики — шаблоны по
результату; когда появится ИИ-сервис, их можно заменить, не меняя контракт.
Старый /diagnostics (заглушка ИИ-сервиса) интерфейсом больше не используется.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.lessons import finalize, finalize_stale, path_states, pick_task
from app.api.v1.trainer import record_answer
from app.core import path as P
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.progress import XpEvent
from app.models.session import LearningSession
from app.models.trainer import TrainerTask
from app.models.user import User
from app.schemas.learning import (
    AnswerIn, GoalIn, GoalOut, PathOut, PathStepOut, PlacementBrief, PlacementResultOut, PlacementStepOut,
)
from app.schemas.trainer import TrainerTaskOut

router = APIRouter(tags=["path"])

SUBJECT = "math"  # путь пока только по математике (решение 16.09.2026)
XP_PLACEMENT = 50
COMMENT_EVERY = 5


# --- Цель -------------------------------------------------------------------------


def _goal_out(user: User) -> GoalOut:
    days = [int(d) for d in user.study_days.split(",")] if user.study_days else []
    return GoalOut(goal_set=user.goal_set_at is not None, target_grade=user.target_grade,
                   rhythm_goal=user.rhythm_goal, study_days=days, exam_hint=P.EXAM_HINT)


@router.get("/progress/goal", response_model=GoalOut)
async def read_goal(user: User = Depends(get_current_user)):
    return _goal_out(user)


@router.put("/progress/goal", response_model=GoalOut)
async def set_goal(payload: GoalIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Три вопроса после регистрации. «Пропустить» тоже отмечает цель как
    заданную — со значениями по умолчанию, чтобы экран не появлялся снова."""
    if any(d not in range(7) for d in payload.study_days):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Дни недели задаются числами от 0 до 6")
    if not payload.skipped:
        user.target_grade = payload.target_grade
        if payload.rhythm_goal is not None:
            user.rhythm_goal = payload.rhythm_goal
        user.study_days = ",".join(str(d) for d in sorted(set(payload.study_days))) or None
    user.goal_set_at = datetime.now(timezone.utc)
    await db.commit()
    return _goal_out(user)


# --- Путь ------------------------------------------------------------------------


async def _active_placement(db: AsyncSession, user: User) -> LearningSession | None:
    return await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == "placement", LearningSession.status == "active"))


@router.get("/path", response_model=PathOut)
async def read_path(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    await finalize_stale(db, user, now)
    states = await path_states(db, user, SUBJECT, now)
    active = {s.plan.get("topic"): s.id for s in (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.status == "active",
        LearningSession.mode.in_(("lesson", "review"))))).all()}

    placement = await _active_placement(db, user)
    if placement:
        brief = PlacementBrief(state="in_progress", answered=len(placement.plan["results"]),
                               total=len(placement.plan["items"]))
    else:
        # «пройдена» — только если есть итог: зависшая и закрытая сама диагностика не считается
        finished = (await db.scalars(select(LearningSession).where(
            LearningSession.user_id == user.id, LearningSession.mode == "placement",
            LearningSession.status == "completed"))).all()
        done = any((f.plan or {}).get("scores") for f in finished)
        brief = PlacementBrief(state="done" if done else "none", answered=0, total=0)

    steps = []
    for order, (step, state) in enumerate(zip(P.PATHS[SUBJECT], states), start=1):
        steps.append(PathStepOut(
            topic=step.topic, order=order, minutes=step.minutes, blurb=step.blurb, status=state.status,
            reason=state.reason, missing_prereqs=list(state.missing_prereqs), placement=state.placement,
            active_lesson_id=active.get(step.topic),
        ))
    return PathOut(subject=SUBJECT, steps=steps, recommended_topic=P.recommended_topic(states),
                   placement=brief, exam_hint=P.EXAM_HINT)


# --- Входная диагностика ------------------------------------------------------------


def _remaining_minutes(plan: dict) -> int:
    left = len(plan["items"]) - len(plan["results"])
    return max(1, round(left * P.SECONDS_PER_TASK / 60)) if left else 0


async def _own_placement(db: AsyncSession, user: User, placement_id: uuid.UUID) -> LearningSession:
    s = await db.get(LearningSession, placement_id)
    if not s or s.user_id != user.id or s.mode != "placement":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Диагностика не найдена")
    return s


def _step_out(s: LearningSession, task: TrainerTask | None, comment: str | None) -> PlacementStepOut:
    plan = s.plan
    return PlacementStepOut(
        id=s.id, task=TrainerTaskOut.model_validate(task) if task else None,
        answered=len(plan["results"]), total=len(plan["items"]),
        remaining_minutes=_remaining_minutes(plan), comment=comment,
        done=len(plan["results"]) >= len(plan["items"]),
    )


@router.post("/placement", response_model=PlacementStepOut, dependencies=[Depends(user_write_limit)])
async def start_placement(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Начать входную диагностику или продолжить прерванную."""
    await finalize_stale(db, user, datetime.now(timezone.utc))
    existing = await _active_placement(db, user)
    if existing:
        return await next_placement(existing.id, user, db)

    items: list[str] = []
    for step in P.PATHS[SUBJECT]:
        for difficulty in P.PLACEMENT_DIFFICULTIES:
            task = await pick_task(db, user, SUBJECT, step.topic, difficulty, set(items))
            if task:
                items.append(str(task.id))
    if not items:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Для диагностики пока нет заданий")
    s = LearningSession(id=uuid.uuid4(), user_id=user.id, subject=SUBJECT, mode="placement", status="active",
                        plan={"items": items, "results": []}, skills_before={})
    db.add(s)
    await db.commit()
    return await next_placement(s.id, user, db)


@router.get("/placement/{placement_id}/next", response_model=PlacementStepOut)
async def next_placement(placement_id: uuid.UUID, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    s = await _own_placement(db, user, placement_id)
    plan = s.plan
    n = len(plan["results"])
    task = await db.get(TrainerTask, uuid.UUID(plan["items"][n])) if n < len(plan["items"]) else None
    comment = None
    if n and n % COMMENT_EVERY == 0 and task is not None:
        comment = P.placement_running_comment(sum(1 for r in plan["results"] if r), n)
    return _step_out(s, task, comment)


@router.post("/placement/{placement_id}/answer", response_model=PlacementStepOut, dependencies=[Depends(user_write_limit)])
async def answer_placement(placement_id: uuid.UUID, payload: AnswerIn,
                           user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _own_placement(db, user, placement_id)
    if s.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Диагностика уже завершена")
    plan = dict(s.plan)
    n = len(plan["results"])
    if n >= len(plan["items"]) or plan["items"][n] != str(payload.task_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
    task = await db.get(TrainerTask, payload.task_id)
    # Разведка: ни XP за ответ, ни ошибок в журнал; карта навыков получает честный сигнал
    attempt, _ = await record_answer(db, user, task, payload.answer, session_id=s.id, block="placement",
                                     with_progress=False)
    plan["results"] = [*plan["results"], None if payload.answer is None else attempt.is_correct]
    s.plan = plan
    await db.commit()
    return await next_placement(s.id, user, db)


@router.post("/placement/{placement_id}/finish", response_model=PlacementResultOut, dependencies=[Depends(user_write_limit)])
async def finish_placement(placement_id: uuid.UUID, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    """Итог диагностики: по каждой ступени 0–2 верных, сильные стороны, точки роста.
    Прерванная на середине диагностика тоже даёт результат — по отвеченным ступеням.
    Идемпотентно: 50 XP начисляются один раз за всю историю ученика."""
    s = await _own_placement(db, user, placement_id)
    plan = dict(s.plan)
    xp_awarded = 0
    if s.status == "active":
        tasks = {str(t.id): t for t in (await db.scalars(
            select(TrainerTask).where(TrainerTask.id.in_([uuid.UUID(i) for i in plan["items"]]))
        )).all()}
        scores: dict[str, int] = {}
        for task_id, result in zip(plan["items"], plan["results"]):
            topic = tasks[task_id].topic
            scores[topic] = scores.get(topic, 0) + (1 if result else 0)
        plan["scores"] = scores
        complete = len(plan["results"]) >= len(plan["items"])
        if complete and not await db.scalar(select(XpEvent.id).where(
                XpEvent.user_id == user.id, XpEvent.reason == "placement_done").limit(1)):
            db.add(XpEvent(user_id=user.id, amount=XP_PLACEMENT, reason="placement_done", session_id=s.id))
            xp_awarded = XP_PLACEMENT
        s.plan = plan
        await finalize(db, user, s, datetime.now(timezone.utc))
    strong, growth, comment = P.placement_summary(plan.get("scores", {}), P.PATHS[SUBJECT])
    return PlacementResultOut(id=s.id, scores=plan.get("scores", {}), strong=strong, growth=growth,
                              comment=comment, xp_awarded=xp_awarded)

