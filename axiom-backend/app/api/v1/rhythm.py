"""
Ритм недели (M06) — чтение истории из БД и эндпоинты пауз.

Правила — app/core/rhythm.py. GET /progress/rhythm живёт в sessions.py: перед
расчётом нужно закрыть «зависшие» сессии, а их жизненный цикл описан там.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core import progress as progress_rules
from app.core import rhythm as rules
from app.db.session import get_db
from app.models.session import LearningSession, RhythmGoalChange, RhythmPause
from app.models.user import User
from app.schemas.session import DayOut, PauseIn, PauseOut, RhythmOut

router = APIRouter(prefix="/progress/rhythm", tags=["rhythm"])

MAX_PAUSE_LENGTH_DAYS = 14
MAX_PAUSE_LEAD_DAYS = 60


def local_now(user: User, now: datetime) -> datetime:
    return now.astimezone(progress_rules.resolve_timezone(user.timezone))


async def _goal_changes(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[date, int]]:
    rows = (await db.execute(
        select(RhythmGoalChange.effective_from, RhythmGoalChange.goal).where(RhythmGoalChange.user_id == user_id)
    )).all()
    return [(r[0], r[1]) for r in rows]


async def _pauses(db: AsyncSession, user_id: uuid.UUID) -> list[RhythmPause]:
    return list((await db.scalars(
        select(RhythmPause).where(RhythmPause.user_id == user_id).order_by(RhythmPause.start_date)
    )).all())


async def compute_rhythm(db: AsyncSession, user: User, now: datetime) -> RhythmOut:
    today = local_now(user, now).date()
    monday = rules.week_start(today)

    counted_days = set((await db.scalars(
        select(LearningSession.counted_local_date).where(
            LearningSession.user_id == user.id, LearningSession.counted.is_(True)
        )
    )).all())
    changes = await _goal_changes(db, user.id)
    pause_rows = await _pauses(db, user.id)
    pauses = [(p.start_date, p.end_date) for p in pause_rows]

    def week(m: date) -> rules.WeekInput:
        done = sum(1 for d in counted_days if m <= d <= m + timedelta(days=6))
        return rules.WeekInput(monday=m, done=done, goal=rules.goal_for_week(changes, m),
                               paused=rules.week_paused(pauses, m))

    closed: list[rules.WeekInput] = []
    if counted_days:
        m = rules.week_start(min(counted_days))
        while m < monday:
            closed.append(week(m))
            m += timedelta(days=7)
    current = week(monday)
    streak = rules.replay_streak(closed, current)

    quarter = rules.quarter_start(today)
    return RhythmOut(
        goal=current.goal,
        next_week_goal=rules.goal_for_week(changes, monday + timedelta(days=7)),
        week_start=monday,
        done_this_week=current.done,
        days=[
            DayOut(date=d, counted=d in counted_days, is_today=d == today,
                   paused=any(s <= d <= e for s, e in pauses))
            for d in (monday + timedelta(days=i) for i in range(7))
        ],
        current_streak=streak.current_streak,
        best_streak=streak.best_streak,
        shields=streak.shields,
        last_week_met=streak.last_week_met,
        shield_used_last_week=streak.shield_used_last_week,
        streak_ended_last_week=streak.streak_ended_last_week,
        paused_now=any(s <= today <= e for s, e in pauses),
        pause_days_left_this_quarter=max(0, rules.PAUSE_DAYS_PER_QUARTER - rules.pause_days_in_quarter(pauses, quarter)),
        pauses=[PauseOut(id=p.id, start_date=p.start_date, end_date=p.end_date) for p in pause_rows if p.end_date >= today],
        earliest_pause_start=rules.pause_bounds(local_now(user, now)),
    )


async def set_rhythm_goal(db: AsyncSession, user: User, goal: int, now: datetime) -> None:
    """Новая цель — со следующего понедельника. Исключение: у ученика ещё нет ни
    одной засчитанной сессии (выбор цели на онбординге) — тогда сразу."""
    if goal not in rules.ALLOWED_GOALS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Цель ритма — 2, 3 или 4 сессии в неделю")
    monday = rules.week_start(local_now(user, now).date())
    has_history = await db.scalar(
        select(LearningSession.id).where(LearningSession.user_id == user.id, LearningSession.counted.is_(True)).limit(1)
    )
    effective_from = monday + timedelta(days=7) if has_history else monday
    await db.execute(delete(RhythmGoalChange).where(
        RhythmGoalChange.user_id == user.id, RhythmGoalChange.effective_from == effective_from
    ))
    db.add(RhythmGoalChange(user_id=user.id, goal=goal, effective_from=effective_from))


@router.post("/pauses", response_model=PauseOut, status_code=status.HTTP_201_CREATED)
async def create_pause(payload: PauseIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    today = local_now(user, now).date()
    earliest = rules.pause_bounds(local_now(user, now))

    def reject(detail: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY):
        raise HTTPException(status_code=code, detail=detail)

    if payload.end_date < payload.start_date:
        reject("Дата окончания паузы раньше даты начала")
    if payload.start_date < earliest:
        reject("Паузу задним числом можно поставить только в течение 48 часов после конца недели")
    if payload.start_date > today + timedelta(days=MAX_PAUSE_LEAD_DAYS):
        reject("Паузу можно запланировать не дальше чем на 60 дней вперёд")
    if (payload.end_date - payload.start_date).days + 1 > MAX_PAUSE_LENGTH_DAYS:
        reject("Пауза — не дольше 14 дней")

    existing = await _pauses(db, user.id)
    if any(p.start_date <= payload.end_date and p.end_date >= payload.start_date for p in existing):
        reject("На эти дни уже есть пауза", status.HTTP_409_CONFLICT)
    spans = [(p.start_date, p.end_date) for p in existing] + [(payload.start_date, payload.end_date)]
    for quarter in {rules.quarter_start(payload.start_date), rules.quarter_start(payload.end_date)}:
        if rules.pause_days_in_quarter(spans, quarter) > rules.PAUSE_DAYS_PER_QUARTER:
            reject("Лимит пауз — 14 дней за четверть. Если болеешь дольше — напиши нам через «Сообщить о проблеме»")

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
