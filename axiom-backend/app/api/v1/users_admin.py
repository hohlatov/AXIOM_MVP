"""
Ученики и запросы по данным (docs/architecture/admin-panel.md §6.5) — только владелец (право users.manage).

Запросы по 152-ФЗ приходят на почту оператора, срок ответа — 10 рабочих дней. Здесь их исполняют:
- поиск по точной почте, VK ID или id; карточка — только числа активности, без ответов и переписки;
- выгрузка всех данных ученика файлом (право на доступ, ст. 14) — по всем таблицам с его данными;
- удаление по запросу (с паролем владельца и причиной) — то же, что «Удалить аккаунт» у ученика;
- блокировка входа (данные остаются), письмо со ссылкой на сброс пароля.
Каждое действие — в журнал; почта в журнале — замаскированная: запись доказывает исполнение запроса, не храня адрес.
"""
import base64
import secrets
import uuid
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import PASSWORD_RESET_KEY_PREFIX, PASSWORD_RESET_TTL_SECONDS
from app.core.admin import Staff, audit, require_permission
from app.core.config import settings
from app.core.email import send_password_reset_email
from app.core.redis import get_redis
from app.core.security import verify_password
from app.core.staff import staff_role
from app.db.session import get_db
from app.models.analytics import AnalyticsEvent, UserAction
from app.models.assistant import ChatMessage, ChatSession
from app.models.classroom import ClassMember, Classroom
from app.models.diagnostics import DiagnosticAnswer, DiagnosticResult, DiagnosticSession
from app.models.feedback import Feedback
from app.models.game import Avatar, CoinEvent, GameProfile, Gift
from app.models.knowledge import KnowledgeState
from app.models.practice import PracticeAttempt
from app.models.progress import Achievement, Mistake, XpEvent
from app.models.session import LearningSession, RhythmPause
from app.models.trainer import OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User

router = APIRouter(prefix="/admin/users", tags=["admin"])
can_manage = require_permission("users.manage")

# Таблицы с user_id — выгрузка и счётчики берут их все; новая таблица с данными ученика добавляется сюда.
USER_TABLES = {
    "attempts": TaskAttempt, "mistakes": Mistake, "knowledge": KnowledgeState, "learning_sessions": LearningSession,
    "rhythm_pauses": RhythmPause, "xp_events": XpEvent, "oge_submissions": OgeSubmission, "chat_sessions": ChatSession,
    "diagnostic_sessions": DiagnosticSession, "feedback": Feedback, "class_memberships": ClassMember,
    "analytics_events": AnalyticsEvent, "achievements": Achievement,
    # практика по шагам и журнал действий — тоже данные ученика: в выгрузку по запросу (их здесь не было до 03.11)
    "practice_attempts": PracticeAttempt, "user_actions": UserAction,
    # «Моя страница»: ник и оформление, коины, отправленные подарки
    "game_profile": GameProfile, "coin_events": CoinEvent, "gifts": Gift, "avatars": Avatar,
}
USER_FIELDS_HIDDEN = {"password_hash", "token_version"}


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


def _plain(row) -> dict[str, Any]:
    out = {}
    for col in inspect(row).mapper.column_attrs:
        value = getattr(row, col.key)
        if isinstance(value, (uuid.UUID, datetime, date)):
            value = value.isoformat() if not isinstance(value, uuid.UUID) else str(value)
        elif isinstance(value, bytes):          # картинка аватара
            value = base64.b64encode(value).decode()
        out[col.key] = value
    return out


class UserRow(BaseModel):
    id: uuid.UUID
    email: str | None
    vk: bool
    created_at: datetime
    blocked: bool
    staff_role: str | None


class UserCard(UserRow):
    grade: int | None
    timezone: str
    parental_consent_given: bool
    parental_consent_at: datetime | None
    consent_version: str | None
    reminders_enabled: bool
    last_activity: datetime | None
    counts: dict[str, int]
    classes: list[str]
    experiment_group: str = "full"
    experiment_assigned_at: datetime | None = None


