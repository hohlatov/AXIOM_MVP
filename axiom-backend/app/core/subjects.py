"""Предметы, открытые ученикам (ENABLED_SUBJECTS). Данные по скрытым предметам
(банк заданий, старые сессии) остаются в БД — их просто нельзя запросить через API."""
from fastapi import HTTPException, status

from app.core.config import settings

SUBJECT_LABELS = {"math": "Математика", "russian": "Русский язык"}


def enabled_subjects() -> list[str]:
    return [s for s in (x.strip() for x in settings.enabled_subjects.split(",")) if s in SUBJECT_LABELS]


def require_enabled(subject: str) -> None:
    if subject not in enabled_subjects():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Этот предмет пока недоступен")
