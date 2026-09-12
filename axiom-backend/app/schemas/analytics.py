from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

# Список обязателен и закрыт (не произвольная строка) — иначе опечатки на фронте
# тихо плодят мусорные имена событий, которые потом не сойдутся в отчётах.
# Источник — docs/product/analytics-spec.md, §3-4.
ALLOWED_EVENTS: set[str] = {
    # Auth
    "signup", "signup_failed",
    "login", "login_failed",
    "logout",
    "vk_oauth_started", "vk_oauth_failed",
    "password_reset_requested", "password_reset_completed",
    # Навигация / основные экраны
    "dashboard_viewed",
    "recommendation_clicked",
    # Диагностика
    "diagnostic_started", "diagnostic_completed", "diagnostic_abandoned",
    # Тренажёр
    "task_started", "task_completed", "task_failed",
    # ИИ-ассистент
    "AI_opened", "AI_message", "AI_message_failed",
    # Обратная связь
    "feedback_submitted",
    # Диагностика фронтенда
    "client_error_shown",
    "grade_content_mismatch_shown",
    # Заготовки на будущее — фичи ещё нет, но схема закреплена заранее
    # (см. analytics-spec.md §3), чтобы её не забыли при реализации.
    "onboarding_completed", "hint_used",
    "subscription_started", "subscription_cancelled",
}


class EventIn(BaseModel):
    event_name: str
    anonymous_id: str = Field(min_length=1, max_length=64)
    properties: dict[str, Any] = Field(default_factory=dict)
    session_id: str | None = Field(default=None, max_length=64)
    page: str | None = Field(default=None, max_length=255)
    occurred_at: datetime
