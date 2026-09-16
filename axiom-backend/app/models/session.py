import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class LearningSession(Base):
    """Учебная сессия «План AXIOM» (M03): разминка → фокус → работа над ошибками → итог.

    План (темы разминки, варианты фокуса, выбранный фокус, цели блоков) и снимок
    карты навыков на старте хранятся в JSONB: это внутренняя структура одной
    сессии, по ней не строятся запросы — отдельные таблицы здесь лишняя сложность.

    Засчитанная в ритм сессия — не больше одной за местный календарный день
    (частичный уникальный индекс по counted_local_date)."""
    __tablename__ = "learning_sessions"
    __table_args__ = (
        Index("ix_learning_sessions_user_status", "user_id", "status"),
        Index(
            "uq_learning_sessions_user_counted_day", "user_id", "counted_local_date",
            unique=True, postgresql_where=text("counted"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    subject: Mapped[str] = mapped_column(String(32))
    mode: Mapped[str] = mapped_column(String(32), default="plan")
    status: Mapped[str] = mapped_column(String(16), default="active")  # "active" | "completed" | "abandoned"
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    skills_before: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    active_seconds: Mapped[int] = mapped_column(Integer, default=0)
    counted: Mapped[bool] = mapped_column(Boolean, default=False)
    counted_local_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RhythmGoalChange(Base):
    """История цели ритма (2/3/4 сессии в неделю). Новая цель действует со
    следующего понедельника — иначе цель можно понизить в воскресенье, чтобы
    «спасти» неделю. История нужна, чтобы прошлые недели считались по той цели,
    которая действовала тогда."""
    __tablename__ = "rhythm_goal_changes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    goal: Mapped[int] = mapped_column(Integer)
    effective_from: Mapped[date] = mapped_column(Date)  # понедельник
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RhythmPause(Base):
    """Пауза ритма (каникулы, болезнь, соревнования) — причину не спрашиваем.
    Неделя с недобором, на которую приходится пауза, не ломает серию."""
    __tablename__ = "rhythm_pauses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
