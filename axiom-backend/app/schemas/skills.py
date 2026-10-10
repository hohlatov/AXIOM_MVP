"""Схемы экрана «Навыки» (docs/architecture/valentina-ui-migration.md, фаза 3)."""
import uuid
from typing import Any

from pydantic import BaseModel, Field


class SkillOut(BaseModel):
    skill_id: str
    title: str


class SubtopicOut(BaseModel):
    id: str
    title: str
    oge_number: int | None              # None — «Мост к ЕГЭ»
    skills: list[SkillOut]
    task_count: int
    difficulty_levels: dict[str, str] = {}


class TopicOut(BaseModel):
    id: str
    title: str
    subtopics: list[SubtopicOut]


class SectionOut(BaseModel):
    id: str
    title: str
    topics: list[TopicOut]


class CatalogueOut(BaseModel):
    sections: list[SectionOut]


class SkillTaskOut(BaseModel):
    """Без ответа и решения — их отдаём только после попытки."""
    id: uuid.UUID
    question: str
    topic: str
    subtopic_id: str
    subtopic: str
    skill_id: str
    skill: str
    difficulty: int
    oge_number: int | None
    answer_type: str
    requires_solution: bool
    workspace_type: str                 # short | solution | graph | geometry
    graph_spec: dict[str, Any] | None
    checked_by: str                     # "auto" — проверяем сами; "model" — модель (или самопроверка без неё)


class NextTaskOut(BaseModel):
    task: SkillTaskOut | None
    level: int                          # уровень, который подобрал алгоритм по трём последним ответам: 1, 2, 3


class SkillAnswerIn(BaseModel):
    task_id: uuid.UUID
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20_000)    # текст решения или JSON работы в редакторе


class SkillAnswerOut(BaseModel):
    assessment: str | None              # correct | partial | incorrect; None — самопроверка (модель недоступна)
    verdict: str
    errors: list[str] = Field(default_factory=list)
    explanation: str = ""
    next_step: str = ""
    correct_answer: str
    solution: str
    solution_visual: dict[str, Any] | None = None   # рисунок-ответ (координатная прямая) — только после попытки
    ai_used: bool = False
    ai_checks_left: int | None = None
    xp_awarded: int = 0
    mistake_id: uuid.UUID | None = None
    error_title: str | None = None
    error_hint: str | None = None


class TheoryExample(BaseModel):
    problem: str
    steps: list[str]
    answer: str


class TheoryOut(BaseModel):
    skill_id: str
    title: str
    meaning: str
    definitions: list[str] = Field(default_factory=list)
    rules: list[str]
    algorithm: list[str]
    common_mistakes: list[str]
    example: TheoryExample
