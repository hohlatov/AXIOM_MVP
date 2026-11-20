"""Сотрудники и права (docs/architecture/admin-panel.md §4).

Роль — строка в staff_roles: owner (владелец), team (Валерия и Валентина — одинаковые права: контент и ИИ),
viewer (только метрики). Почты из ADMIN_EMAILS — аварийный владелец: вход работает, даже если таблица ролей пуста
или сломана.

Права проверяет сервер в каждом эндпоинте: require_permission("…"). Без права — 404, как будто адреса нет.
Каждое действие сотрудника — запись в журнал (audit).
"""
from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.staff import OWNER, ROLES, TEAM, VIEWER, admin_emails, staff_ids, staff_role  # noqa: F401 — реэкспорт
from app.db.session import get_db
from app.models.staff import AdminAuditLog
from app.models.user import User

# Права по ролям (§4). Владелец — всё, что ниже, плюс то, что есть только у него.
TEAM_PERMISSIONS = {
    "metrics.read",
    "feedback.read", "feedback.triage",
    "content.edit",
    "ai.settings",
}
# actions.read — журнал действий учеников (docs/security/user-action-log.md): только владелец и админы из ADMIN_EMAILS
# experiment.manage — старт/остановка эксперимента и группы учеников (docs/product/experiment-groups.md)
OWNER_ONLY = {"users.manage", "staff.manage", "system.read", "audit.read", "actions.read", "experiment.manage"}
PERMISSIONS: dict[str, set[str]] = {
    OWNER: TEAM_PERMISSIONS | OWNER_ONLY,
    TEAM: TEAM_PERMISSIONS,
    VIEWER: {"metrics.read"},
}


class Staff:
    """Сотрудник в запросе: аккаунт, роль и её права."""

    def __init__(self, user: User, role: str):
        self.user, self.role = user, role
        self.permissions = PERMISSIONS.get(role, set())

    def can(self, permission: str) -> bool:
        return permission in self.permissions


async def current_staff(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Staff:
    role = await staff_role(db, user)
    if role not in PERMISSIONS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return Staff(user, role)


def require_permission(permission: str):
    async def dependency(staff: Staff = Depends(current_staff)) -> Staff:
        if not staff.can(permission):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
        return staff
    return dependency


def audit(db: AsyncSession, staff: Staff, action: str, target_type: str | None = None, target_id: Any = None,
          details: dict | None = None) -> None:
    """Запись в журнал — в той же транзакции, что и само действие: нет действия без записи и наоборот."""
    db.add(AdminAuditLog(actor_id=staff.user.id, actor_email=staff.user.email, action=action, target_type=target_type,
                         target_id=str(target_id) if target_id is not None else None, details=details))
