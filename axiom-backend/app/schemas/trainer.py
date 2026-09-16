import uuid

from pydantic import BaseModel, Field


class TrainerTaskOut(BaseModel):
    """Без correct_answer и explanation — их отдаём только после ответа."""
    id: uuid.UUID
    subject: str
    topic: str
    difficulty: int
    question: str
    options: list[str] | None

    class Config:
        from_attributes = True


class SubmitAnswer(BaseModel):
    task_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=255)
    session_id: uuid.UUID | None = None  # ответ внутри учебной сессии (M03); None — свободная практика


class SubmitResult(BaseModel):
    is_correct: bool
    correct_answer: str
    explanation: str
    # Прогресс (W0 геймификации, app/api/v1/progress.py)
    xp_awarded: int = 0
    xp_total: int = 0
    level: int = 1
    level_up: bool = False
    mistake_id: uuid.UUID | None = None  # ошибка в журнале, если ответ неверный
    mistakes_fixed: int = 0              # сколько старых ошибок темы закрыл этот ответ


class SkillMapTopic(BaseModel):
    topic: str
    ability_score: float | None  # None = тема ещё не пройдена ни разу
    attempts_count: int
    # "not_started" | "intro" | "practice" | "confident" | "mastered" — см. app/core/progress.py
    state: str = "not_started"
    review_due: bool = False  # «требует повторения» — метка, уровень не понижается
