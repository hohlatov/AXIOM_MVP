
from __future__ import annotations
from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field



class PublicTask(BaseModel):
    diagnostic_case_id: str | None = None
    id: str
    task_number: int
    task_number_in_subtopic: int | None = None
    topic: str | None = None
    subtopic: str | None = None
    topic_id: str | None = None
    subtopic_id: str | None = None
    skill_id: str | None = None
    topic_ids: list[str] = Field(default_factory=list)
    subtopic_ids: list[str] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)
    curriculum_mapping: dict[str, Any] = Field(default_factory=dict)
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
    diagnostic_analysis: dict[str, Any] | None = None
    skill_observations: list[dict[str, Any]] = Field(default_factory=list)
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
    oge_task_number: int | None = Field(default=None, ge=6, le=25)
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


class PlacementAnswer(BaseModel):
    question_id: str = Field(min_length=1, max_length=200)
    answer: str = Field(default="", max_length=500)


class PlacementRequest(BaseModel):
    version: str | None = None
    seed: int | None = Field(default=None, ge=0, le=2**31)
    answers: list[PlacementAnswer] = Field(default_factory=list, max_length=40)
    finish: bool = False


class LessonAttempt(BaseModel):
    receipt: str = Field(min_length=1, max_length=6000)
    ts: int | None = None


class LessonOgeAttempt(BaseModel):
    number: int = Field(ge=1, le=25)
    correct: bool
    ts: int | None = None


class LessonPlacement(BaseModel):
    numbers: dict[str, str] = Field(default_factory=dict)
    geometry_risk: bool = False


class LessonCompletion(BaseModel):
    lesson_id: str = Field(min_length=1, max_length=40)
    completed_at: int
    correct: int = 0
    total: int = 0


class LessonRecommendRequest(BaseModel):
    attempts: list[LessonAttempt] = Field(default_factory=list, max_length=300)
    oge: list[LessonOgeAttempt] = Field(default_factory=list, max_length=300)
    placement: LessonPlacement | None = None
    completed: list[LessonCompletion] = Field(default_factory=list, max_length=300)


class LessonBuildRequest(BaseModel):
    lesson_id: str = Field(min_length=1, max_length=40)
    attempts: list[LessonAttempt] = Field(default_factory=list, max_length=300)


class TopicTaskRequest(BaseModel):
    skill_id: str = Field(min_length=1, max_length=100)
    difficulty: int | None = Field(default=None, ge=1, le=3)
    previous_ids: list[str] = Field(default_factory=list, max_length=300)


class AITutorSource(BaseModel):
    kind: Literal["knowledge", "textbook", "pedagogy"]
    title: str


class AITutorDiagnosis(BaseModel):
    """Распознанная ошибка ученика и текущий шаг плана карточки: платформе для подсчёта, ученику не показывается."""
    id: str
    title: str
    step: int


class AITutorResponse(BaseModel):
    answer: str
    sources: list[AITutorSource] = Field(default_factory=list)
    ai_used: bool
    visual_spec: dict[str, Any] | None = None
    diagnosis: AITutorDiagnosis | None = None


class DiagnosticAnswer(BaseModel):
    question_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(min_length=1, max_length=20)


class WrittenAnalysisContext(BaseModel):
    statement: str = Field(min_length=1, max_length=3000)
    student_solution: str = Field(default="", max_length=12000)
    final_answer: str = Field(default="", max_length=500)


class WrittenAnalysisRequest(WrittenAnalysisContext):
    task_id: str | None = Field(default=None, max_length=100)


class DiagnosticRequest(BaseModel):
    case_id: str | None = Field(default=None, max_length=80)
    analysis_context: WrittenAnalysisContext | None = None
    version: str | None = Field(default=None, max_length=80)
    answers: list[DiagnosticAnswer] = Field(default_factory=list, max_length=100)


class Task6DiagnosticAnswer(BaseModel):
    question_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(min_length=1, max_length=100)
    hint_used: bool = False


class Task6DiagnosticRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    version: str | None = Field(default=None, max_length=80)
    answers: list[Task6DiagnosticAnswer] = Field(default_factory=list, max_length=100)
    source_answer: str = Field(default="", max_length=500)
    source_solution: str = Field(default="", max_length=12000)
    source_assisted: bool = False
    analysis_token: str | None = Field(default=None, max_length=2000)
    automatic: bool = False


class Task6AnalysisRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    student_solution: str = Field(default="", max_length=12000)
    final_answer: str = Field(default="", max_length=500)
    focus_step: int | None = Field(default=None, ge=0, le=20)
    after_explanation: bool = False


class Task6BlitzAnswer(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(default="", max_length=500)


class Task6BlitzRequest(BaseModel):
    answers: list[Task6BlitzAnswer] = Field(min_length=5, max_length=5)


class BankPracticeNextRequest(BaseModel):
    dev_stage_id: str | None = Field(default=None, max_length=100)
    branch: str | None = Field(default=None, max_length=30)
    context_token: str | None = Field(default=None, max_length=6000)
    number: Literal[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25]
    difficulty: int = Field(ge=1, le=3)
    previous_ids: list[str] = Field(default_factory=list, max_length=300)
    receipts: list[str] = Field(default_factory=list, max_length=100)
    restart: bool = False


class BankPracticeCheckRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=150)
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20000)
    context_token: str | None = Field(default=None, max_length=6000)
    help_token: str | None = Field(default=None, max_length=6000)
    assisted: bool = False
    # Temporary developer shortcut for testing practice progression.
    dev_accept_correct: bool = False


class BankPracticeCoachRequest(BankPracticeCheckRequest):
    level: int = Field(default=0, ge=0, le=2)

class BankPracticeDialogueTurn(BaseModel):
    question: str = Field(min_length=1, max_length=700)
    reply: str = Field(min_length=1, max_length=800)


class BankPracticeQuestionRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=150)
    context_token: str = Field(min_length=1, max_length=6000)
    question: str = Field(min_length=1, max_length=700)
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20000)
    dialogue: list[BankPracticeDialogueTurn] = Field(default_factory=list, max_length=6)
    previous_questions: list[Annotated[str, Field(max_length=700)]] = Field(default_factory=list, max_length=3)


class AdaptiveLessonStartRequest(BaseModel):
    skill_id: str | None = Field(default=None, min_length=1, max_length=100)
    from_beginning: bool = False
    number: Annotated[int,Field(ge=6,le=25)] | None = None
    receipts: list[Annotated[str,Field(max_length=6000)]] = Field(default_factory=list,max_length=100)


class AdaptiveLessonPrepareRequest(BaseModel):
    token: str = Field(max_length=6000)
    receipts: list[Annotated[str,Field(max_length=6000)]] = Field(max_length=2)


class BankPracticeProgressRequest(BaseModel):
    number: Literal[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25] = 9
    branch: str | None = Field(default=None, max_length=30)
    receipts: list[str] = Field(default_factory=list, max_length=100)
    context_token: str | None = Field(default=None, max_length=6000)
    progress_token: str | None = Field(default=None, max_length=6000)
