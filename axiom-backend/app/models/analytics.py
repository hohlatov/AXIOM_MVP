import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class AnalyticsEvent(Base):
    """Событийная аналитика — P0, см. docs/product/analytics-spec.md. Обычная
    таблица Postgres с индексом (event_name, occurred_at) — для ~100
    пользователей этого достаточно на годы вперёд, отдельная очередь/ClickHouse
    не нужны (docs/PRINCIPLES.md: не оптимизировать преждевременно под масштаб,
    которого нет)."""
    __tablename__ = "analytics_events"
    __table_args__ = (Index("ix_analytics_events_name_time", "event_name", "occurred_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    anonymous_id: Mapped[str] = mapped_column(String(64), index=True)
    # nullable — часть событий (signup_failed, login_failed) происходит до того, как
    # пользователь аутентифицирован; user_id заполняется из JWT, если он валиден
    # (см. get_current_user_optional), а не из тела запроса — клиенту нельзя доверять
    # чужой user_id.
    #
    # ondelete=SET NULL (не CASCADE, в отличие от остальных FK на users): при удалении
    # аккаунта агрегатная статистика (воронки, счётчики событий) остаётся — теряется
    # только привязка к конкретному человеку, а не сам факт события. В отличие от
    # чатов/диагностики/фидбека это не персональный контент, который нужно стирать
    # целиком, — событие само по себе анонимно полезно (например, для funnel-анализа)
    # и без user_id.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_name: Mapped[str] = mapped_column(String(64))
    properties: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page: Mapped[str | None] = mapped_column(String(255), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserAction(Base):
    """Каждое действие пользователя, которое что-то меняет (POST/PUT/PATCH/DELETE к /api/v1), — пишет сервер
    (app/core/action_log.py), а не фронтенд: журнал полон, даже если в новом разделе забыли track(). Без тела запроса:
    ответы и вопросы ассистенту лежат в своих таблицах. Удаляется вместе с аккаунтом и через 180 дней
    (docs/security/user-action-log.md)."""
    __tablename__ = "user_actions"
    __table_args__ = (Index("ix_user_actions_user_time", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(8))
    route: Mapped[str] = mapped_column(String(160))            # шаблон: /api/v1/practice/{number}/check
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)   # параметры пути, кроме токенов
    status: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
