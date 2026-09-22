"""Схемы ритма недели. Схемы занятий — app/schemas/learning.py."""
import uuid
from datetime import date

from pydantic import BaseModel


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
    week_start: date
    done_this_week: int
    days: list[DayOut]
    current_streak: int
    best_streak: int
    last_week_met: bool | None
    streak_ended_last_week: bool
    paused_now: bool
    pauses: list[PauseOut]  # текущие и будущие
    earliest_pause_start: date


class PauseIn(BaseModel):
    start_date: date
    end_date: date
