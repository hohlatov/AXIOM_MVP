import json
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Категории «Сообщить об ошибке»: задание (проверка, условие, рисунок) и ответ ассистента/репетитора.
FeedbackCategory = Literal["wrong_check", "unclear", "broken_image", "ai_wrong", "ai_unclear", "other"]
CONTEXT_MAX_CHARS = 3000


class FeedbackIn(BaseModel):
    message: str = Field(default="", max_length=4000)
    page: str | None = Field(default=None, max_length=255)
    category: FeedbackCategory | None = None
    task_id: uuid.UUID | None = None
    # Короткий контекст от клиента: ответ ученика, фрагмент вопроса и ответа ассистента. Только строки и небольшой.
    context: dict[str, str] | None = None

    @field_validator("context")
    @classmethod
    def context_is_small(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if v is None:
            return v
        if len(v) > 6 or len(json.dumps(v, ensure_ascii=False)) > CONTEXT_MAX_CHARS:
            raise ValueError("Слишком большой контекст сообщения")
        return v

    @model_validator(mode="after")
    def message_or_category(self) -> "FeedbackIn":
        self.message = self.message.strip()
        if not self.message and not self.category:
            raise ValueError("Опишите проблему или выберите, что не так")
        return self


class FeedbackOut(BaseModel):
    detail: str


class FeedbackTask(BaseModel):
    """Задание, к которому относится сообщение, — сервер подставляет сам: клиенту не нужно его пересылать."""
    source: str
    topic: str
    oge_number: int | None
    question: str
    correct_answer: str


class FeedbackItem(BaseModel):
    id: uuid.UUID
    task_id: str | None = None   # ссылка «Открыть задание» в контенте
    created_at: datetime
    page: str | None
    category: str | None
    message: str
    context: dict | None
    status: str
    task: FeedbackTask | None = None


class FeedbackStatusIn(BaseModel):
    status: Literal["new", "done"]
