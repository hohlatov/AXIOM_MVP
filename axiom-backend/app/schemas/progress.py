import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.practice import PracticeLessonOut, PracticeTaskOut
from app.schemas.trainer import TrainerTaskOut


class ProgressOut(BaseModel):
    level: int
    xp_total: int
    xp_into_level: int
    xp_for_next_level: int
    open_mistakes: int
    timezone: str
    has_answers: bool = False      # решал хоть что-то (верно или нет) — главная больше не показывает экран новичка


class ProgressSettingsIn(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)
    rhythm_goal: int | None = None  # 2 | 3 | 4 сессии в неделю; новая цель — со следующего понедельника


class MistakeOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID | None      # None — ошибка по карточке занятия «Пути» (card)
    subject: str
    topic: str
    status: str  # "open" | "reviewed" | "fixed"
    question: str
    submitted_answer: str
    created_at: datetime
    reviewed_at: datetime | None
    fixed_at: datetime | None
    # Опознанная типовая ошибка (если ответ совпал с известным неверным ответом из базы знаний)
    error_code: str | None = None
    error_title: str | None = None
    error_hint: str | None = None
    # Задания ОГЭ: номер и подтема — точнее, чем topic (в №6 это «Алгебраические выражения» и для дробей)
    oge_number: int | None = None
    subtopic: str | None = None
    # Карточка занятия «Пути»: условие с рисунком; oge_number и subtopic — её номер и навык
    card: PracticeTaskOut | None = None


class MistakeExample(BaseModel):
    question: str
    answer: str
    explanation: str


class MistakeReviewOut(BaseModel):
    mistake: MistakeOut
    correct_answer: str
    explanation: str
    analog_task: TrainerTaskOut | None  # None — в теме нет других заданий
    # Ошибка по карточке: правило навыка, разобранный пример и похожая карточка. Ответа на саму карточку её сервис
    # не отдаёт — correct_answer и explanation пустые.
    theory: PracticeLessonOut | None = None
    example: MistakeExample | None = None
    analog_card: PracticeTaskOut | None = None
    unavailable: bool = False           # сервис карточек не ответил: разбор и похожее задание — позже


class CardAnswerIn(BaseModel):
    card_id: str = Field(min_length=1, max_length=150)
    answer: str = Field(min_length=1, max_length=500)


class CardAnswerOut(BaseModel):
    is_correct: bool
    xp_awarded: int
    xp_total: int
    level: int
    level_up: bool
    mistakes_fixed: int
    verdict: str
    hint: str
    lesson: PracticeLessonOut | None
