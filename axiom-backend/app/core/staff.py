"""Кто сотрудник и какая у него роль — без зависимостей от API (его читает и /auth/me, и проверка прав в admin.py)."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.staff import StaffRole
from app.models.user import User

OWNER, TEAM, VIEWER = "owner", "team", "viewer"
ROLES = (OWNER, TEAM, VIEWER)


def admin_emails() -> set[str]:
    return {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}


def email_is(email: str):
    """Условие «аккаунт с этой почтой»: регистр букв не различаем — это один и тот же ящик."""
    return func.lower(User.email) == email.lower()


async def staff_role(db: AsyncSession, user: User) -> str | None:
    """Роль сотрудника или None (ученик). ADMIN_EMAILS — аварийный владелец, независимо от таблицы ролей."""
    if user.email and user.email.lower() in admin_emails():
        return OWNER
    return await db.scalar(select(StaffRole.role).where(StaffRole.user_id == user.id))


async def staff_ids(db: AsyncSession) -> set[uuid.UUID]:
    """Все сотрудники — чтобы не считать их учениками в метриках."""
    ids = set((await db.scalars(select(StaffRole.user_id))).all())
    emails = admin_emails()
    if emails:
        ids |= set((await db.scalars(select(User.id).where(func.lower(User.email).in_(emails)))).all())
    return ids
