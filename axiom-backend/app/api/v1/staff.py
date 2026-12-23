"""
Сотрудники (docs/architecture/admin-panel.md §5, §6.6): владелец приглашает по почте, выдаёт, меняет и снимает роли.

- Приглашение — одноразовая ссылка на 48 ч (Redis, как сброс пароля). По ней сотрудник задаёт пароль от 12 символов;
  галочки согласия ученика нет — это не ученик. Если аккаунт с этой почтой уже есть, роль выдаётся сразу.
- Пока сайт открыт по HTTP (не localhost), права не выдаются: пароль и cookie сотрудника шли бы по сети открытым
  текстом (находка Н2). Аварийный владелец из ADMIN_EMAILS работает всегда.
- Роль «Владелец» — только с повторным вводом пароля владельца. Свою роль менять и снимать нельзя.
- Снятие роли отзывает сессии сотрудника (token_version). Каждое действие — в журнал.
"""
import json
import secrets
import uuid
from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.admin import Staff, audit, require_permission
from app.core.config import settings
from app.core.email import send_email
from app.core.rate_limit import rate_limit_by_ip
from app.core.redis import get_redis
from app.core.security import hash_password, verify_password
from app.core.staff import admin_emails, email_is
from app.db.session import get_db
from app.models.staff import AdminAuditLog, StaffRole
from app.models.user import User

router = APIRouter(prefix="/admin/staff", tags=["admin"])
invite_router = APIRouter(prefix="/staff/invite", tags=["staff"])

INVITE_TTL_SECONDS = 48 * 3600
INVITE_PREFIX = "staffinvite:"
ROLE_TITLE = {"owner": "Владелец", "team": "Команда", "viewer": "Наблюдатель"}
Role = Literal["owner", "team", "viewer"]


class StaffMember(BaseModel):
    user_id: uuid.UUID
    email: str | None
    role: str
    granted_at: datetime | None
    from_env: bool          # аварийный владелец из ADMIN_EMAILS — в интерфейсе не меняется


class PendingInvite(BaseModel):
    email: str
    role: str
    expires_in_hours: int


class StaffList(BaseModel):
    staff: list[StaffMember]
    invites: list[PendingInvite]
    https_ready: bool


class GrantIn(BaseModel):
    email: EmailStr
    role: Role
    password: str | None = Field(default=None, max_length=200)   # пароль владельца — для роли «Владелец»


class RoleIn(BaseModel):
    role: Role
    password: str | None = Field(default=None, max_length=200)


class InviteInfo(BaseModel):
    email: str
    role: str


class AcceptIn(BaseModel):
    token: str = Field(min_length=10, max_length=100)
    password: str = Field(min_length=12, max_length=200)


def https_ready() -> bool:
    """Выдавать права можно по HTTPS или на локальном стенде."""
    url = urlparse(settings.frontend_url)
    return url.scheme == "https" or url.hostname in ("localhost", "127.0.0.1")


def _require_https() -> None:
    if not https_ready():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Сначала подключите домен и HTTPS: по HTTP пароль сотрудника идёт открытым текстом")


