from pydantic import BaseModel, Field


class PracticeBranchOut(BaseModel):
    id: str
    title: str
    stages: int | None = None


class PracticeNumberOut(BaseModel):
    number: int
    levels: list[int]
    branches: list[PracticeBranchOut]


class PracticeCatalogueOut(BaseModel):
    numbers: list[PracticeNumberOut]


class PracticeStageOut(BaseModel):
    id: str
    title: str
    fraction: float
    completed: bool
    current: bool


class PracticeTaskOut(BaseModel):
    id: str
    statement: str
    skill: str = ""
    topic: str = ""
    difficulty: int
    answer_type: str = "text"
    workspace_type: str = "short"
    requires_solution: bool = False
    graph_spec: dict | None = None
    diagram: dict | None = None
    reason: str = ""
    options: list[str] = []                    # №11: варианты, в ответ — номер варианта
    unit_help: str = ""                        # как записать ответ: «без единиц», «знак < или >»
    option_graphs: list[dict] = []             # №13: варианты-рисунки, в ответ — номер рисунка
    practice_context: dict | None = None       # №1–5: общее условие — текст, картинка, таблица


class PracticeProgressOut(BaseModel):
    number: int
    branch: str
    title: str
    stages: list[PracticeStageOut]
    percent: int
    completed_stages: int
    current_stage: int
    remedial: bool
    task: PracticeTaskOut | None = None        # начатое и ещё не решённое задание — продолжить с него


class PracticeLessonStep(BaseModel):
    action: str
    detail: str = ""
    items: list[str] = []


class PracticeLessonOut(BaseModel):
    title: str = ""
    steps: list[PracticeLessonStep] = []
    rule: str = ""
    example: list[str | dict] = []             # строка или пример столбиком: {top, operator, bottom, result}
    example_label: str = ""
    intro: str = ""
    formula: str = ""
    important: str = ""
    example_graph_spec: dict | None = None


class PracticeNextIn(BaseModel):
    branch: str = Field(default="", max_length=30)
    difficulty: int = Field(default=1, ge=1, le=3)
    restart: bool = False                      # сменил сложность: остаться на том же навыке


class PracticeAnswerIn(BaseModel):
    branch: str = Field(default="", max_length=30)
    task_id: str = Field(min_length=1, max_length=150)   # что видел ученик: ответ на старое задание не засчитываем
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20_000)   # часть 2: ход решения текстом или работа из редактора (JSON)


class PracticeCheckOut(BaseModel):
    correct: bool
    assessment: str
    verdict: str
    hint: str = ""
    lesson: PracticeLessonOut | None = None
    progress: PracticeProgressOut


class PracticeHintIn(BaseModel):
    branch: str = Field(default="", max_length=30)
    task_id: str = Field(min_length=1, max_length=150)
    answer: str = Field(default="", max_length=500)


class PracticeTurn(BaseModel):
    question: str = Field(max_length=700)
    reply: str = Field(max_length=3000)


class PracticeAskIn(BaseModel):
    """«Спросить ИИ» о задании: вопрос, что уже написано, и прошлые реплики по этому заданию."""
    branch: str = Field(default="", max_length=30)
    task_id: str = Field(min_length=1, max_length=150)
    question: str = Field(min_length=1, max_length=700)
    answer: str = Field(default="", max_length=500)
    solution: str = Field(default="", max_length=20_000)
    dialogue: list[PracticeTurn] = Field(default_factory=list, max_length=6)


class PracticeAskOut(BaseModel):
    reply: str


class PracticeHintOut(BaseModel):
    hint: str = ""
    lesson: PracticeLessonOut | None = None


class BlitzTaskOut(BaseModel):
    id: str
    statement: str


class BlitzTasksOut(BaseModel):
    tasks: list[BlitzTaskOut]


class BlitzAnswer(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(default="", max_length=500)       # пусто — «Не знаю, пропустить»


class BlitzIn(BaseModel):
    answers: list[BlitzAnswer] = Field(min_length=1, max_length=5)


class BlitzResultOut(BaseModel):
    task_id: str
    statement: str
    answer: str
    correct: bool
    skipped: bool


class BlitzGroupOut(BaseModel):
    branch: str
    title: str
    correct: int
    total: int


class BlitzOut(BaseModel):
    correct: int
    total: int
    results: list[BlitzResultOut]
    groups: list[BlitzGroupOut]
    recommended: str                                      # ветка, с которой начать
