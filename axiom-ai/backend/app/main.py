
from __future__ import annotations

import hmac
import logging
import os
import time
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
from .knowledge_graph import KnowledgeGraph
from .practice_graph import all_practice_graphs
from .structural import structural_check
from .diagnostics import DiagnosticPilot
from .task6_diagnostics import Task6Diagnostics
from .schemas import Task6DiagnosticRequest, Task6AnalysisRequest, Task6BlitzRequest
from .task6_analysis import Task6SolutionAnalyzer
from .schemas import DiagnosticRequest, WrittenAnalysisRequest
from .written_analysis import analyze_solution, analyze_for_task
from .bank_practice import BankPractice
from .placement import PlacementDiagnostic
from .lessons import LessonCatalog
from .schemas import LessonRecommendRequest, LessonBuildRequest, TopicTaskRequest
from .schemas import PlacementRequest
from . import adaptive_lesson
from .lesson_topic_theory import compose_intro
from .schemas import AdaptiveLessonStartRequest, AdaptiveLessonPrepareRequest
from .schemas import BankPracticeNextRequest, BankPracticeCheckRequest, BankPracticeCoachRequest, BankPracticeProgressRequest, BankPracticeQuestionRequest
from .practice_progress import progress as practice_progress
from .exam import check_short_answer, check_task_answer

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]
repo = TaskRepository(ROOT/"data"/"tasks_1-25.json")
grader = AIGrader()
tutor = ShortTaskTutor()
together = SolveTogether()
skills = SkillsService(ROOT/"data"/"kb")
ai_tutor = AITutorService(ROOT/"data"/"kb")

diagnostics = DiagnosticPilot()
task6_diagnostics = Task6Diagnostics()
task6_analyzer = Task6SolutionAnalyzer(task6_diagnostics, repo.raw)
bank_practice = BankPractice(skills)
placement = PlacementDiagnostic(repo.raw, bank_practice)
lesson_catalog = LessonCatalog(bank_practice)
knowledge_graph = KnowledgeGraph(skills._topics, repo.raw, all_practice_graphs(bank_practice.cards, bank_practice.policy))

app = FastAPI(title="AXIOM OGE MVP API", version="1.0.0")
app.mount("/task-assets", StaticFiles(directory=ROOT/"assets"), name="task-assets")


@app.on_event("startup")
def start_diagnosis_worker():
    if ai_tutor.enabled:
        ai_tutor.diagnosis.start()


@app.on_event("shutdown")
def stop_diagnosis_worker():
    ai_tutor.diagnosis.stop()


@app.on_event("startup")
def warm_up_pedagogy_search():
    """Модель эмбеддингов грузится при первом поиске: на сервере это 11 с + 4 с на первый поиск (замер 02.11), и первый
    вопрос ассистенту не укладывался в тайм-аут backend. Грузим при старте — сервис начинает принимать запросы чуть
    позже, зато первый ученик не ждёт. AXIOM_WARMUP=0 отключает (тесты событие startup не вызывают)."""
    if os.getenv("AXIOM_WARMUP", "1") == "0" or not ai_tutor.enabled:
        return
    log = logging.getLogger("uvicorn.error")
    started = time.monotonic()
    try:
        ai_tutor.pedagogy.search("разогрев поиска", top_k=1)
        log.info("pedagogy search warmed up in %.1f s", time.monotonic() - started)
    except Exception as exc:  # прогрев не должен мешать сервису стартовать
        log.warning("pedagogy search warm-up skipped: %s", exc)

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


@app.get("/api/lessons")
def lessons_catalogue():
    return lesson_catalog.catalogue()


@app.post("/api/lessons/recommend")
def lessons_recommend(req: LessonRecommendRequest):
    return lesson_catalog.recommend(
        [a.model_dump() for a in req.attempts], [o.model_dump() for o in req.oge],
        req.placement.model_dump() if req.placement else None, [c.model_dump() for c in req.completed])


@app.post("/api/lessons/build")
def lessons_build(req: LessonBuildRequest):
    try:
        return lesson_catalog.build(req.lesson_id, [a.model_dump() for a in req.attempts])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/topics")
def topics_catalogue():
    return lesson_catalog.topics()