class GroupIn(BaseModel):
    group: Literal["full", "control"]


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class DeleteIn(ReasonIn):
    password: str = Field(min_length=1, max_length=200)


async def _user(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ученик не найден")
    return user


@router.get("", response_model=list[UserRow])
async def find_users(q: str = Query(min_length=3, max_length=255), _: Staff = Depends(can_manage),
                     db: AsyncSession = Depends(get_db)):
    """Поиск по точной почте, VK ID или id — без общего списка учеников с почтами."""
    q = q.strip()
    conditions = [func.lower(User.email) == q.lower(), User.vk_id == q]
    try:
        conditions.append(User.id == uuid.UUID(q))
    except ValueError:
        pass
    users = (await db.scalars(select(User).where(or_(*conditions)).limit(20))).all()
    return [UserRow(id=u.id, email=u.email, vk=bool(u.vk_id), created_at=u.created_at, blocked=bool(u.blocked_at),
                    staff_role=await staff_role(db, u)) for u in users]


@router.get("/{user_id}", response_model=UserCard)
async def user_card(user_id: uuid.UUID, staff: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    u = await _user(db, user_id)
    counts = {}
    for name, model in USER_TABLES.items():
        counts[name] = await db.scalar(select(func.count()).select_from(model).where(model.user_id == u.id)) or 0
    counts["chat_messages"] = await db.scalar(select(func.count()).select_from(ChatMessage).join(
        ChatSession, ChatSession.id == ChatMessage.session_id).where(ChatSession.user_id == u.id)) or 0
    last = await db.scalar(select(func.max(TaskAttempt.created_at)).where(TaskAttempt.user_id == u.id))
    classes = (await db.scalars(select(Classroom.name).join(ClassMember, ClassMember.class_id == Classroom.id)
                                .where(ClassMember.user_id == u.id))).all()
    audit(db, staff, "users.view", "user", u.id)
    await db.commit()
    return UserCard(id=u.id, email=u.email, vk=bool(u.vk_id), created_at=u.created_at, blocked=bool(u.blocked_at),
                    staff_role=await staff_role(db, u), grade=u.grade, timezone=u.timezone,
                    parental_consent_given=u.parental_consent_given, parental_consent_at=u.parental_consent_at,
                    consent_version=u.consent_version, reminders_enabled=u.reminders_enabled, last_activity=last,
                    counts=counts, classes=list(classes), experiment_group=u.experiment_group,
                    experiment_assigned_at=u.experiment_assigned_at)


@router.post("/{user_id}/group", status_code=status.HTTP_204_NO_CONTENT)
async def set_group(user_id: uuid.UUID, payload: GroupIn, staff: Staff = Depends(can_manage),
                    db: AsyncSession = Depends(get_db)):
    """Группа эксперимента вручную (docs/product/experiment-groups.md): исправить ошибку распределения или включить
    в эксперимент того, кто зарегистрировался до него. Смена — в журнал: для анализа важно, кто и когда был где."""
    u = await _user(db, user_id)
    before = u.experiment_group
    u.experiment_group = payload.group
    u.experiment_assigned_at = datetime.now(timezone.utc)
    audit(db, staff, "users.group", "user", u.id, {"from": before, "to": payload.group})
    await db.commit()


@router.get("/{user_id}/export")
async def export_user(user_id: uuid.UUID, staff: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    """Все данные ученика одним файлом — ответ на запрос о доступе к персональным данным."""
    u = await _user(db, user_id)
    data: dict[str, Any] = {"exported_at": datetime.now(timezone.utc).isoformat(),
                            "account": {k: v for k, v in _plain(u).items() if k not in USER_FIELDS_HIDDEN}}
    for name, model in USER_TABLES.items():
        data[name] = [_plain(r) for r in (await db.scalars(select(model).where(model.user_id == u.id))).all()]
    chat_ids = [c["id"] for c in data["chat_sessions"]]
    data["chat_messages"] = [_plain(r) for r in (await db.scalars(select(ChatMessage).where(
        ChatMessage.session_id.in_([uuid.UUID(i) for i in chat_ids])))).all()] if chat_ids else []
    diag_ids = [uuid.UUID(d["id"]) for d in data["diagnostic_sessions"]]
    for name, model in (("diagnostic_results", DiagnosticResult), ("diagnostic_answers", DiagnosticAnswer)):
        data[name] = [_plain(r) for r in (await db.scalars(select(model).where(model.session_id.in_(diag_ids)))).all()] \
            if diag_ids else []
    task_ids = {uuid.UUID(a["task_id"]) for a in data["attempts"]}
    data["tasks_answered"] = {str(t.id): {"topic": t.topic, "question": t.question} for t in (await db.scalars(
        select(TrainerTask).where(TrainerTask.id.in_(task_ids)))).all()} if task_ids else {}
    data["owned_classes"] = [_plain(r) for r in (await db.scalars(select(Classroom).where(Classroom.owner_id == u.id))).all()]
    audit(db, staff, "users.export", "user", u.id, {"email": mask_email(u.email)})
    await db.commit()
    filename = f"axiom-data-{str(u.id)[:8]}.json"
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/{user_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, payload: DeleteIn, staff: Staff = Depends(can_manage),
                      db: AsyncSession = Depends(get_db)):
    """Удаление по запросу ученика или родителя — как «Удалить аккаунт» у самого ученика (каскад + аналитика)."""
    if not (staff.user.password_hash and verify_password(payload.password, staff.user.password_hash)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Неверный пароль")
    u = await _user(db, user_id)
    if u.id == staff.user.id or await staff_role(db, u):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Сотрудника так не удалить: сначала снимите роль")
    audit(db, staff, "users.delete", "user", u.id, {"email": mask_email(u.email), "reason": payload.reason})
    await db.execute(delete(AnalyticsEvent).where(AnalyticsEvent.user_id == u.id))
    await db.delete(u)
    await db.commit()


@router.post("/{user_id}/block", status_code=status.HTTP_204_NO_CONTENT)
async def block_user(user_id: uuid.UUID, payload: ReasonIn, staff: Staff = Depends(can_manage),
                     db: AsyncSession = Depends(get_db)):
    u = await _user(db, user_id)
    if u.id == staff.user.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Себя заблокировать нельзя")
    if not u.blocked_at:
        u.blocked_at = datetime.now(timezone.utc)
        u.token_version = (u.token_version or 0) + 1   # открытые сессии закрываются сразу
        audit(db, staff, "users.block", "user", u.id, {"email": mask_email(u.email), "reason": payload.reason})
        await db.commit()


@router.post("/{user_id}/unblock", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_user(user_id: uuid.UUID, staff: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    u = await _user(db, user_id)
    if u.blocked_at:
        u.blocked_at = None
        audit(db, staff, "users.unblock", "user", u.id, {"email": mask_email(u.email)})
        await db.commit()


@router.post("/{user_id}/password-reset")
async def send_reset(user_id: uuid.UUID, staff: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    """Письмо со ссылкой на сброс пароля — когда родитель или ученик не может войти. Пароль владелец не видит."""
    u = await _user(db, user_id)
    if not u.email:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="У аккаунта нет почты (вход через VK ID)")
    token = secrets.token_urlsafe(32)
    await get_redis().setex(f"{PASSWORD_RESET_KEY_PREFIX}{token}", PASSWORD_RESET_TTL_SECONDS, str(u.id))
    await send_password_reset_email(u.email, f"{settings.frontend_url}/reset-password?token={token}")
    audit(db, staff, "users.password_reset", "user", u.id, {"email": mask_email(u.email)})
    await db.commit()
    return {"detail": "Письмо со ссылкой отправлено (если почта настроена на сервере)"}
