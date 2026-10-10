"""Схемы экранов «Варианты ОГЭ» (docs/architecture/valentina-ui-migration.md, фаза 1)."""
import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.trainer import SubmitResult


class OgeTaskOut(BaseModel):
    """Без ответа и решения — их отдаём только после попытки."""
    id: uuid.UUID
    number: int
    topic: str
    subtopic: str | None
    difficulty: int
    question: str
    options: list[str] | None
    visual: dict[str, Any] | None
    answer_format: str | None = None
    context_key: str | None = None


class OgeContextOut(BaseModel):
    key: str
    topic: str | None
    subtopic: str | None
    text: str
    images: list[dict[str, Any]] | None
    table: dict[str, Any] | None


class OgeNumberOut(BaseModel):
    number: int
    title: str
    count: int


class OgeCatalogOut(BaseModel):
    numbers: list[OgeNumberOut]          # 1–19; задания 1–5 идут блоками с общим условием
    part2_available: bool = False        # часть 2 (20–25) — фаза 2


class OgeNumberTasksOut(BaseModel):
    number: int
    tasks: list[OgeTaskOut]


class OgeBlockOut(BaseModel):
    context: OgeContextOut
    tasks: list[OgeTaskOut]


class OgeVariantOut(BaseModel):
    id: uuid.UUID
    context: OgeContextOut
    tasks: list[OgeTaskOut]              # по одному на номер 1–19, по порядку
    solved: list[int]                    # номера, решённые верно
    answered: list[int]                  # номера, на которые был хоть один ответ
    total: int                           # максимум баллов за часть 1
    finished: bool


class OgeAnswerIn(BaseModel):
    task_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=255)
    variant_id: uuid.UUID | None = None


class OgeAnswerOut(SubmitResult):
    variant_solved: int | None = None    # сколько номеров варианта уже решено верно
