import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class XpEvent(Base):
    """Журнал начислений XP (M04). Уровень не хранится, а считается из суммы —
    так каждое начисление проверяемо и объяснимо ученику («за что»), а правило
    уровня можно поменять без миграции данных. Для ~100 учеников SUM по индексу
    user_id дешевле, чем поддерживать денормализованный счётчик."""
    __tablename__ = "xp_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    # "correct_answer" | "first_try_bonus" | "mistake_fixed" | "session_counted"
    reason: Mapped[str] = mapped_column(String(32))
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_attempts.id", ondelete="CASCADE"), nullable=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_sessions.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Mistake(Base):
    """Журнал ошибок (M07): ошибка — ресурс, а не штраф.

    open → reviewed (ученик посмотрел разбор) → fixed (не раньше следующего дня с
    первой попытки верно решил *другое* задание той же темы). Одна незакрытая ошибка
    на пару (ученик, задание) — повторный неверный ответ на то же задание не плодит
    дубликаты (частичный уникальный индекс).

    Ошибка бывает двух видов: задание нашего банка (task_id, attempt_id) или карточка
    занятия «Пути» (card, number, skill_id, practice_attempt_id) — её банк живёт в
    сервисе Валентины. По карточкам незакрытая ошибка одна на навык; правила —
    app/core/card_mistakes.py."""
    __tablename__ = "mistakes"
    __table_args__ = (
        Index("ix_mistakes_user_status", "user_id", "status"),
        Index(
            "uq_mistakes_user_task_unfixed", "user_id", "task_id",
            unique=True, postgresql_where=text("status <> 'fixed'"),
        ),
        Index(
            "uq_mistakes_user_skill_unfixed", "user_id", "number", "skill_id",
            unique=True, postgresql_where=text("status <> 'fixed' AND skill_id IS NOT NULL"),
        ),
        CheckConstraint(
            "(task_id IS NOT NULL AND attempt_id IS NOT NULL AND card IS NULL) OR "
            "(task_id IS NULL AND card IS NOT NULL AND number IS NOT NULL AND skill_id IS NOT NULL "
            "AND practice_attempt_id IS NOT NULL)", name="ck_mistakes_task_or_card",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("trainer_tasks.id"), nullable=True)
    subject: Mapped[str] = mapped_column(String(32))
    topic: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="open")  # "open" | "reviewed" | "fixed"
    submitted_answer: Mapped[str] = mapped_column(String(255))
    # Код типовой ошибки из базы знаний (напр. "3.1.1.sign_transfer"), если неверный ответ совпал
    # с известным дистрактором; иначе NULL — ошибка есть, а причина неизвестна.
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_attempts.id", ondelete="CASCADE"), nullable=True
    )
    fixed_by_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_attempts.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fixed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Ошибка по карточке занятия «Пути»
    number: Mapped[int | None] = mapped_column(Integer, nullable=True)                 # номер ОГЭ в её банке
    skill_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    card: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)   # карточка, как её видел ученик
    last_wrong_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # ошибся снова
    # {"card": …, "ctx": …, "shown": […]}: выданная похожая карточка, её context_token (ученику не уходит) и карточки,
    # решение которых ученик видел, — заданием они не выдаются и ошибку не закрывают
    repeat_card: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    practice_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("practice_attempts.id", ondelete="CASCADE"), nullable=True
    )
    fixed_by_practice_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("practice_attempts.id", ondelete="SET NULL"), nullable=True
    )


class Achievement(Base):
    """Достижение «№N ОГЭ освоен» (growth-features R6): фиксируется в момент первого освоения номера и не пропадает,
    если потом ответ не сошёлся, — текущее состояние номера показывает прогноз, а здесь — заработанное.
    seen_at — ученик уже видел поздравление (на любом устройстве)."""
    __tablename__ = "achievements"
    __table_args__ = (Index("uq_achievements_user_number", "user_id", "number", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
