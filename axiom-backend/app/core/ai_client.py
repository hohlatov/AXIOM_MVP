"""
Клиент к ИИ-сервису Валентины (docs/ai-service-contract.md).

AI_SERVICE_MOCK=true (по умолчанию в dev) — не ходит по сети, возвращает
детерминированные тестовые данные, чтобы диагностику можно было гонять
end-to-end уже сейчас, до того как её сервис задеплоен. В проде выставить
AI_SERVICE_MOCK=false — тогда все вызовы идут по HTTP на AI_SERVICE_URL.
"""
import json
import logging
import re

import httpx

from app.core.config import settings


logger = logging.getLogger(__name__)

VISUAL_TYPES = ("cartesian", "figure")
VISUAL_MAX_BYTES = 20_000


class AIGradeRejected(Exception):
    """Сервис проверки отклонил решение по содержанию (например, пустое) — это не сбой сервиса."""


class AIServiceError(Exception):
    pass


def _headers() -> dict[str, str]:
    """Межсервисная авторизация: axiom-ai без токена закрыт (docs/architecture/ai-integration.md)."""
    return {"X-Service-Token": settings.ai_service_token} if settings.ai_service_token else {}


# Небольшой фиксированный банк вопросов для mock-режима — только для локальной
# разработки/тестов, не настоящая CAT/IRT-логика (та будет на стороне Валентины).
_MOCK_ITEMS = {
    "math": [
        {"item_id": "mock-1", "question": "2 + 2 * 2 = ?", "options": ["6", "8"]},
        {"item_id": "mock-2", "question": "Корень из 16?", "options": ["4", "8"]},
        {"item_id": "mock-3", "question": "10% от 50?", "options": ["5", "10"]},
    ],
}


