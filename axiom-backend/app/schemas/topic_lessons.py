import uuid

from pydantic import BaseModel, Field

from app.schemas.practice import PracticeLessonOut, PracticeTaskOut


class LessonStage(BaseModel):
    skill_id: str
    title: str


class LessonSummary(BaseModel):
    id: str
    number: int
    title: str
    goal: str
    minutes: int
    stages: list[LessonStage]


class CatalogueNumber(BaseModel):
    number: int
    lessons: list[LessonSummary]


class CatalogueOut(BaseModel):
    numbers: list[CatalogueNumber]


class LessonPick(LessonSummary):
    why: list[str] = []                        # почему этот урок: ошибки, проверка уровня, повторение
    state: str = "new"                         # new | done | review | mastered


class CurrentBrief(BaseModel):
    id: uuid.UUID
    lesson_id: str
    number: int
    title: str
    goal: str
    minutes: int
    step: int


class RecommendationOut(BaseModel):
    recommended: LessonPick
    alternatives: list[LessonPick]
    states: dict[str, str]
    current: CurrentBrief | None = None        # начатый урок — продолжить с места


class Position(BaseModel):
    step: int = Field(ge=0, le=60)
    index: int = Field(default=0, ge=0, le=20)           # задание внутри блока
    results: list[bool] = Field(default_factory=list, max_length=20)


class Opening(BaseModel):
    situation: str
    question: str
    answer: str
    bridge: str


class IntroSection(BaseModel):
    title: str
    text: str


class SampleSolution(BaseModel):
    statement: str
    solution: list[str]
    answer: str


class Worked(BaseModel):
    """Разобранное задание: условие с рисунком и готовое решение."""
    statement: str
    options: list[str] = []
    graph_spec: dict | None = None
    diagram: dict | None = None
    steps: list[str] = []
    answer: str = ""


class Block(BaseModel):
    level: str
    title: str
    advance_after: int
    tasks: list[PracticeTaskOut]


class Stage(BaseModel):
    skill_id: str
    title: str
    rule: PracticeLessonOut | None = None
    rule_task: Worked | None = None            # правило собрано под это задание — показываем вместе
    worked: Worked | None = None
    blocks: list[Block]


class LessonOut(BaseModel):
    id: uuid.UUID
    lesson_id: str
    number: int
    title: str
    goal: str
    minutes: int
    part2: bool
    opening: Opening
    intro: list[IntroSection]
    sample: SampleSolution | None = None
    warmup: list[PracticeTaskOut]
    stages: list[Stage]
    final: list[PracticeTaskOut]
    summary: list[str]
    mistake: str = ""
    position: Position


class StartIn(BaseModel):
    lesson_id: str = Field(min_length=1, max_length=40)


class CheckIn(BaseModel):
    task_id: str = Field(min_length=1, max_length=150)
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20_000)


class CheckOut(BaseModel):
    correct: bool
    assessment: str
    verdict: str
    first_try: bool                            # верно с первой попытки и без помощи


class HintOut(BaseModel):
    hint: str = ""
    lesson: PracticeLessonOut | None = None


class FinishOut(BaseModel):
    correct: int
    total: int
