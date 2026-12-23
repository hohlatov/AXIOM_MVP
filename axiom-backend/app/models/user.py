import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    vk_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grade: Mapped[int | None] = mapped_column(nullable=True)  # класс ученика, напр. 9
    parental_consent_given: Mapped[bool] = mapped_column(default=False)
    parental_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # редакция /consent и /privacy, с которой согласились (app/core/legal.py); NULL — до публикации документов
    consent_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # вход заблокирован владельцем (админка §6.5); данные не удаляются
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Отчёт родителю раз в неделю (growth-features A2): почта родителя, его подтверждение, последняя отправка
    parent_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parent_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    parent_report_last_sent: Mapped[date | None] = mapped_column(Date, nullable=True)
    # «Позови друга» (growth-features A4): свой код ссылки, кто пригласил, когда выдана награда за друга
    ref_code: Mapped[str | None] = mapped_column(String(12), unique=True, index=True, nullable=True)
    referred_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    referral_rewarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # IANA-пояс ученика: граница «дня» для дневного лимита XP и недели ритма.
    # В РФ 11 часовых поясов — считать всех по Москве нельзя.
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow", server_default="Europe/Moscow")
    # Цель ритма: 2, 3 или 4 сессии в неделю. Действует сразу — истории изменений нет
    # (убрана 19.09.2026 вместе со щитами: правило должно объясняться одной фразой).
    # Версия сессий: токен несёт её в claim "ver", и токен с устаревшей версией отклоняется. Сброс пароля увеличивает
    # версию, поэтому украденная сессия не переживает смену пароля (docs/security/session-cookies.md).
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rhythm_goal: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    # Цель (экран после регистрации): целевая отметка 3/4/5 или None — «пока не знаю»;
    # дни занятий «0,2,4» (0 — понедельник) — пригодятся для напоминаний; goal_set_at
    # отмечает, что экран цели пройден или пропущен, и больше его не показываем.
    target_grade: Mapped[int | None] = mapped_column(Integer, nullable=True)
    study_days: Mapped[str | None] = mapped_column(String(20), nullable=True)
    goal_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Напоминание о пятиминутке (по согласию ученика): местный час и дата последнего письма — не чаще раза в день
    reminders_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    reminder_hour: Mapped[int] = mapped_column(Integer, default=17, server_default="17")
    last_reminder_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Эксперимент (docs/product/experiment-groups.md): full — весь функционал, control — без помощника, подсказок,
    # пояснений и правильных ответов. Новым ученикам группу назначает сервер при регистрации (поровну, случайно);
    # зарегистрированные до эксперимента — full. Сменить может владелец в карточке ученика.
    experiment_group: Mapped[str] = mapped_column(String(16), default="full", server_default="full")
    experiment_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# один ящик — один аккаунт, как бы его ни набрали (см. core/staff.py::email_is)
Index("uq_users_email_lower", func.lower(User.email), unique=True)
