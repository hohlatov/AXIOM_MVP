"""
Ритм недели — чтение истории из БД и паузы.

Правила — `app/core/rhythm.py`. GET /progress/rhythm живёт в sessions.py: перед
расчётом нужно закрыть «зависшие» сессии, а их жизненный цикл описан там.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core import progress as progress_rules
from app.core import rhythm as rules
from app.db.session import get_db
from app.models.session import LearningSession, RhythmPause
from app.models.user import User
from app.schemas.session import DayOut, PauseIn, PauseOut, RhythmOut

router = APIRouter(prefix="/progress/rhythm", tags=["rhythm"])


def local_now(user: User, now: datetime) -> datetime:
    return now.astimezone(progress_rules.resolve_timezone(user.timezone))


async def _pauses(db: AsyncSession, user_id: uuid.UUID) -> list[RhythmPause]:
    return list((await db.scalars(
        select(RhythmPause).where(RhythmPause.user_id == user_id).order_by(RhythmPause.start_date)
    )).all())


async def compute_rhythm(db: AsyncSession, user: User, now: datetime) -> RhythmOut:
    today = local_now(user, now).date()
    monday = rules.week_start(today)
    goal = user.rhythm_goal or rules.DEFAULT_GOAL

    counted_days = set((await db.scalars(
        select(LearningSession.counted_local_date).where(
            LearningSession.user_id == user.id, LearningSession.counted.is_(True)
        )
    )).all())
    pause_rows = await _pauses(db, user.id)
    pauses = [(p.start_date, p.end_date) for p in pause_rows]

    def week(m: date) -> rules.WeekInput:
        done = sum(1 for d in counted_days if m <= d <= m + timedelta(days=6))
        return rules.WeekInput(monday=m, done=done, goal=goal, paused=rules.week_paused(pauses, m))

    closed: list[rules.WeekInput] = []
    if counted_days:
        m = rules.week_start(min(counted_days))
        while m < monday:
            closed.append(week(m))
            m += timedelta(days=7)
    current = week(monday)
    streak = rules.replay_streak(closed, current)

    return RhythmOut(
        goal=goal,
        week_start=monday,
        done_this_week=current.done,
        days=[
            DayOut(date=d, counted=d in counted_days, is_today=d == today,
                   paused=any(s <= d <= e for s, e in pauses))
            for d in (monday + timedelta(days=i) for i in range(7))
        ],
        current_streak=streak.current_streak,
        best_streak=streak.best_streak,
        last_week_met=streak.last_week_met,
        streak_ended_last_week=streak.streak_ended_last_week,
        paused_now=any(s <= today <= e for s, e in pauses),
        pauses=[PauseOut(id=p.id, start_date=p.start_date, end_date=p.end_date) for p in pause_rows if p.end_date >= today],
        earliest_pause_start=rules.earliest_pause_start(today),
    )


def set_rhythm_goal(user: User, goal: int) -> None:
    """Цель действует сразу. Истории изменений нет: правило должно объясняться
    одной фразой, а «цель со следующего понедельника» ею не объясняется."""
    if goal not in rules.ALLOWED_GOALS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Цель ритма — 2, 3 или 4 сессии в неделю")
    user.rhythm_goal = goal


@router.post("/pauses", response_model=PauseOut, status_code=status.HTTP_201_CREATED)
async def create_pause(payload: PauseIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    today = local_now(user, datetime.now(timezone.utc)).date()

    error = rules.pause_is_valid(payload.start_date, payload.end_date, today)
    if error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=error)
    if any(p.start_date <= payload.end_date and p.end_date >= payload.start_date for p in await _pauses(db, user.id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="На эти дни уже есть пауза")

    pause = RhythmPause(user_id=user.id, start_date=payload.start_date, end_date=payload.end_date)
    db.add(pause)
    await db.commit()
    return PauseOut(id=pause.id, start_date=pause.start_date, end_date=pause.end_date)


@router.delete("/pauses/{pause_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pause(pause_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    pause = await db.get(RhythmPause, pause_id)
    if not pause or pause.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пауза не найдена")
    if pause.start_date <= local_now(user, datetime.now(timezone.utc)).date():
        # начавшаяся пауза уже могла защитить неделю — отмена задним числом ломала бы историю
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Начавшуюся паузу отменить нельзя")
    await db.delete(pause)
    await db.commit()
