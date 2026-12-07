import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class PracticeState(Base):
    """Где ученик в практике по шагам Валентины (/api/practice/bank/*) по номеру и ветке.

    Её движок ничего не хранит: путь считается по подписанным квитанциям проверок (receipts) и токену
    прогресса, которые клиент присылает обратно. Клиент здесь — наш сервер: токены живут у нас, браузер их
    не видит и не может подменить. Квитанций держим последние 100 (больше её API не принимает);
    накопленное сверх них сохраняет progress_token."""
    __tablename__ = "practice_states"
    __table_args__ = (UniqueConstraint("user_id", "number", "branch", name="uq_practice_state"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    branch: Mapped[str] = mapped_column(String(30), default="")          # "" — у номера нет веток (№7)
    receipts: Mapped[list] = mapped_column(JSONB, default=list)
    previous_ids: Mapped[list] = mapped_column(JSONB, default=list)      # выданные задания, свежие в конце
    progress_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    help_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # ученик открывал подсказку к текущему
    task: Mapped[dict | None] = mapped_column(JSONB, nullable=True)      # текущее задание, как его видит ученик
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PracticeAttempt(Base):
    """Одна проверка ответа в практике по шагам: для прогресса, аналитики и разбора ошибок у нас."""
    __tablename__ = "practice_attempts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    branch: Mapped[str] = mapped_column(String(30), default="")
    task_id: Mapped[str] = mapped_column(String(150))                    # id карточки в её банке (в быстрой проверке — задания ОГЭ)
    skill_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    difficulty: Mapped[int] = mapped_column(Integer, default=1)
    answer: Mapped[str] = mapped_column(String(500))
    task_text: Mapped[str | None] = mapped_column(String(300), nullable=True)   # начало условия — для журнала действий
    assessment: Mapped[str] = mapped_column(String(16))                  # correct | partial | incorrect | skipped (быстрая проверка)
    assisted: Mapped[bool] = mapped_column(Boolean, default=False)       # после подсказки
    ai_used: Mapped[bool] = mapped_column(Boolean, default=False)
    # ответ в занятии «Пути» по её карточкам (app/core/lesson_cards.py): занятие и этап — check/training/control/review/retry
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    session_block: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
