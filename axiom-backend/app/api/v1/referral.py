"""
«Позови друга» (docs/product/growth-features.md, A4): своя ссылка /r/<код>, привязка друга после регистрации, счётчики.
Пригласивший видит только числа (сколько пришло и сколько получили награду) — кто именно, не показываем.
Награды начисляет app/referral_rewards.py.
"""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core import ai_budget
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.user import User
from app.referral_rewards import FRIEND_MIN_ANSWERS, REWARD

router = APIRouter(prefix="/referral", tags=["referral"])
CLAIM_WINDOW = timedelta(days=7)
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # без похожих 0/O, 1/I


class ReferralOut(BaseModel):
    code: str
    invited: int
    rewarded: int
    friend_min_answers: int
    reward: dict[str, int]
    bonus_active: dict[str, int]


class ClaimIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)


@router.get("", response_model=ReferralOut)
async def my_referral(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not user.ref_code:
        while True:
            code = "".join(secrets.choice(ALPHABET) for _ in range(8))
            if not await db.scalar(select(User.id).where(User.ref_code == code)):
                break
        user.ref_code = code
        await db.commit()
    invited = await db.scalar(select(func.count()).select_from(User).where(User.referred_by == user.id)) or 0
    rewarded = await db.scalar(select(func.count()).select_from(User).where(
        User.referred_by == user.id, User.referral_rewarded_at.is_not(None))) or 0
    return ReferralOut(code=user.ref_code, invited=invited, rewarded=rewarded, friend_min_answers=FRIEND_MIN_ANSWERS,
                       reward=REWARD, bonus_active={k: await ai_budget.bonus(k, user.id) for k in REWARD})


@router.post("/claim", dependencies=[Depends(user_write_limit)])
async def claim(payload: ClaimIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Новичок пришёл по ссылке друга: привязка — один раз и только в первую неделю после регистрации."""
    if user.referred_by:
        return {"linked": False}
    if user.created_at and datetime.now(timezone.utc) - user.created_at > CLAIM_WINDOW:
        return {"linked": False}
    inviter = await db.scalar(select(User).where(User.ref_code == payload.code.strip().upper()))
    if not inviter:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ссылка приглашения не найдена")
    if inviter.id == user.id:
        return {"linked": False}
    user.referred_by = inviter.id
    await db.commit()
    return {"linked": True}
