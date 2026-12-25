"""Схемы экранов «Варианты ОГЭ» (docs/architecture/valentina-ui-migration.md, фаза 1)."""
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.oge_variant import NoPoint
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
    criteria: dict[str, Any] | None = None   # часть 2: критерии на 0/1/2 балла (на ОГЭ они открыты)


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
    numbers: list[OgeNumberOut]          # 1–25; задания 1–5 идут блоками с общим условием
    part2_available: bool = False        # в банке есть задания 20–25


class OgeNumberTasksOut(BaseModel):
    number: int
    tasks: list[OgeTaskOut]


class OgeBlockOut(BaseModel):
    context: OgeContextOut
    tasks: list[OgeTaskOut]


class OgeVariantOut(BaseModel):
    id: uuid.UUID
    context: OgeContextOut
    tasks: list[OgeTaskOut]              # по одному на номер, по порядку (1–25; у вариантов до 10.10 — 1–19)
    solved: list[int]                    # номера, решённые полностью (часть 2 — на максимальный балл)
    answered: list[int]                  # номера, на которые был хоть один ответ
    total: int                           # число заданий в варианте
    points: int = 0                      # баллы: часть 1 — по 1, часть 2 — лучшая оценка проверки
    max_points: int = 0                  # максимум баллов (на ОГЭ — 31)
    part2: dict[str, int | None] = {}    # номер 20–25 → лучший балл (None — решение без оценки)
    no_point: dict[str, NoPoint] = {}    # номер → почему новый ответ балла уже не даст (app/core/oge_variant.py)
    finished: bool


class OgeReviewItem(BaseModel):
    """Задание завершённого варианта с тем, что ответил ученик, и разбором."""
    task: OgeTaskOut
    status: Literal["correct", "wrong", "skipped", "partial", "ungraded"]   # partial/ungraded — только часть 2
    your_answer: str | None = None       # часть 1; развёрнутое решение открывается в редакторе задания
    correct_answer: str
    explanation: str                     # часть 2: образец решения
    error_title: str | None = None       # типовая ошибка, если неверный ответ распознан
    error_hint: str | None = None
    score: int | None = None
    max_score: int
    no_point: NoPoint | None = None      # балл не засчитан: решение открыто раньше или неверен первый выбор
    retryable: bool = True               # False — задание сняли с выдачи после варианта: показываем, но не даём решать


class OgeReviewOut(BaseModel):
    id: uuid.UUID
    context: OgeContextOut
    items: list[OgeReviewItem]


class OgeAnswerIn(BaseModel):
    task_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=255)
    variant_id: uuid.UUID | None = None


class OgeAnswerOut(SubmitResult):
    variant_solved: int | None = None    # сколько номеров варианта уже решено верно
    # Только для ответа в варианте. Пока решение не открыто, correct_answer и explanation пустые
    counted: bool | None = None          # балл за номер засчитан (этим ответом или раньше)
    no_point: NoPoint | None = None
    solution_hidden: bool = False        # решение отдаст POST /oge/variants/{id}/solution


class OgeSolutionIn(BaseModel):
    number: int = Field(ge=1, le=25)


class OgeSolutionOut(BaseModel):
    correct_answer: str
    explanation: str                     # часть 2: образец решения
    no_point: NoPoint | None = None


class OgeHintIn(BaseModel):
    task_id: uuid.UUID
    question: str | None = Field(default=None, max_length=1000)          # вопрос ученика к заданию (необязателен)
    questions: list[str] = Field(default_factory=list, max_length=6)     # прежние вопросы в этом задании


class OgeHintOut(BaseModel):
    hint: str
    level: int                           # 1–4: направление → шаг → разбор первого шага → полный разбор
    mistakes: int
    ai_used: bool


class TogetherMessage(BaseModel):
    role: Literal["tutor", "student"]
    text: str = Field(min_length=1, max_length=1000)


class OgeTogetherIn(BaseModel):
    task_id: uuid.UUID
    dialog: list[TogetherMessage] = Field(default_factory=list, max_length=30)


class OgeTogetherOut(BaseModel):
    reply: str
    step_ok: bool | None = None          # оценка последнего шага ученика (None — оценивать нечего)
    done: bool = False                   # ученик дошёл до ответа — пусть впишет его в поле
    ai_used: bool = False


class SolutionStep(BaseModel):
    id: str = Field(max_length=32)
    latex: str = Field(max_length=4000)


class OgeWork(BaseModel):
    """Развёрнутое решение: шаги (LaTeX/текст), график №22, построение №23–25 — как в редакторах Валентины."""
    steps: list[SolutionStep] = Field(default_factory=list, max_length=40)
    graph: dict[str, Any] | None = None
    geometry: dict[str, Any] | None = None


class OgeGradeIn(BaseModel):
    task_id: uuid.UUID
    work: OgeWork
    variant_id: uuid.UUID | None = None


class OgeStructural(BaseModel):
    status: str = "not_applicable"
    findings: list[str] = Field(default_factory=list)


class OgeGradeOut(BaseModel):
    score: int | None                    # None — оценки нет (модель недоступна): только структурная проверка и самопроверка
    max_score: int
    ai_used: bool
    verdict: str
    strengths: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    next_step: str = ""
    structural: OgeStructural
    reference_solution: str | None = None   # образец — после первой проверки, для самопроверки по критериям
    solution_hidden: bool = False        # задание идущего варианта: образец отдаст POST /oge/variants/{id}/solution
    xp_awarded: int = 0                  # только за полный балл; в журнал ошибок 20–25 не попадают
    variant_points: int | None = None
    variant_score: int | None = None     # балл, засчитанный за номер в варианте (score после открытого образца не в счёт)
    no_point: NoPoint | None = None
    ai_checks_left: int | None = None    # сколько автопроверок осталось сегодня (None — модель не используется)


class OgeSubmissionOut(BaseModel):
    work: OgeWork
    result: OgeGradeOut