async def get_next_item(session_id: str, subject: str, previous_answers: list[dict]) -> dict:
    """previous_answers: [{"item_id": "...", "answer": "..."}] — сырые ответы,
    без признака корректности (см. ai-service-contract.md, раздел 2)."""
    if settings.ai_service_mock:
        items = _MOCK_ITEMS.get(subject, _MOCK_ITEMS["math"])
        idx = len(previous_answers)
        if idx >= len(items):
            return {"item_id": None, "question": None, "options": None, "is_final": True}
        item = items[idx]
        return {**item, "is_final": False}

    payload = {"session_id": session_id, "subject": subject, "previous_answers": previous_answers}
    async with httpx.AsyncClient(timeout=settings.ai_service_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/v1/diagnostics/next-item", json=payload, headers=_headers())
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    return resp.json()


async def finalize_session(session_id: str, subject: str, previous_answers: list[dict]) -> list[dict]:
    if settings.ai_service_mock:
        # фиктивная карта пробелов — только для локальной разработки
        return [
            {"topic": "Уравнения", "ability_score": 0.72, "weak": False},
            {"topic": "Проценты", "ability_score": 0.35, "weak": True},
        ]

    payload = {"session_id": session_id, "subject": subject, "previous_answers": previous_answers}
    async with httpx.AsyncClient(timeout=settings.ai_service_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/v1/diagnostics/finalize", json=payload, headers=_headers())
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    return resp.json()["topics"]


def sanitize_visual_spec(spec) -> dict | None:
    """visual_spec приходит от модели через внешний сервис — это недоверенный ввод.
    Пропускаем только известные типы и ограниченный размер; всё остальное отбрасываем.
    Интерпретировать выражения (expr) фронт обязан сам и безопасно, без eval."""
    if not isinstance(spec, dict) or spec.get("type") not in VISUAL_TYPES:
        return None
    try:
        if len(json.dumps(spec, ensure_ascii=False)) > VISUAL_MAX_BYTES:
            return None
    except (TypeError, ValueError):
        return None
    return spec


def _clean_sources(raw) -> list[dict]:
    out = []
    for item in raw or []:
        if isinstance(item, dict) and isinstance(item.get("title"), str):
            out.append({"kind": str(item.get("kind", "knowledge"))[:16], "title": item["title"][:200]})
        elif isinstance(item, str):  # совместимость со старым форматом контракта
            out.append({"kind": "knowledge", "title": item[:200]})
    return out[:10]


def _clean_diagnosis(raw: object) -> dict | None:
    """Код типичной ошибки из каталога и шаг объяснения — только для подсчёта в журнале событий."""
    if not isinstance(raw, dict) or not isinstance(raw.get("step"), int) or not re.fullmatch(r"M-[\d.]{3,12}-\d{2}", str(raw.get("id"))):
        return None
    return {"id": raw["id"], "step": raw["step"]}


async def get_chat_answer(
    message: str, history: list[dict], student_context: dict | None = None, subtopic_id: str | None = None,
) -> dict:
    """Ответ репетитора. history: [{"role": "user"|"assistant", "content": "..."}].

    Контракт — docs/architecture/ai-integration.md: POST /api/ai-tutor/chat.
    user_id намеренно не передаём: сервис не хранит профили и не должен знать, кто спрашивает.
    Возвращает {"answer", "sources": [{"kind","title"}], "visual_spec", "ai_used", "diagnosis"}."""
    if settings.ai_service_mock:
        # заглушка для локальной разработки/тестов — не настоящий RAG
        return {
            "answer": f"(mock) На вопрос «{message[:60]}» полноценный ответ даст сервис AI. "
                      f"Это тестовая заглушка для проверки интеграции.",
            "sources": [], "visual_spec": None, "ai_used": False, "diagnosis": None,
        }

    payload: dict = {"message": message, "history": history[-20:]}
    if subtopic_id:
        payload["subtopic_id"] = subtopic_id
    if student_context:
        payload["student_context"] = student_context
    async with httpx.AsyncClient(timeout=settings.ai_chat_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/ai-tutor/chat", json=payload, headers=_headers())
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    answer = str(data.get("answer", "")).strip()
    if not answer:
        raise AIServiceError("AI-сервис вернул пустой ответ")
    return {
        "answer": answer,
        "sources": _clean_sources(data.get("sources")),
        "visual_spec": sanitize_visual_spec(data.get("visual_spec")),
        "ai_used": bool(data.get("ai_used", True)),
        "diagnosis": _clean_diagnosis(data.get("diagnosis")),
    }


def grading_uses_model() -> bool:
    """Пойдёт ли проверка части 2 в платную модель (иначе — без оценки, бюджет не тратится)."""
    return not settings.ai_service_mock and settings.oge_ai_grading_enabled


def ungraded(task: dict, verdict: str) -> dict:
    """Результат без оценки: ученик сверяется с образцом по критериям."""
    return {
        "score": None, "max_score": int((task.get("grading_focus") or {}).get("max_score", 2)), "is_preliminary": True,
        "ai_used": False, "verdict": verdict, "strengths": [], "issues": [], "next_step": "",
        "structural_check": {"status": "not_applicable", "findings": []},
    }


async def grade_extended(task: dict, work: dict) -> dict:
    """Проверка развёрнутого решения 20–25 (docs/architecture/valentina-ui-migration.md, фаза 2).

    Контракт — POST /api/grade/task сервиса Валентины: задание приходит целиком (условие, критерии, эталоны), потому
    что банк хранится у нас. Возвращает её GradeResponse: score (None — без оценки), max_score, ai_used, verdict,
    strengths, issues, next_step, structural_check. Структурная проверка графика (№22) и построения (№23–25) у неё
    детерминированная и работает без ключа LLM; балл ставит только модель."""
    max_score = int((task.get("grading_focus") or {}).get("max_score", 2))
    if settings.ai_service_mock or not settings.oge_ai_grading_enabled:
        return ungraded(task, "Решение сохранено. Проверка в демо-режиме: сравни с образцом по критериям." if settings.ai_service_mock
                        else "Решение сохранено. Автопроверка пока выключена: сравни своё решение с образцом по критериям.")
    payload = {"task": task, "solution": work.get("solution") or {"steps": []},
               "graph": work.get("graph"), "geometry": work.get("geometry")}
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/grade/task", json=payload, headers=_headers())
            if resp.status_code == 422:
                raise AIGradeRejected(resp.json().get("detail", "Сначала запишите решение или построение."))
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    score = data.get("score")
    if score is not None:
        data["score"] = max(0, min(int(data.get("max_score", max_score)), int(score)))
    return data


# --- Навыки (docs/architecture/valentina-ui-migration.md, фаза 3) ------------------------------------------------

def skills_use_model() -> bool:
    """Пойдут ли проверка заданий навыков и теория в платную модель. В демо-режиме — нет: проверка становится
    самопроверкой по эталону, теория недоступна."""
    return not settings.ai_service_mock


async def skill_theory(subtopic_id: str, skill_id: str) -> dict:
    """Теория по навыку от её модели (POST /api/skills/theory): meaning, definitions, rules, algorithm,
    common_mistakes, example{problem, steps, answer}. Вызывающий код кладёт ответ в кеш skill_theory."""
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/skills/theory",
                                     json={"subtopic_id": subtopic_id, "skill_id": skill_id}, headers=_headers())
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    if not isinstance(data, dict) or not data.get("rules") or not data.get("example"):
        raise AIServiceError("AI-сервис вернул неполную теорию")
    return data


async def check_skill_task(task: dict, answer: str, solution: str) -> dict:
    """Проверка ответа или решения задания навыка её моделью (POST /api/skills/check/task — задание целиком,
    банк хранится у нас). Возвращает correct, assessment (correct|partial|incorrect), verdict, errors,
    explanation, next_step."""
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/skills/check/task",
                                     json={"task": task, "answer": answer, "solution": solution}, headers=_headers())
            if resp.status_code == 422:
                raise AIGradeRejected(resp.json().get("detail", "Введите ответ или решение."))
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    assessment = str(data.get("assessment") or "").lower()
    if assessment not in ("correct", "partial", "incorrect"):
        assessment = "correct" if data.get("correct") is True else "incorrect"
    return {
        "assessment": assessment, "verdict": str(data.get("verdict") or ""),
        "errors": [str(x) for x in data.get("errors") or []][:5], "explanation": str(data.get("explanation") or ""),
        "next_step": str(data.get("next_step") or ""),
    }


# --- Подсказки 1–4 к заданиям ОГЭ 1–19 (фаза 4) -------------------------------------------------------------------

# Шаблоны Валентины (axiom-ai/backend/app/tutor.py) на случай без модели: направление мысли → следующий шаг →
# проверка перехода → сверка по шагам. Эталон не раскрывают.
LOCAL_HINTS = {
    1: "Определи, какое правило или формулу по теме «{topic}» нужно применить. Не спеши считать весь ответ сразу.",
    2: "Разбей решение на два шага: сначала выпиши известные величины или преобразуй выражение, затем выполни вычисление.",
    3: "Проверь последний выполненный переход: знак, арифметику, область допустимых значений и то, что именно требуется записать в ответ.",
    4: "Сверь свой ход решения с условием по шагам. Полный разбор откроется кнопкой «Показать решение».",
}


# №19 «Какие из утверждений верны?»: считать нечего, поэтому общие шаблоны про величины и вычисления не подходят.
STATEMENTS_NUMBER = 19
STATEMENT_HINTS = {
    1: "Разбирай утверждения по одному. Для каждого вспомни определение или свойство фигуры, о которой в нём говорится.",
    2: "К каждому утверждению попробуй подобрать контрпример – рисунок, где оно не выполняется. Обрати внимание на слова "
       "«любой», «всегда», «ровно один».",
    3: "Запиши рядом с каждым утверждением правило, на которое ты опираешься. Где правило не вспомнилось или подходит "
       "только к частному случаю, проверь ещё раз.",
}

_NUM = r"(?:№\s*)?(?:(?<![\d/,])(?:[123]|12|13|23|123)(?![\d/°])(?:-\w+)?|\b(?:первое|второе|третье)\b)"   # номер утверждения
_TRUTH = r"\b(?:не)?(?:верен|верн\w+|правильн\w+|истинн\w+|ложн\w+|ошибочн\w+)"
# обороты, где оценки нет: вопрос, выбор, «не все верны», упоминание ответа самого ученика
_NEUTRAL = re.compile(rf"{_TRUTH}\s+(?:или|либо)\s+(?:{_TRUTH}|нет\b)|{_TRUTH}\s+ли\b|\bкак(?:ие|ое|ая|ой)\b[^.;:—]*?{_TRUTH}"
                      rf"|\bне\s+все\b[^.;:]*?{_TRUTH}|\b(?:тво|сво)\w+\s+ответ\w*", re.I)
_VERDICT = re.compile(r"\b(?:не)?(?:верен|(?:верн|правильн|истинн|ложн|ошибочн)(?:о|а|ы|ое|ым|ыми))\b(?!\W*(?:если|когда)\b)", re.I)
_CLAUSE = re.compile(r";|,\s+(?=(?:а|но|теперь|затем|потом)\b)", re.I)
_ANSWER = re.compile(rf"\bответ\w*\s*[:—–-]?\s*(?:это\s+)?(?:утверждени\w+\s*)?{_NUM}", re.I)     # ответ: 23
_LISTED = re.compile("|".join((
    rf"{_TRUTH}(?:\s+утверждени\w+)?\s*(?:[:—–-]|\bэто\b)\s*(?:это\s+)?{_NUM}",             # верное утверждение: 2
    rf"\b(?:только|лишь)\s+(?:утверждени\w+\s+)?{_NUM}",                                    # верно только второе
    r"\bединственн", r"\bвсе\b",                                                            # все утверждения верны
)), re.I)


def reveals_statements(hint: str) -> bool:
    """Подсказка к №19 выдаёт ответ: оценены два утверждения и больше или оценка стоит рядом с номерами верных. Одна
    оценка допустима (разобран первый шаг). Фильтр намеренно строгий: лишнее срабатывание даст ученику шаблон."""
    text = re.sub(r":\s*\n\s*", ": ", hint.replace("*", ""))
    verdicts = 0
    for sentence in re.findall(r"[^.!?\n]+[.!?]*", text):
        if "?" in sentence:       # сам вопрос не оценка, но перед ним она бывает: «Первое неверно: разве …?»
            sentence = "".join(re.findall(r"^.*[:;—]", sentence))
        for clause in _CLAUSE.split(_NEUTRAL.sub(" ", sentence)):
            verdicts += len(_VERDICT.findall(clause))
            if _ANSWER.search(clause):
                return True
            if re.search(_TRUTH, clause, re.I) and (_LISTED.search(clause) or len(re.findall(_NUM, clause, re.I)) >= 2):
                return True
    return verdicts >= 2


def hint_level(mistakes: int) -> int:
    return min(4, max(1, mistakes))


def local_hint(task: dict, mistakes: int) -> dict:
    level = hint_level(mistakes)
    topic = task.get("subtopic") or task.get("topic") or "математика"
    template = LOCAL_HINTS[level]
    if task.get("task_number") == STATEMENTS_NUMBER:
        template = STATEMENT_HINTS.get(level, template)
    return {"hint": template.format(topic=topic), "level": level, "mistakes": mistakes, "ai_used": False}


async def task_hint(task: dict, attempts: list[dict], questions: list[str], question: str | None) -> dict:
    """Подсказка её модели (POST /api/tutor/task): уровень = число ошибок (1–4), до уровня 4 ответ не раскрывается."""
    payload = {"task": task, "attempts": attempts[-30:], "questions": questions[-6:], "question": question}
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/tutor/task", json=payload, headers=_headers())
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    if not str(data.get("hint") or "").strip():
        raise AIServiceError("AI-сервис вернул пустую подсказку")
    return {"hint": str(data["hint"]).strip()[:3000], "level": int(data.get("level") or 1),
            "mistakes": int(data.get("mistakes") or 0), "ai_used": bool(data.get("ai_used", True))}


# --- «Решаем вместе»: пошаговый разбор 1–19 (фаза «новые функции», А) --------------------------------------------

async def together_turn(task: dict, dialog: list[dict]) -> dict:
    """Одна реплика пошагового разбора от её сервиса (POST /api/tutor/together): reply, step_ok, done."""
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await client.post(f"{settings.ai_service_url}/api/tutor/together",
                                     json={"task": task, "dialog": dialog[-30:]}, headers=_headers())
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    reply = str(data.get("reply") or "").strip()
    if not reply:
        raise AIServiceError("AI-сервис вернул пустую реплику")
    step_ok = data.get("step_ok")
    return {"reply": reply[:1500], "step_ok": step_ok if isinstance(step_ok, bool) else None, "done": bool(data.get("done"))}


# --- Практика по шагам: движок Валентины для номеров 6–15 (/api/practice/bank/*) ----------------------------------

class PracticeRejected(Exception):
    """Движок отклонил запрос по содержанию (422: нет карточек, чужой контекст, пустой ответ) — не сбой сервиса."""


PRACTICE_PATHS = ("catalogue", "progress", "next", "check", "hint", "ask")
# шаги занятия «Пути» по её карточкам (наш модуль lesson_api.py в axiom-ai): цель, карточка навыка, разбор
LESSON_PATHS = {"lesson_target": "target", "lesson_card": "card", "lesson_explain": "explain"}
# быстрая проверка №6: 5 заданий ОГЭ, у каждого маршрут по навыкам (её task6_profiles)
BLITZ_PATHS = {"blitz_catalogue": "/api/diagnostics/task6", "blitz_tasks": "/api/review/6",
               "blitz": "/api/diagnostics/task6/blitz"}
# входная диагностика по номерам 6–19 (её placement.py через наш placement_api.py: + ключ задания в нашем банке)
PLACEMENT_PATHS = {"placement_step": "/api/placement/step"}
# раздел «Уроки»: её каталог тем, подбор следующего урока и сборка урока из банка (lessons.py)
TOPIC_LESSON_PATHS = {"topic_lessons": "/api/lessons", "topic_recommend": "/api/lessons/recommend",
                      "topic_build": "/api/lessons/build"}


async def practice(path: str, payload: dict | None = None) -> dict:
    """Один вызов её движка практики. payload собирает наш сервер: её отладочные поля (dev_stage_id,
    dev_accept_correct) сюда не попадают никогда. Токены в ответе подписаны её ключом; храним их у себя."""
    if path in BLITZ_PATHS:
        url = f"{settings.ai_service_url}{BLITZ_PATHS[path]}"
    elif path in TOPIC_LESSON_PATHS:
        url = f"{settings.ai_service_url}{TOPIC_LESSON_PATHS[path]}"
    elif path in PLACEMENT_PATHS:
        url = f"{settings.ai_service_url}{PLACEMENT_PATHS[path]}"
    elif path in PRACTICE_PATHS:
        url = f"{settings.ai_service_url}/api/practice/bank/{path}"
    elif path in LESSON_PATHS:
        url = f"{settings.ai_service_url}/api/practice/lesson/{LESSON_PATHS[path]}"
    else:
        raise ValueError(path)
    async with httpx.AsyncClient(timeout=settings.ai_grade_timeout_seconds) as client:
        try:
            resp = await (client.get(url, headers=_headers()) if payload is None
                          else client.post(url, json=payload, headers=_headers()))
            if resp.status_code == 422:
                detail = resp.json().get("detail")
                raise PracticeRejected(detail if isinstance(detail, str) else "Не получилось, попробуй ещё раз.")
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise AIServiceError(f"AI-сервис недоступен: {e}") from e
    if not isinstance(data, dict):
        raise AIServiceError("AI-сервис вернул неожиданный ответ")
    return data
