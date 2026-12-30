import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    session_id: uuid.UUID | None = None  # None = создать новую сессию
    subject: str | None = None  # обязателен, если session_id не передан
    message: str = Field(min_length=1, max_length=2000)
    # Подтема каталога навыков, выбранная учеником (фаза 4): репетитор отвечает в её контексте (база знаний, RAG)
    subtopic_id: str | None = Field(default=None, max_length=16)


class Source(BaseModel):
    kind: str  # "knowledge" (подтема из базы знаний) | "textbook" (фрагмент учебника) | "pedagogy" (методическая карточка)
    title: str


class Diagnosis(BaseModel):
    id: str
    step: int


class ChatResponse(BaseModel):
    session_id: uuid.UUID
    answer: str
    sources: list[Source]
    visual_spec: dict[str, Any] | None = None
    ai_used: bool  # False — заглушка или демо-режим сервиса, а не настоящая модель
    diagnosis: Diagnosis | None = None  # распознанная типичная ошибка: для события AI_message, на экране не показываем


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: str
    content: str
    created_at: datetime
    sources: list[Source] | None = None
    visual_spec: dict[str, Any] | None = None
