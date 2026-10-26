import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class OgeContext(Base):
    """Общее условие заданий 1–5 ОГЭ (текст, картинка, таблица): одно на блок из пяти заданий."""
    __tablename__ = "oge_contexts"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str | None] = mapped_column(String(128), nullable=True)
    subtopic: Mapped[str | None] = mapped_column(String(128), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    images: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    table: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    complete: Mapped[bool] = mapped_column(Boolean, default=False)   # есть все задания 1–5 — годится для варианта
    bank_version: Mapped[str] = mapped_column(String(16))


class TrainerTask(Base):
    __tablename__ = "trainer_tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject: Mapped[str] = mapped_column(String(32))          # "math" | "russian"
    topic: Mapped[str] = mapped_column(String(128))            # напр. "Уравнения"
    difficulty: Mapped[int] = mapped_column(Integer, default=1)  # 1-5
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)  # None => свободный ответ
    correct_answer: Mapped[str] = mapped_column(String(255))
    explanation: Mapped[str] = mapped_column(Text)  # разбор ошибки — показывается после ответа
    # "bank" — написано вручную (seed_tasks.py), "generated" — из генератора
    # (app/content/generators.py). Нужно, чтобы отличать в аналитике и при ревью контента.
    source: Mapped[str] = mapped_column(String(16), default="bank", server_default="bank")
    # Задания из базы знаний Валентины (app/content/kb_tasks.json, source="kb"): стабильный id из KB
    # для идемпотентного импорта, подтема/навык каталога, версия контента, подсказки по типовым ошибкам.
    external_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)   # у банка навыков бывает до 60 символов
    subtopic_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    skill_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kb_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # [{"answer": "...", "error_code": "3.1.1.sign_transfer", "hint": "..."}] — по неверному ответу
    # ученика без LLM понятно, что именно он сделал не так.
    error_hints: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # "plain" — обычный текст, "latex" — формулы в $...$ (клиент рисует через KaTeX)
    notation: Mapped[str] = mapped_column(String(8), default="plain", server_default="plain")
    # Банк вариантов ОГЭ (source="oge", docs/architecture/valentina-ui-migration.md): номер задания 1–19, подтема,
    # данные для рисунка (координатная прямая, график, фигура, таблица) и общий контекст блока 1–5.
    oge_number: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    subtopic_title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    visual: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    context_key: Mapped[str | None] = mapped_column(String(32), ForeignKey("oge_contexts.key"), nullable=True)
    # Часть 2 (№20–25): критерии, эталонный график/построение, образец решения. Закрыто: уходит только в проверку.
    grading: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Банк навыков (source="skills", фаза 3): название навыка, тип ответа (number, interval, expression, text, proof…),
    # нужно ли письменное решение и рабочая область ученика (short | solution | graph | geometry). Рисунок — в visual.
    skill_title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    answer_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    requires_solution: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    workspace_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # true — краткий ответ проверяем сами (answer_check); false — проверяет модель (выражение, текст, порядок, форма записи)
    auto_check: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # «Снято с выдачи» командой (админка, §6.4): задание не попадает ни в одну подборку; импорт банка его не трогает
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disabled_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkillTheory(Base):
    """Теория по навыку, написанная моделью Валентины один раз (/api/skills/theory) и сохранённая у нас:
    не платим за неё при каждом открытии, и все ученики видят один и тот же текст."""
    __tablename__ = "skill_theory"

    skill_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    subtopic_id: Mapped[str] = mapped_column(String(16))
    content: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OgeSubmission(Base):
    """Развёрнутое решение задания 20–25: что ученик записал и построил и что сказала проверка.
    Хранится у нас (а не только в браузере), удаляется вместе с учеником."""
    __tablename__ = "oge_submissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trainer_tasks.id"), index=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_sessions.id", ondelete="SET NULL"), nullable=True)
    work: Mapped[dict] = mapped_column(JSONB)                  # шаги решения, график, построение
    result: Mapped[dict] = mapped_column(JSONB)                # ответ проверки (вердикт, замечания, структурная проверка)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)   # None — оценки нет (ИИ недоступен)
    max_score: Mapped[int] = mapped_column(Integer)
    ai_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaskAttempt(Base):
    __tablename__ = "task_attempts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # task_id намеренно без ondelete — trainer_tasks это контент, а не персональные
    # данные, удаление пользователя не должно её касаться (и удаление задания —
    # отдельный, не 152-ФЗ, вопрос, не в объёме этой миграции).
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trainer_tasks.id"), index=True)
    submitted_answer: Mapped[str] = mapped_column(String(255))
    is_correct: Mapped[bool] = mapped_column(Boolean)
    # Попытка внутри учебной сессии (M03) и блок плана: "warmup" | "focus" | "fix".
    # NULL — свободная практика в тренажёре вне сессии.
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("learning_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_block: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
