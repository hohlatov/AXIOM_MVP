"""Итог прошлой недели для карточки на пути (app/weekly_recap.py, growth-features R5)."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.weekly_recap import collect_recap

router = APIRouter(tags=["progress"])


class RecapOut(BaseModel):
    week_start: date
    empty: bool
    active_days: int
    goal_days: int | None
    answers: int
    correct: int
    forecast: int | None
    forecast_before: int | None
    new_numbers: list[int]
    fixed_mistakes: int
    mistake_topics: list[str]


@router.get("/progress/recap", response_model=RecapOut)
async def weekly_recap(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    r = await collect_recap(db, user, datetime.now(timezone.utc))
    return RecapOut(empty=r.empty, **r.__dict__)
