
from __future__ import annotations

import hmac
import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from fastapi import Request
from fastapi.responses import FileResponse

from .grader import AIGrader
from .ai_tutor import AITutorService
from .tutor import ShortTaskTutor
from .repository import TaskRepository
from .schemas import GradeRequest, GradeResponse, TaskGradeRequest, ShortAnswerRequest, ShortAnswerResponse, TutorRequest, TutorTaskRequest, TutorResponse, TogetherRequest, TogetherResponse, SkillGenerateRequest, SkillTheoryRequest, SkillCheckRequest, SkillTaskCheckRequest, AITutorRequest, AITutorResponse
from .skills import SkillsService
from .together import SolveTogether
from .structural import structural_check
from .exam import check_short_answer

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]
repo = TaskRepository(ROOT/"data"/"tasks_1-25.json")
grader = AIGrader()
tutor = ShortTaskTutor()
together = SolveTogether()
skills = SkillsService(ROOT/"data"/"kb")
ai_tutor = AITutorService(ROOT/"data"/"kb")

app = FastAPI(title="AXIOM OGE MVP API", version="1.0.0")
app.mount("/task-assets", StaticFiles(directory=ROOT/"assets"), name="task-assets")

origin = os.getenv("AXIOM_FRONTEND_ORIGIN","http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin],
    allow_credentials=False,
    allow_methods=["GET","POST"],
    allow_headers=["*"],
)

@app.middleware("http")
async def require_service_token(request: Request, call_next):
    """Межсервисная авторизация: если задан AXIOM_SERVICE_TOKEN, любой путь кроме
    /api/health требует заголовок X-Service-Token (закрыто всё, а не только /api/*,
    чтобы новые маршруты не оказались открытыми по умолчанию). Без токена (dev, HF Space) —
    открыто. Токен читается на каждый запрос, чтобы его можно было менять в тестах."""
    token = os.getenv("AXIOM_SERVICE_TOKEN")
    path = request.url.path
    if token and request.method != "OPTIONS" and path != "/api/health":
        given = request.headers.get("x-service-token", "")
        if not hmac.compare_digest(given.encode(), token.encode()):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
    return await call_next(request)


@app.get("/api/health")
def health():
    return {
        "status":"ok",
        "ai_enabled":grader.enabled,
        "skills_ai_enabled":skills.enabled,
        "pedagogy_rag_available": tutor.pedagogy.available,
        "ai_tutor_enabled": ai_tutor.enabled,
        "task_counts":{str(n):repo.count_number(n) for n in range(1,26)},
    }


@app.post("/api/ai-tutor/chat", response_model=AITutorResponse)
def ai_tutor_chat(req: AITutorRequest):
    if not ai_tutor.enabled:
        raise HTTPException(503, "Для AI-репетитора нужен OPENAI_API_KEY.")
    try:
        return ai_tutor.ask(
            message=req.message.strip(),
            history=[item.model_dump() for item in req.history],
            subtopic_id=req.subtopic_id,
            student_context=req.student_context.model_dump() if req.student_context else None,
        )
    except Exception as exc:
        raise HTTPException(502, f"AI-репетитор временно недоступен: {exc}") from exc


@app.get("/api/skills/catalogue")
def skills_catalogue():
    return skills.catalogue()


@app.post("/api/skills/generate")
def generate_skill_task(req: SkillGenerateRequest):
    if not skills.enabled:
        raise HTTPException(503, "Для генерации нужен OPENAI_API_KEY.")
    try:
        return skills.generate(req.subtopic_id, req.skill_id, req.difficulty, req.previous_statements, req.generation_index, req.lesson_phase, req.secondary_topic)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Не удалось сгенерировать задание: {exc}") from exc


