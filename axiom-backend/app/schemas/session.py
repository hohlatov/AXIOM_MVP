import uuid
from datetime import date

from pydantic import BaseModel, Field

from app.schemas.trainer import TrainerTaskOut


class FocusOption(BaseModel):
    topic: str
    state: str
    ability_score: float | None
    reason: str


class BlockProgress(BaseModel):
    done: int
    target: int


class SessionProgress(BaseModel):
    warmup: BlockProgress
    focus: BlockProgress
    fix: BlockProgress
    active_seconds: int


class SessionOut(BaseModel):
    id: uuid.UUID
    subject: str
    status: str
    resumed: bool = False
    focus_topic: str | None
    focus_options: list[FocusOption]
    warmup_topics: list[str]
    progress: SessionProgress


class SessionStartIn(BaseModel):
    # Сессии «План AXIOM» на W0 — только по математике: по русскому в банке 8 заданий,
    # сессию на 30–40 минут из них не собрать (решение заказчика, 16.09.2026).
    subject: str = Field(default="math", pattern="^math$")


class FocusIn(BaseModel):
    topic: str = Field(min_length=1, max_length=128)


class NextTaskOut(BaseModel):
    # "warmup" | "choose_focus" | "focus" | "fix" | "done"
    block: str
    task: TrainerTaskOut | None
    # тема фокуса закончилась в банке — система перешла на соседнюю (сигнал контент-команде)
    switched_focus_from: str | None = None
    progress: SessionProgress


class DayOut(BaseModel):
    date: date
    counted: bool
    paused: bool
    is_today: bool


class PauseOut(BaseModel):
    id: uuid.UUID
    start_date: date
    end_date: date


class RhythmOut(BaseModel):
    goal: int
    next_week_goal: int
    week_start: date
    done_this_week: int
    days: list[DayOut]
    current_streak: int
    best_streak: int
    shields: int
    last_week_met: bool | None
    shield_used_last_week: bool
    streak_ended_last_week: bool
    paused_now: bool
    pause_days_left_this_quarter: int
    pauses: list[PauseOut]  # текущие и будущие
    earliest_pause_start: date


class PauseIn(BaseModel):
    start_date: date
    end_date: date


class TopicChange(BaseModel):
    topic: str
    state_before: str
    state_after: str
    ability_before: float | None
    ability_after: float | None


class SessionSummaryOut(BaseModel):
    session_id: uuid.UUID
    active_minutes: int
    tasks_answered: int
    correct_answers: int
    xp_earned: int
    counted: bool
    # None — засчитана; "too_short" — меньше 20 минут и план не пройден;
    # "already_counted_today" — сегодня уже была засчитанная сессия; "empty" — нет ответов
    not_counted_reason: str | None
    topics: list[TopicChange]
    mistakes_opened: int
    mistakes_fixed: int
    level: int
    level_up: bool
    rhythm: RhythmOut
