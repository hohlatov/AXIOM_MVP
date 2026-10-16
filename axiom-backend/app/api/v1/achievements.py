"""
Достижения «№N ОГЭ освоен» (docs/product/growth-features.md R6 + A6).

Освоение номера уже считает прогноз (app/api/v1/forecast.py: последний ответ верный и ≥ 70 % верных из пяти последних).
Здесь — момент первого освоения: он записывается и остаётся, даже если позже номер «просел» (текущее состояние видно
в прогнозе). Записываем лениво — при запросе списка: отдельный пересчёт после каждого ответа не нужен на наших объёмах.
Карточка «поделиться» строится на фронтенде по номеру (/s/n/<N>) и не содержит личных данных.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.forecast import build, load_results, oge_subtopics_total
from app.api.v1.plan import number_titles
from app.db.session import get_db
from app.models.progress import Achievement
from app.models.user import User

router = APIRouter(prefix="/progress/achievements", tags=["progress"])
TOTAL = 25


class AchievementItem(BaseModel):
    number: int
    title: str
    earned_at: datetime
    new: bool           # поздравление ещё не показано


class AchievementsOut(BaseModel):
    total: int = TOTAL
    earned: list[AchievementItem]


async def sync_achievements(db: AsyncSession, user: User, now: datetime) -> None:
    """Записать номера, освоенные сейчас, которых ещё нет среди достижений."""
    current = build(await load_results(db, user.id), oge_subtopics_total(), now)
    numbers = [n.number for n in current.numbers if n.state == "mastered"]
    if numbers:
        await db.execute(insert(Achievement).values([{"user_id": user.id, "number": n} for n in numbers])
                         .on_conflict_do_nothing(index_elements=["user_id", "number"]))
        await db.commit()


@router.get("", response_model=AchievementsOut)
async def my_achievements(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await sync_achievements(db, user, datetime.now(timezone.utc))
    rows = (await db.scalars(select(Achievement).where(Achievement.user_id == user.id).order_by(Achievement.number))).all()
    titles = await number_titles(db)
    return AchievementsOut(earned=[AchievementItem(number=a.number, title=titles.get(a.number) or f"Задание {a.number}",
                                                   earned_at=a.earned_at, new=a.seen_at is None) for a in rows])


@router.post("/seen", status_code=status.HTTP_204_NO_CONTENT)
async def mark_seen(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.execute(update(Achievement).where(Achievement.user_id == user.id, Achievement.seen_at.is_(None))
                     .values(seen_at=datetime.now(timezone.utc)))
    await db.commit()
