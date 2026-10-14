"""Админ-панель (docs/architecture/admin-panel.md): кто я и мои права, журнал действий.

Разделы с данными живут рядом со своей областью (метрики — metrics.py, сообщения — feedback.py), а права и журнал —
общие (app/core/admin.py)."""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.admin import Staff, current_staff, require_permission
from app.db.session import get_db
from app.models.staff import AdminAuditLog

router = APIRouter(prefix="/admin", tags=["admin"])


class StaffMe(BaseModel):
    role: str
    permissions: list[str]


class AuditEntry(BaseModel):
    created_at: datetime
    actor_email: str | None
    action: str
    target_type: str | None
    target_id: str | None
    details: dict | None


@router.get("/me", response_model=StaffMe)
async def staff_me(staff: Staff = Depends(current_staff)):
    """Роль и права текущего сотрудника — по ним фронтенд строит меню. Ученику — 404."""
    return StaffMe(role=staff.role, permissions=sorted(staff.permissions))


@router.get("/audit", response_model=list[AuditEntry])
async def audit_log(
    limit: int = Query(200, ge=1, le=1000),
    _: Staff = Depends(require_permission("audit.read")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit))).all()
    return [AuditEntry(created_at=r.created_at, actor_email=r.actor_email, action=r.action, target_type=r.target_type,
                       target_id=r.target_id, details=r.details) for r in rows]
