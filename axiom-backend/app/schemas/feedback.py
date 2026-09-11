from pydantic import BaseModel, Field


class FeedbackIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    page: str | None = Field(default=None, max_length=255)


class FeedbackOut(BaseModel):
    detail: str
