"""Настройки напоминаний о «Пятиминутке» (app/reminders.py): включить, выбрать час, отписаться по ссылке из письма."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.user import User
from app.reminders import read_unsubscribe_token

router = APIRouter(prefix="/reminders", tags=["reminders"])


class RemindersOut(BaseModel):
    enabled: bool
    hour: int
    channel: str = "email"
    has_email: bool               # вход через VK без почты — напоминать пока некуда
    mail_ready: bool              # почта сервиса подключена (SMTP); иначе письма начнут уходить после подключения


class RemindersIn(BaseModel):
    enabled: bool | None = None
    hour: int | None = Field(default=None, ge=7, le=21)   # не будим и не пишем ночью


def _out(user: User) -> RemindersOut:
    return RemindersOut(enabled=user.reminders_enabled, hour=user.reminder_hour, has_email=bool(user.email),
                        mail_ready=bool(settings.smtp_host))


@router.get("", response_model=RemindersOut)
async def get_reminders(user: User = Depends(get_current_user)):
    return _out(user)


@router.patch("", response_model=RemindersOut, dependencies=[Depends(user_write_limit)])
async def set_reminders(payload: RemindersIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if payload.enabled and not user.email:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Для напоминаний нужна почта в аккаунте")
    if payload.enabled is not None:
        user.reminders_enabled = payload.enabled
    if payload.hour is not None:
        user.reminder_hour = payload.hour
    await db.commit()
    return _out(user)


@router.get("/unsubscribe", response_class=HTMLResponse)
async def unsubscribe(token: str, db: AsyncSession = Depends(get_db)):
    """Отписка в один клик из письма — без входа в аккаунт (ссылка подписана и живёт 60 дней)."""
    user_id = read_unsubscribe_token(token)
    user = await db.get(User, user_id) if user_id else None
    if not user:
        return HTMLResponse(_page("Ссылка устарела", "Отключить напоминания можно в AXIOM на экране «Путь»."), status_code=400)
    user.reminders_enabled = False
    await db.commit()
    return HTMLResponse(_page("Напоминания отключены", "Больше писем о пятиминутке не будет. Включить снова — на экране «Путь»."))


def _page(title: str, text: str) -> str:
    return (f'<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>{title}</title><body style="font-family:system-ui;max-width:32rem;margin:4rem auto;padding:0 1rem">'
            f'<h1 style="font-size:1.4rem">{title}</h1><p>{text}</p></body></html>')