def _confirm_owner_password(staff: Staff, role: str, password: str | None) -> None:
    if role == "owner" and not (password and staff.user.password_hash and verify_password(password, staff.user.password_hash)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Для роли «Владелец» введите свой пароль")


@router.get("", response_model=StaffList)
async def list_staff(_: Staff = Depends(require_permission("staff.manage")), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(StaffRole, User.email).join(User, User.id == StaffRole.user_id))).all()
    env = admin_emails()
    staff = [StaffMember(user_id=r.StaffRole.user_id, email=r.email, role=r.StaffRole.role,
                         granted_at=r.StaffRole.granted_at, from_env=False) for r in rows]
    known = {s.user_id for s in staff}
    if env:
        for u in (await db.scalars(select(User).where(func.lower(User.email).in_(env)))).all():
            if u.id not in known:
                staff.append(StaffMember(user_id=u.id, email=u.email, role="owner", granted_at=None, from_env=True))
            else:
                next(s for s in staff if s.user_id == u.id).from_env = True
    redis = get_redis()
    invites = []
    async for key in redis.scan_iter(f"{INVITE_PREFIX}*"):
        data = await redis.get(key)
        ttl = await redis.ttl(key)
        if data:
            item = json.loads(data)
            invites.append(PendingInvite(email=item["email"], role=item["role"], expires_in_hours=max(0, ttl) // 3600))
    return StaffList(staff=sorted(staff, key=lambda s: (s.role, s.email or "")), invites=invites, https_ready=https_ready())


@router.post("")
async def grant_or_invite(payload: GrantIn, staff: Staff = Depends(require_permission("staff.manage")),
                          db: AsyncSession = Depends(get_db)):
    _require_https()
    _confirm_owner_password(staff, payload.role, payload.password)
    email = payload.email.lower()
    user = await db.scalar(select(User).where(email_is(email)))
    if user:
        if user.id == staff.user.id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Свою роль менять нельзя")
        row = await db.get(StaffRole, user.id)
        before = row.role if row else None
        if row:
            row.role = payload.role
        else:
            db.add(StaffRole(user_id=user.id, role=payload.role, granted_by=staff.user.id))
        audit(db, staff, "staff.grant", "user", user.id, {"email": email, "from": before, "to": payload.role})
        await db.commit()
        return {"status": "granted"}

    token = secrets.token_urlsafe(32)
    await get_redis().setex(f"{INVITE_PREFIX}{token}", INVITE_TTL_SECONDS,
                            json.dumps({"email": email, "role": payload.role, "invited_by": str(staff.user.id)}))
    link = f"{settings.frontend_url}/staff/invite?token={token}"
    sent = await send_email(email, "Приглашение в команду AXIOM",
                            f"Вас пригласили в команду AXIOM, роль «{ROLE_TITLE[payload.role]}».\n\n"
                            f"Задайте пароль по ссылке (действует 48 часов):\n{link}\n\n"
                            "Если вы не ждали этого письма, просто удалите его.")
    audit(db, staff, "staff.invite", "email", email, {"role": payload.role, "mail_sent": sent})
    await db.commit()
    return {"status": "invited", "mail_sent": sent}


@router.patch("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_role(user_id: uuid.UUID, payload: RoleIn, staff: Staff = Depends(require_permission("staff.manage")),
                      db: AsyncSession = Depends(get_db)):
    _require_https()
    if user_id == staff.user.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Свою роль менять нельзя")
    row = await db.get(StaffRole, user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
    _confirm_owner_password(staff, payload.role, payload.password)
    if row.role != payload.role:
        audit(db, staff, "staff.role", "user", user_id, {"from": row.role, "to": payload.role})
        row.role = payload.role
    await db.commit()


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke(user_id: uuid.UUID, staff: Staff = Depends(require_permission("staff.manage")),
                 db: AsyncSession = Depends(get_db)):
    if user_id == staff.user.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Свою роль снять нельзя")
    row = await db.get(StaffRole, user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
    user = await db.get(User, user_id)
    audit(db, staff, "staff.revoke", "user", user_id, {"email": user.email if user else None, "role": row.role})
    await db.delete(row)
    if user:
        user.token_version = (user.token_version or 0) + 1   # сессии сотрудника перестают приниматься сразу
    await db.commit()


async def _invite(token: str) -> dict:
    data = await get_redis().get(f"{INVITE_PREFIX}{token}")
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Приглашение недействительно или истекло")
    return json.loads(data)


@invite_router.get("/{token}", response_model=InviteInfo,
                   dependencies=[Depends(rate_limit_by_ip("staff-invite", max_requests=30, window_seconds=3600))])
async def invite_info(token: str):
    item = await _invite(token)
    return InviteInfo(email=item["email"], role=item["role"])


@invite_router.post("/accept", dependencies=[Depends(rate_limit_by_ip("staff-invite", max_requests=30, window_seconds=3600))])
async def accept_invite(payload: AcceptIn, db: AsyncSession = Depends(get_db)):
    item = await _invite(payload.token)
    if await db.scalar(select(User).where(email_is(item["email"]))):
        # аккаунт появился, пока приглашение ждало: чужой пароль не перезаписываем — роль выдаст владелец
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Аккаунт с этой почтой уже есть: войдите в него, а владелец выдаст роль")
    invited_by = uuid.UUID(item["invited_by"]) if item.get("invited_by") else None
    user = User(email=item["email"], password_hash=hash_password(payload.password))
    db.add(user)
    await db.flush()
    db.add(StaffRole(user_id=user.id, role=item["role"], granted_by=invited_by))
    db.add(AdminAuditLog(actor_id=user.id, actor_email=user.email, action="staff.invite_accepted", target_type="user",
                         target_id=str(user.id), details={"role": item["role"], "invited_by": item.get("invited_by")}))
    await db.commit()
    await get_redis().delete(f"{INVITE_PREFIX}{payload.token}")   # одноразовое
    return {"detail": "Пароль задан. Войдите с этой почтой"}