@app.post("/api/topics/next")
def topics_next(req: TopicTaskRequest):
    try:
        return lesson_catalog.topic_task(req.skill_id, req.difficulty, req.previous_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/placement")
def placement_catalogue():
    return placement.catalogue()


@app.post("/api/placement/next")
def placement_next(req: PlacementRequest):
    try:
        return placement.run([a.model_dump() for a in req.answers], seed=req.seed, version=req.version, finish=req.finish)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/diagnostics/pilot")
def diagnostic_catalogue():
    return diagnostics.catalogue()


@app.post("/api/diagnostics/pilot/next")
def diagnostic_next(req: DiagnosticRequest):
    try:
        return diagnostics.run([answer.model_dump() for answer in req.answers], req.version, req.analysis_context.model_dump() if req.analysis_context else None, req.case_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/diagnostics/task6")
def task6_catalogue():
    return {**task6_diagnostics.catalogue(), "analysis_enabled": task6_analyzer.enabled}


@app.get("/api/diagnostics/task6/{task_id}/steps")
def task6_step_lessons(task_id: str):
    try:
        return task6_diagnostics.step_lessons(task_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/diagnostics/task6/blitz")
def task6_blitz(req: Task6BlitzRequest):
    expected_ids = list(task6_diagnostics.profiles)
    if [a.task_id for a in req.answers] != expected_ids:
        raise HTTPException(422, "Заверши все задания блица по порядку.")
    # Reload the fixed bank independently of the in-memory exam cache.
    bank = {t['id']: t for t in repo.review_variants(6)}
    results = [{'task_id': a.task_id, 'answer': a.answer,
                'correct': bool(a.answer.strip()) and check_short_answer(a.answer, repo.get_private(a.task_id).get('answer')),
                'skipped': not bool(a.answer.strip())}
               for a in req.answers if a.task_id in bank]
    correct = sum(r['correct'] for r in results)
    return {'results': results, 'correct': correct, 'incorrect': sum(not r['correct'] and not r['skipped'] for r in results),
            'skipped': sum(r['skipped'] for r in results),
            'total': len(results), 'mastery_claim': False}


@app.post("/api/diagnostics/task6/next")
def task6_next(req: Task6DiagnosticRequest):
    try:
        seed = task6_analyzer.verify(req.analysis_token, req.task_id, req.source_solution, req.source_answer) if req.analysis_token else None
        return task6_diagnostics.run(req.task_id, [a.model_dump() for a in req.answers],
                                     req.version, req.source_answer, req.source_solution, req.source_assisted, seed, req.automatic)
    except (ValueError, ZeroDivisionError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/diagnostics/task6/help/start")
def task6_help_start(req: Task6AnalysisRequest):
    try:
        if req.task_id not in task6_diagnostics.profiles:
            raise ValueError("Для этого задания помощь пока не подготовлена.")
        result = task6_analyzer.analyze(req.task_id, req.student_solution, req.final_answer) if req.student_solution.strip() and req.focus_step is None else {}
        token = result.get("analysis_token")
        if req.focus_step is not None:
            method = task6_diagnostics.profiles[req.task_id]['methods'][0]
            if req.focus_step >= len(method['steps']):
                raise ValueError("Такого шага нет в этом задании.")
            token = task6_analyzer._sign({'task_id': req.task_id,
                'source_hash': task6_analyzer._source_hash(req.student_solution, req.final_answer),
                'version': task6_diagnostics.data['version'], 'method_id': method['id'],
                'step_index': req.focus_step, 'explicit_focus': True, 'after_explanation': req.after_explanation})
        if not token:
            method = task6_diagnostics.profiles[req.task_id]['methods'][0]
            token = task6_analyzer._sign({'task_id': req.task_id,
                'source_hash': task6_analyzer._source_hash(req.student_solution, req.final_answer),
                'version': task6_diagnostics.data['version'], 'method_id': method['id'], 'step_index': 0})
        seed = task6_analyzer.verify(token, req.task_id, req.student_solution, req.final_answer)
        view = task6_diagnostics.run(req.task_id, [], source_answer=req.final_answer,
            source_solution=req.student_solution, analysis_seed=seed, automatic=True)
        return {**view, 'analysis_token': token}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/diagnostics/task6/analyze")
def task6_analyze(req: Task6AnalysisRequest):
    try:
        return task6_analyzer.analyze(req.task_id, req.student_solution, req.final_answer)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/diagnostics/analyze-solution")
def analyze_written_solution(req: WrittenAnalysisRequest):
    statement = req.statement
    if req.task_id:
        task = repo.get_private(req.task_id) or skills._generated.get(req.task_id)
        if not task:
            raise HTTPException(404, "Исходное задание не найдено.")
        statement = task.get("condition") or task.get("statement") or statement
    return analyze_solution(statement, req.student_solution, req.final_answer)


@app.get("/api/practice/lesson/topics")
def adaptive_lesson_topics():
    return adaptive_lesson.lesson_topics(bank_practice)


@app.post("/api/practice/lesson/start")
def start_adaptive_lesson(req: AdaptiveLessonStartRequest):
    try:
        lesson = adaptive_lesson.start(bank_practice,req.number,req.receipts,req.from_beginning,req.skill_id)
        if req.from_beginning:
            compose_intro(skills, lesson)
        return lesson
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@app.post("/api/practice/lesson/prepare")
def prepare_adaptive_lesson(req: AdaptiveLessonPrepareRequest):
    try:
        return adaptive_lesson.prepare(bank_practice,req.token,req.receipts)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


# Шаги урока для занятия AXIOM: цель, карточка навыка нужного уровня, разбор (наш модуль lesson_api.py)
from .lesson_api import make_router as lesson_steps_router
app.include_router(lesson_steps_router(bank_practice, lesson_catalog))
from .placement_api import make_router as placement_steps_router
app.include_router(placement_steps_router(placement))


@app.get("/api/practice/bank/catalogue")
def bank_practice_catalogue():
    return bank_practice.catalogue()


@app.post("/api/practice/bank/progress")
def bank_practice_progress(req: BankPracticeProgressRequest):
    try:
        return practice_progress(bank_practice,req.branch,req.receipts,req.context_token,req.progress_token,req.number)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@app.post("/api/practice/bank/next")
def bank_practice_next(req: BankPracticeNextRequest):
    try:
        return bank_practice.next(req.number, req.difficulty, req.previous_ids, req.receipts, req.restart, req.context_token, req.branch, req.dev_stage_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/practice/bank/check")
def bank_practice_check(req: BankPracticeCheckRequest):
    if not req.dev_accept_correct and not req.answer.strip() and not req.solution.strip():
        raise HTTPException(422, "Запиши ответ или решение.")
    try:
        return bank_practice.check(req.task_id, req.answer, req.solution, req.context_token, req.help_token, req.assisted, req.dev_accept_correct)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/practice/bank/hint")
def bank_practice_hint(req: BankPracticeCoachRequest):
    try:
        return bank_practice.hint(req.task_id, req.answer, req.solution, req.level)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/practice/bank/ask")
def bank_practice_ask(req: BankPracticeQuestionRequest):
    try:
        return bank_practice.ask(req.task_id, req.context_token, req.question, req.answer, req.solution, req.previous_questions, [turn.model_dump() for turn in req.dialogue])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/skills/catalogue")
def skills_catalogue():
    return skills.catalogue()


@app.post("/api/skills/generate")
def generate_skill_task(req: SkillGenerateRequest):
    if not skills.enabled:
        raise HTTPException(503, "Для генерации нужен OPENAI_API_KEY.")
    try:
        return skills.generate(req.subtopic_id, req.skill_id, req.difficulty, req.previous_statements, req.generation_index, req.lesson_phase, req.secondary_topic, req.oge_task_number)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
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
        result = skills.check(req.task_id, req.answer, req.solution)
        analysis = analyze_for_task(skills._generated[req.task_id], req.solution, req.answer)
        if analysis:
            result["diagnostic_analysis"] = analysis
            result["skill_observations"] = analysis["skill_observations"]
        return result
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
    correct = check_task_answer(task, req.answer)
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
    result = grader.grade(
        task=task,
        solution=req.solution.model_dump(),
        graph=req.graph,
        geometry=req.geometry,
        structural=structural,
    )
    analysis = analyze_for_task(task, req.solution.model_dump())
    if analysis:
        result.diagnostic_analysis = analysis
        result.skill_observations = analysis["skill_observations"]
    return result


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

    def frontend_index_response() -> FileResponse:
        # Vite gives JS/CSS content-hashed filenames. The HTML entry point must
        # therefore be revalidated after every deploy; otherwise a sleeping or
        # long-open Space can keep requesting assets from the previous build.
        return FileResponse(
            DIST_DIR / "index.html",
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    @app.get("/", include_in_schema=False)
    def frontend_root():
        return frontend_index_response()

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend_spa(full_path: str):
        # Unknown API paths must not return the student application HTML.
        if full_path=="api" or full_path.startswith("api/"):
            raise HTTPException(404,"API route not found")
        target = DIST_DIR / full_path
        if target.is_file():
            return FileResponse(target)
        return frontend_index_response()


