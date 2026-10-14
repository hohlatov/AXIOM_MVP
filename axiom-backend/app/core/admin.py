"""Администратор (оператор пилота): почты из ADMIN_EMAILS. Ролей в системе нет — для пилота хватает списка.

Не-админу админские эндпоинты отвечают 404, как будто их нет: незачем подсказывать, что они существуют."""
from fastapi import Depends, HTTPException, status

from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.models.user import User


def admin_emails() -> set[str]:
    return {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.email or user.email.lower() not in admin_emails():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return user