@app.post("/api/skills/theory")
def skill_theory(req: SkillTheoryRequest):
    if not skills.enabled:
        raise HTTPException(503, "Для объяснения темы нужен OPENAI_API_KEY.")
    try:
        return skills.theory(req.subtopic_id, req.skill_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Не удалось подготовить теорию: {exc}") from exc


@app.post("/api/skills/check")
def check_skill_task(req: SkillCheckRequest):
    if not skills.enabled:
        raise HTTPException(503, "Для проверки нужен OPENAI_API_KEY.")
    if not req.answer.strip() and not req.solution.strip():
        raise HTTPException(422, "Введите ответ или решение.")
    try:
        return skills.check(req.task_id, req.answer, req.solution)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Не удалось проверить решение: {exc}") from exc


@app.post("/api/skills/check/task")
def check_skill_task_stateless(req: SkillTaskCheckRequest):
    """То же, что /api/skills/check, но задание приходит в запросе: AXIOM хранит банк у себя."""
    if not skills.enabled:
        raise HTTPException(503, "Для проверки нужен OPENAI_API_KEY.")
    if not req.answer.strip() and not req.solution.strip():
        raise HTTPException(422, "Введите ответ или решение.")
    if not str(req.task.get("statement") or "").strip():
        raise HTTPException(422, "В задании нет условия.")
    try:
        return skills.check_task(req.task, req.answer, req.solution)
    except Exception as exc:
        raise HTTPException(502, f"Не удалось проверить решение: {exc}") from exc


@app.get("/api/tasks/{number}/random")
def legacy_random_task(number: int):
    if number not in range(20,26):
        raise HTTPException(400,"Этот совместимый endpoint поддерживает только 20–25.")
    try:
        return repo.random_public(number)
    except KeyError:
        raise HTTPException(404,"Задания этого номера не найдены.")


@app.get("/api/review/{number}")
def review_variants(number: int):
    if number not in range(6, 26):
        raise HTTPException(400, "Режим проверки вариантов поддерживает задания 6–25.")
    tasks = repo.review_variants(number)
    if not tasks:
        raise HTTPException(404, "Варианты этого номера не найдены.")
    return {"task_number": number, "count": len(tasks), "tasks": tasks}

@app.post("/api/exam/new")
def new_exam():
    return repo.create_exam()

@app.post("/api/answer", response_model=ShortAnswerResponse)
def answer(req: ShortAnswerRequest):
    task = repo.get_private(req.task_id)
    if not task:
        raise HTTPException(404,"Неизвестный task_id.")
    n = int(task.get("task_number",0))
    if not 1 <= n <= 19:
        raise HTTPException(400,"Для 20–25 используется развёрнутая проверка.")
    correct = check_short_answer(req.answer, task.get("answer"))
    # Multiple-choice tasks store the semantic option text as the answer, while
    # pupils naturally enter the option number (for example, "1" in task 11).
    # Accept both forms without changing the task bank.
    raw_student = str(req.answer).strip()
    options = task.get("options") or []
    if not correct and raw_student.isdigit() and options:
        option_index = int(raw_student) - 1
        if 0 <= option_index < len(options):
            correct = check_short_answer(options[option_index], task.get("answer"))
    return ShortAnswerResponse(
        correct=correct,
        task_number=n,
        attempt_feedback="Верно." if correct else "Пока неверно. Попробуйте ещё раз или воспользуйтесь подсказкой."
    )


@app.post("/api/tutor", response_model=TutorResponse)
def tutor_help(req: TutorRequest):
    task=repo.get_private(req.task_id)
    if not task:
        raise HTTPException(404,"Неизвестный task_id.")
    n=int(task.get("task_number",0))
    if not 1<=n<=19:
        raise HTTPException(400,"AI-подсказки этого endpoint предназначены для 1–19.")
    return tutor.help(
        task=task,
        attempts=[x.model_dump() for x in req.attempts],
        questions=req.questions,
        question=req.question,
    )


@app.post("/api/tutor/together", response_model=TogetherResponse)
def tutor_together(req: TogetherRequest):
    """«Решаем вместе» (черновик AXIOM на ревью Валентины): одна реплика пошагового разбора задания 1–19."""
    n = int(req.task.get("task_number") or 0)
    if not 1 <= n <= 19:
        raise HTTPException(400, "Пошаговый разбор — для заданий 1–19.")
    if not str(req.task.get("condition") or "").strip():
        raise HTTPException(422, "В задании нет условия.")
    if not together.enabled:
        raise HTTPException(503, "Для разбора нужен ключ модели.")
    try:
        return together.turn(req.task, [m.model_dump() for m in req.dialog])
    except Exception as exc:
        raise HTTPException(502, f"Разбор временно недоступен: {exc}") from exc


@app.post("/api/tutor/task", response_model=TutorResponse)
def tutor_help_task(req: TutorTaskRequest):
    """То же, что /api/tutor, но задание приходит в запросе: AXIOM хранит банк у себя и id этого сервиса не знает."""
    n = int(req.task.get("task_number") or 0)
    if not 1 <= n <= 19:
        raise HTTPException(400, "AI-подсказки этого endpoint предназначены для 1–19.")
    if not str(req.task.get("condition") or "").strip():
        raise HTTPException(422, "В задании нет условия.")
    return tutor.help(task=req.task, attempts=[x.model_dump() for x in req.attempts],
                      questions=[q[:500] for q in req.questions], question=req.question)

def _grade_task(task: dict, req: GradeRequest | TaskGradeRequest) -> GradeResponse:
    n = int(task.get("task_number",0))
    if n < 20:
        raise HTTPException(400,"Для 1–19 используется /api/answer.")
    has_steps = any(s.latex.strip() for s in req.solution.steps)
    if not has_steps and not req.graph and not req.geometry:
        raise HTTPException(422,"Сначала запишите решение или построение.")
    structural = structural_check(task, req.graph, req.geometry)
    return grader.grade(
        task=task,
        solution=req.solution.model_dump(),
        graph=req.graph,
        geometry=req.geometry,
        structural=structural,
    )


@app.post("/api/grade", response_model=GradeResponse)
def grade(req: GradeRequest):
    task = repo.get_private(req.task_id)
    if not task:
        raise HTTPException(404,"Неизвестный task_id.")
    return _grade_task(task, req)


@app.post("/api/grade/task", response_model=GradeResponse)
def grade_task(req: TaskGradeRequest):
    """То же, что /api/grade, но задание приходит в запросе: AXIOM хранит банк у себя, id этого сервиса не знает."""
    return _grade_task(req.task, req)


# --- Production React frontend ---
DIST_DIR = ROOT / "frontend_dist"

if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def frontend_root():
        return FileResponse(DIST_DIR / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend_spa(full_path: str):
        # API and assets have explicit routes above; this is only SPA fallback.
        target = DIST_DIR / full_path
        if target.is_file():
            return FileResponse(target)
        return FileResponse(DIST_DIR / "index.html")
