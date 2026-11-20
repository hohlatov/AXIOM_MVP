"""Эксперимент в админке (docs/product/experiment-groups.md). Только владелец (право experiment.manage).

Тумблер «идёт / остановлен» — настройка experiment_enabled в app_settings: применяется сразу, переживает перезапуск
(app/core/runtime_settings.py). Пока идёт, новые ученики распределяются по группам при регистрации. Список учеников
с группами; сменить группу — POST /admin/users/{id}/group (users_admin.py). Всё — в журнал сотрудников.
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import runtime_settings
from app.core.admin import Staff, audit, require_permission
from app.core.config import settings
from app.core.experiment import GROUPS
from app.db.session import get_db
from app.models.staff import AppSetting
from app.models.user import User

router = APIRouter(prefix="/admin/experiment", tags=["admin"])
can_manage = require_permission("experiment.manage")
KEY = runtime_settings.EXPERIMENT_SPEC.key


class GroupCount(BaseModel):
    total: int          # все ученики в группе
    assigned: int       # из них распределены в эксперименте (а не «были до старта»)


class ExperimentOut(BaseModel):
    enabled: bool
    changed_at: datetime | None
    changed_by: str | None
    groups: dict[str, GroupCount]


class ToggleIn(BaseModel):
    enabled: bool


class Participant(BaseModel):
    id: uuid.UUID
    email: str | None
    vk: bool
    group: str
    assigned_at: datetime | None
    created_at: datetime


@router.get("", response_model=ExperimentOut)
async def experiment(_: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    row = await db.get(AppSetting, KEY)
    who = await db.scalar(select(User.email).where(User.id == row.updated_by)) if row and row.updated_by else None
    counts = {g: GroupCount(total=0, assigned=0) for g in GROUPS}
    for group, total, assigned in (await db.execute(
            select(User.experiment_group, func.count(), func.count(User.experiment_assigned_at))
            .group_by(User.experiment_group))).all():
        if group in counts:
            counts[group] = GroupCount(total=total, assigned=assigned)
    return ExperimentOut(enabled=settings.experiment_enabled, changed_at=row.updated_at if row else None,
                         changed_by=who, groups=counts)


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def toggle(payload: ToggleIn, staff: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    row = await db.get(AppSetting, KEY)
    if row:
        row.value, row.updated_by, row.updated_at = payload.enabled, staff.user.id, func.now()
    else:
        db.add(AppSetting(key=KEY, value=payload.enabled, updated_by=staff.user.id))
    runtime_settings.apply(KEY, payload.enabled)
    audit(db, staff, "experiment.start" if payload.enabled else "experiment.stop", "setting", KEY)
    await db.commit()


@router.get("/participants", response_model=list[Participant])
async def participants(group: str | None = Query(None, pattern="^(full|control)$"),
                       only_assigned: bool = True, limit: int = Query(500, ge=1, le=5000),
                       _: Staff = Depends(can_manage), db: AsyncSession = Depends(get_db)):
    query = select(User)
    if only_assigned:
        query = query.where(User.experiment_assigned_at.is_not(None))
    if group:
        query = query.where(User.experiment_group == group)
    users = (await db.scalars(query.order_by(User.created_at.desc()).limit(limit))).all()
    return [Participant(id=u.id, email=u.email, vk=bool(u.vk_id), group=u.experiment_group,
                        assigned_at=u.experiment_assigned_at, created_at=u.created_at) for u in users]
