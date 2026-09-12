import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Feedback(Base):
    """Канал обратной связи (P1, docs/roadmap/90-day-plan.md, дни 1-30) —
    единственный источник сигнала от первых пользователей, пока нет
    полноценной аналитики. Просмотр пока не через отдельный UI (нет ролей/
    RBAC в системе) — PM читает таблицу напрямую; добавить админ-вьюху,
    когда появится реальный поток сообщений."""
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message: Mapped[str] = mapped_column(Text)
    page: Mapped[str | None] = mapped_column(String(255), nullable=True)  # с какой страницы отправлено
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
