"""
Почта родителя для еженедельного отчёта (app/parent_report.py, docs/product/growth-features.md A2).

Ученик: GET/POST/DELETE /parent — посмотреть, указать (уходит письмо с подтверждением), убрать.
Родитель (без входа, по токену из письма): POST /parent/confirm, POST /parent/unsubscribe — со страницы с кнопкой,
а не по одной ссылке: почтовые сканеры открывают ссылки сами и не должны подтверждать за родителя.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.rate_limit import rate_limit_by_ip, rate_limit_by_key
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.user import User
from app.parent_report import read_token, send_confirmation

router = APIRouter(prefix="/parent", tags=["parent"])


class ParentOut(BaseModel):
    email: str | None
    confirmed: bool


class ParentIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=2000)


def _out(user: User) -> ParentOut:
    return ParentOut(email=user.parent_email, confirmed=bool(user.parent_email and user.parent_confirmed_at))


@router.get("", response_model=ParentOut)
async def get_parent(user: User = Depends(get_current_user)):
    return _out(user)


@router.post("", response_model=ParentOut, dependencies=[Depends(user_write_limit)])
async def set_parent(payload: ParentIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await rate_limit_by_key("parent-link", str(user.id), max_requests=5, window_seconds=24 * 3600)
    email = payload.email.lower()
    if user.email and email == user.email.lower():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Нужна почта родителя, а не своя")
    if email != (user.parent_email or "").lower():
        user.parent_email, user.parent_confirmed_at, user.parent_report_last_sent = email, None, None
    await db.commit()
    await send_confirmation(user, email)
    return _out(user)


@router.delete("", response_model=ParentOut)
async def remove_parent(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user.parent_email, user.parent_confirmed_at, user.parent_report_last_sent = None, None, None
    await db.commit()
    return _out(user)


async def _by_token(db: AsyncSession, token: str, purpose: str) -> User:
    data = read_token(token, purpose)
    user = await db.get(User, data[0]) if data else None
    if not user or (user.parent_email or "").lower() != data[1]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ссылка недействительна или устарела")
    return user


@router.post("/confirm", dependencies=[Depends(rate_limit_by_ip("parent-token", max_requests=30, window_seconds=3600))])
async def confirm(payload: TokenIn, db: AsyncSession = Depends(get_db)):
    user = await _by_token(db, payload.token, "parent_confirm")
    if not user.parent_confirmed_at:
        user.parent_confirmed_at = datetime.now(timezone.utc)
        await db.commit()
    return {"detail": "Готово: отчёт будет приходить по воскресеньям вечером"}


@router.post("/unsubscribe", dependencies=[Depends(rate_limit_by_ip("parent-token", max_requests=30, window_seconds=3600))])
async def unsubscribe(payload: TokenIn, db: AsyncSession = Depends(get_db)):
    user = await _by_token(db, payload.token, "parent_unsub")
    user.parent_email, user.parent_confirmed_at, user.parent_report_last_sent = None, None, None
    await db.commit()
    return {"detail": "Отчёты больше не придут. Почта удалена из аккаунта ученика"}
