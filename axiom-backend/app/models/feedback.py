import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Feedback(Base):
    """Канал обратной связи: общая форма из меню и «Сообщить об ошибке» у заданий и ответов ассистента.
    У сообщения об ошибке — категория, задание (task_id) и короткий контекст (ответ ученика, фрагмент ответа
    ассистента). Оператор разбирает их на /admin/feedback (status: new → done)."""
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message: Mapped[str] = mapped_column(Text)
    page: Mapped[str | None] = mapped_column(String(255), nullable=True)  # с какой страницы отправлено
    category: Mapped[str | None] = mapped_column(String(24), nullable=True)   # FEEDBACK_CATEGORIES; None — общая форма
    task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)    # trainer_tasks.id (строкой) или id навыка
    context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="new", server_default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
