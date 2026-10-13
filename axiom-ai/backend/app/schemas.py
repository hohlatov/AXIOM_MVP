
from __future__ import annotations
from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field



class PublicTask(BaseModel):
    id: str
    task_number: int
    task_number_in_subtopic: int | None = None
    topic: str | None = None
    subtopic: str | None = None
    difficulty: str | None = None
    context: str | None = None
    condition: str
    grading_focus: dict[str, Any] = Field(default_factory=dict)
    visualization: dict[str, Any] | None = None

class SolutionStep(BaseModel):
    id: str
    latex: str


class StudentSolution(BaseModel):
    steps: list[SolutionStep] = Field(default_factory=list)


class ShortAnswerRequest(BaseModel):
    task_id: str
    answer: str


class ShortAnswerResponse(BaseModel):
    correct: bool
    task_number: int
    attempt_feedback: str


class GradeRequest(BaseModel):
    task_id: str
    solution: StudentSolution
    graph: dict[str, Any] | None = None
    geometry: dict[str, Any] | None = None


class TaskGradeRequest(BaseModel):
    """Проверка без состояния: AXIOM присылает задание целиком (условие, критерии, эталоны) из своей БД,
    а не id из памяти этого сервиса (docs/architecture/valentina-ui-migration.md, фаза 2)."""
    task: dict[str, Any]
    solution: StudentSolution
    graph: dict[str, Any] | None = None
    geometry: dict[str, Any] | None = None


class StructuralCheck(BaseModel):
    status: Literal["ok","warning","not_applicable","correct","partial","incorrect"] = "not_applicable"
    findings: list[str] = Field(default_factory=list)
    graph_similarity: float | None = None
    family_match: bool | None = None
    branch_count_match: bool | None = None
    domain_match: bool | None = None
    key_points_match: bool | None = None
    geometry_coverage: float | None = None
    geometry_matched: list[str] = Field(default_factory=list)
    geometry_missing: list[str] = Field(default_factory=list)


class GradeResponse(BaseModel):
    score: int | None
    max_score: int
    is_preliminary: bool = True
    ai_used: bool
    verdict: str
    strengths: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    next_step: str
    structural_check: StructuralCheck


class TutorAttempt(BaseModel):
    answer: str
    correct: bool = False


class TutorRequest(BaseModel):
    task_id: str
    attempts: list[TutorAttempt] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    question: str | None = None


class TogetherMessage(BaseModel):
    role: Literal["tutor", "student"]
    text: str = Field(min_length=1, max_length=1500)


class TogetherRequest(BaseModel):
    """«Решаем вместе»: задание целиком (с эталоном) и диалог; ответ — одна реплика репетитора."""
    task: dict
    dialog: list[TogetherMessage] = Field(default_factory=list, max_length=40)


class TogetherResponse(BaseModel):
    reply: str
    step_ok: bool | None = None
    done: bool = False


class TutorTaskRequest(BaseModel):
    """Подсказка к заданию, которое приходит целиком (банк ОГЭ хранится в AXIOM): task_number, condition, topic,
    subtopic, solution, answer и при необходимости _context_block — общее условие заданий 1–5."""
    task: dict
    attempts: list[TutorAttempt] = Field(default_factory=list, max_length=30)
    questions: list[str] = Field(default_factory=list, max_length=6)
    question: str | None = Field(default=None, max_length=1000)


class TutorResponse(BaseModel):
    hint: str
    level: int
    mistakes: int
    ai_used: bool


class SkillGenerateRequest(BaseModel):
    subtopic_id: str
    skill_id: str
    difficulty: int = Field(ge=1, le=3)
    previous_statements: list[str] = Field(default_factory=list, max_length=6)
    generation_index: int = Field(default=0, ge=0)
    lesson_phase: Literal["practice", "bridge"] = "practice"
    secondary_topic: str | None = None


class SkillTheoryRequest(BaseModel):
    subtopic_id: str
    skill_id: str


class SkillCheckRequest(BaseModel):
    task_id: str
    answer: str = ""
    solution: str = ""


class SkillTaskCheckRequest(BaseModel):
    """Проверка задания навыка, которое приходит целиком: банк хранится в AXIOM (statement, answer, solution,
    answer_type, requires_solution, skill, workspace_type, graph_spec)."""
    task: dict
    answer: str = Field(default="", max_length=4000)
    solution: str = Field(default="", max_length=20000)


class AITutorMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class StudentContext(BaseModel):
    """Контекст ученика от платформы AXIOM: то, чего сервис сам знать не может.
    Все поля необязательны и ограничены по длине — это входные данные, а не доверенный текст."""
    current_topic: str | None = Field(default=None, max_length=120)
    weak_topics: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=5)
    recent_mistakes: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=5)


class AITutorRequest(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    history: list[AITutorMessage] = Field(default_factory=list, max_length=20)
    subtopic_id: str | None = None
    student_context: StudentContext | None = None


class AITutorSource(BaseModel):
    kind: Literal["knowledge", "pedagogy"]
    title: str


class AITutorResponse(BaseModel):
    answer: str
    sources: list[AITutorSource] = Field(default_factory=list)
    ai_used: bool
    visual_spec: dict[str, Any] | None = None
