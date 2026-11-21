"""Схемы «Пути ученика»: ступени, цель, входная диагностика, занятие."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.practice import PracticeLessonOut, PracticeTaskOut
from app.schemas.session import RhythmOut
from app.schemas.trainer import TrainerTaskOut

# --- Цель -----------------------------------------------------------------------


class GoalIn(BaseModel):
    target_grade: int | None = Field(default=None, ge=3, le=5)   # None — «пока не знаю»
    rhythm_goal: int | None = Field(default=None, ge=2, le=4)
    study_days: list[int] = Field(default_factory=list)            # 0 — понедельник … 6 — воскресенье
    skipped: bool = False


class GoalOut(BaseModel):
    goal_set: bool
    target_grade: int | None
    rhythm_goal: int
    study_days: list[int]
    exam_hint: str


# --- Путь -----------------------------------------------------------------------


class PathStepOut(BaseModel):
    topic: str
    order: int
    minutes: int
    blurb: str
    status: str                  # locked | available | in_progress | mastered | review_due
    reason: str
    missing_prereqs: list[str]
    placement: str | None        # strong | medium | weak | None
    active_lesson_id: uuid.UUID | None


class PlacementBrief(BaseModel):
    state: str                   # none | in_progress | done
    answered: int
    total: int


class PathOut(BaseModel):
    subject: str
    steps: list[PathStepOut]
    recommended_topic: str | None
    placement: PlacementBrief
    exam_hint: str


# --- Входная диагностика ------------------------------------------------------


class AnswerIn(BaseModel):
    task_id: uuid.UUID
    answer: str | None = Field(default=None, max_length=255)   # None — «не знаю»
    retry: bool = False                                         # «Ещё раз» после ошибки в тренировке


class LessonAnswerIn(BaseModel):
    """Ответ в занятии: задание нашего банка (task_id) или карточка её банка (card_id) — ровно одно."""
    task_id: uuid.UUID | None = None
    card_id: str | None = Field(default=None, min_length=1, max_length=150)
    answer: str | None = Field(default=None, max_length=255)   # None — «не знаю»
    retry: bool = False

    @model_validator(mode="after")
    def one_task(self):
        if (self.task_id is None) == (self.card_id is None):
            raise ValueError("Нужен task_id или card_id")
        return self


class PlacementStepOut(BaseModel):
    id: uuid.UUID
    task: TrainerTaskOut | None
    answered: int
    total: int
    remaining_minutes: int
    comment: str | None          # реплика каждые 5 ответов
    done: bool


class PlacementResultOut(BaseModel):
    id: uuid.UUID
    scores: dict[str, int]       # тема → 0..2
    strong: list[str]
    growth: list[str]
    comment: str
    xp_awarded: int


# --- Занятие --------------------------------------------------------------------


class StageProgress(BaseModel):
    done: int
    target: int


class LessonProgress(BaseModel):
    check: StageProgress
    training: StageProgress
    block: int                   # номер текущего блока тренировки, с 1
    blocks: int
    control: StageProgress
    review: StageProgress
    active_seconds: int


class WorkedExample(BaseModel):
    question: str
    answer: str
    explanation: str


class BranchOut(BaseModel):
    kind: str                    # zero | gap | strong
    score: int
    total: int
    comment: str
    example: WorkedExample | None
    actions: list[str]
    theory: PracticeLessonOut | None = None   # занятие по её карточкам: правило и шаги навыка


class BlockBreakOut(BaseModel):
    block: int
    correct: int
    total: int
    blocks_left: int
    suggest_finish: bool


class StuckOut(BaseModel):
    can_explain_again: bool
    example: WorkedExample | None
    prereq: str | None
    theory: PracticeLessonOut | None = None


class LessonStepOut(BaseModel):
    id: uuid.UUID
    topic: str
    mode: str                    # lesson | review
    phase: str                   # check | branch | training | block_break | stuck | control | review | done
    task: TrainerTaskOut | None
    card: PracticeTaskOut | None = None       # задание из её банка (занятие по карточкам) — вместо task
    skill: str | None = None                  # навык — цель урока по карточкам
    progress: LessonProgress
    branch: BranchOut | None = None
    block_break: BlockBreakOut | None = None
    stuck: StuckOut | None = None
    outcome: str | None = None


class LessonStartIn(BaseModel):
    topic: str = Field(min_length=1, max_length=128)
    mode: str = Field(default="lesson", pattern="^(lesson|review)$")


class LessonActionIn(BaseModel):
    # skip_check | intro_done | explain_again | start_training | confirm | train | continue | postpone | keep_going
    action: str = Field(pattern="^(skip_check|intro_done|explain_again|start_training|confirm|train|continue|postpone|keep_going)$")


class LessonAnswerOut(BaseModel):
    is_correct: bool | None      # None — в чеке и диагностике верность не показываем
    correct_answer: str | None
    explanation: str | None
    xp_awarded: int
    xp_total: int
    level: int
    level_up: bool
    mistake_id: uuid.UUID | None
    mistakes_fixed: int
    # Опознанная типовая ошибка; в чеке (разведке) не показываем, как и верность ответа
    error_code: str | None = None
    error_title: str | None = None
    error_hint: str | None = None
    # занятие по её карточкам: что не так (это и есть «верно/неверно») и разбор по шагам
    verdict: str | None = None
    hint: str | None = None
    lesson: PracticeLessonOut | None = None


class LessonBrief(BaseModel):
    id: uuid.UUID
    topic: str
    mode: str
    phase: str
    started_at: datetime


class LessonSummaryOut(BaseModel):
    id: uuid.UUID
    topic: str
    mode: str
    outcome: str                 # passed | control_failed | partial | stuck | abandoned | review_ok | review_weak
    status_before: str
    status_after: str
    tasks_answered: int
    correct_answers: int
    xp_earned: int
    active_minutes: int
    counted: bool
    not_counted_reason: str | None
    mistakes_opened: int
    mistakes_fixed: int
    level: int
    level_up: bool
    postpone_to: str | None
    next_topic: str | None
    rhythm: RhythmOut
