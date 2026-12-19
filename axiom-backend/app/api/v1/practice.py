"""
Практика по шагам — движок Валентины для номеров ОГЭ 1–25 (axiom-ai: /api/practice/bank/*).

Ученик выбирает номер и ветку (№8: «Степени», «Корни»), решает карточку за карточкой; после ошибки получает
подсказку по шагам. Путь, выбор следующей карточки и проверку ответа ведёт её движок. Он ничего не хранит: прогресс
передаётся в подписанных ею квитанциях проверок и токене прогресса. Эти токены храним мы (practice_states), браузер
их не видит, поэтому прогресс нельзя подделать или потерять со сменой устройства. Каждая проверка пишется ещё и в
practice_attempts: попытки, ошибки и подсказки остаются у нас для прогресса и аналитики.

Открыты номера из PRACTICE_NUMBERS (по умолчанию все 25). Её отладочные поля (dev_stage_id, dev_accept_correct) наш сервер
не передаёт никогда. Проверка у неё почти всегда без модели; подсказку моделью она пишет только для редких карточек
без готового урока, такие вызовы (ai_used) учитываются в дневном бюджете подсказок (app/core/ai_budget.py).
"""
import logging
import re
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core import ai_budget, ai_client, idempotency
from app.core import answer_notation as notation
from app.core.config import settings
from app.core.experiment import help_guard
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.practice import PracticeAttempt, PracticeState
from app.models.user import User
from app.schemas.practice import (
    BlitzIn, BlitzOut, BlitzTasksOut, PracticeAnswerIn, PracticeAskIn, PracticeAskOut, PracticeCatalogueOut, PracticeCheckOut,
    PracticeHintIn, PracticeHintOut, PracticeLessonOut, PracticeNextIn, PracticeProgressOut, PracticeTaskOut,
)

logger = logging.getLogger("axiom.practice")
router = APIRouter(prefix="/practice", tags=["practice"])

MAX_RECEIPTS = 100        # больше её API не принимает; накопленное раньше хранит progress_token
MAX_PREVIOUS = 300
CATALOGUE_TTL = 600       # секунд: её каталог меняется только с выкладкой
UNAVAILABLE = "Практика сейчас недоступна. Попробуй чуть позже."

_catalogue_cache: dict = {"at": 0.0, "data": None}
_blitz_cache: dict = {"at": 0.0, "data": None}

# Быстрая проверка №6: подтема задания ОГЭ → ветка практики, с которой её тренировать
BLITZ_BRANCH = {"1.2.6": "ordinary", "1.3.6": "decimal"}
BLITZ_FALLBACK = "mixed"           # всё верно: дальше обыкновенные и десятичные вместе


def open_numbers() -> set[int]:
    return {int(x) for x in settings.practice_numbers.split(",") if x.strip().isdigit()}


def require_practice() -> None:
    if settings.ai_service_mock or not open_numbers():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Практика пока недоступна")


async def _call(path: str, payload: dict | None = None) -> dict:
    try:
        return await ai_client.practice(path, payload)
    except ai_client.PracticeRejected as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    except ai_client.AIServiceError as e:
        logger.warning("practice %s: %s", path, e)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE) from e


async def _catalogue() -> dict:
    if _catalogue_cache["data"] is None or time.monotonic() - _catalogue_cache["at"] > CATALOGUE_TTL:
        raw = await _call("catalogue")
        numbers = []
        for n in raw.get("numbers") or []:
            if n.get("number") not in open_numbers():
                continue
            branches = [{"id": b["id"], "title": b["title"], "stages": b.get("stages")} for b in n.get("branches") or []]
            numbers.append({"number": n["number"], "levels": n.get("levels") or [1, 2, 3], "branches": branches})
        _catalogue_cache.update(at=time.monotonic(), data={"numbers": numbers})
    return _catalogue_cache["data"]


async def _branch(number: int, branch: str) -> str:
    """Ветка из каталога её движка: у номера с ветками пустая значит первую; у номера без веток — только ""."""
    entry = next((n for n in (await _catalogue())["numbers"] if n["number"] == number), None)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Для этого номера практики пока нет")
    ids = [b["id"] for b in entry["branches"]]
    if not ids:
        if branch:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="У этого номера нет веток")
        return ""
    if not branch:
        return ids[0]
    if branch not in ids:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Такой ветки нет")
    return branch


async def _state(db: AsyncSession, user: User, number: int, branch: str) -> PracticeState:
    await db.execute(insert(PracticeState).values(user_id=user.id, number=number, branch=branch, receipts=[], previous_ids=[])
                     .on_conflict_do_nothing(constraint="uq_practice_state"))
    return await db.scalar(select(PracticeState).where(
        PracticeState.user_id == user.id, PracticeState.number == number, PracticeState.branch == branch).with_for_update())


# рисунки её движка сверх общих (cartesian, figure): №7 и №13 — прямая, №10 — Эйлер и дерево, №15 — треугольник
# №16–18 и часть 2 — окружность и фигуры
PRACTICE_VISUALS = ("number_line", "euler", "probability_tree", "triangle_practice", "circle_practice", "plane_figure")
# картинки к условию 1–5 лежат у нас (axiom-frontend/public/oge) под теми же именами
CONTEXT_IMAGES = {"paper.png", "pech.png", "polina.png", "tanya.png", "tasks_1_5_mobile.png", "volodya.png"}


def _visual(spec) -> dict | None:
    """Рисунок к условию приходит из внешнего сервиса: только известные типы и размер. Фронт рисует их без eval."""
    if isinstance(spec, dict) and spec.get("type") in PRACTICE_VISUALS and len(str(spec)) <= ai_client.VISUAL_MAX_BYTES:
        return spec
    return ai_client.sanitize_visual_spec(spec)


def _context(raw) -> dict | None:
    """Общее условие заданий 1–5: текст с метками [IMAGE]/[PRICE_TABLE], картинка из нашей папки и таблица."""
    if not isinstance(raw, dict) or not isinstance(raw.get("text"), str):
        return None
    images = []
    for image in raw.get("images") or []:
        name = str(image.get("url") or "").rsplit("/", 1)[-1] if isinstance(image, dict) else ""
        if name in CONTEXT_IMAGES:
            images.append({"url": f"/oge/{name}", "caption": str(image.get("caption") or "")[:200]})
    table = raw.get("table") if isinstance(raw.get("table"), dict) else None
    if table:
        table = {"headers": [str(h)[:80] for h in (table.get("headers") or [])[:8]],
                 "rows": [[str(c)[:80] for c in row[:8]] for row in (table.get("rows") or [])[:30] if isinstance(row, list)],
                 "caption": str(table.get("caption") or "")[:200]}
    return {"text": raw["text"][:4000], "images": images, "table": table}


def _task_out(task: dict) -> dict:
    """Карточка, как её видит ученик: без токенов и служебных полей движка (ответа в них нет и у неё).
    skill_id остаётся в сохранённой копии для журнала попыток; в ответ API он не попадает (схема его не знает)."""
    public = PracticeTaskOut(
        id=task["id"], statement=task.get("statement") or "", skill=task.get("skill") or "", topic=task.get("topic") or "",
        difficulty=int(task.get("difficulty") or 1), answer_type=task.get("answer_type") or "text",
        workspace_type=task.get("workspace_type") or "short", requires_solution=bool(task.get("requires_solution")),
        graph_spec=_visual(task.get("graph_spec")), diagram=_visual(task.get("diagram")), reason=task.get("reason") or "",
        options=[str(o)[:200] for o in task.get("options") or [] if isinstance(o, (str, int, float))][:8],
        unit_help=str(task.get("unit_help") or "")[:300],
        option_graphs=[v for g in (task.get("option_graphs") or [])[:8] if (v := _visual(g))],
        practice_context=_context(task.get("practice_context")),
    ).model_dump()
    return {**public, "skill_id": str(task.get("skill_id") or "")[:64] or None}


def _lesson(raw) -> PracticeLessonOut | None:
    if not isinstance(raw, dict) or not raw.get("steps"):
        return None
    return PracticeLessonOut(
        title=str(raw.get("title") or "")[:200], rule=str(raw.get("rule") or "")[:600],
        steps=[{"action": str(s.get("action") or "")[:400], "detail": str(s.get("detail") or "")[:600],
                "items": [str(x)[:400] for x in (s.get("items") or [])[:8]]}
               for s in raw["steps"][:10] if isinstance(s, dict) and s.get("action")],
        example=[y for x in raw.get("example") or [] if (y := _example(x)) is not None][:6],
        example_label=str(raw.get("example_label") or "")[:120], intro=str(raw.get("intro") or "")[:1200],
        formula=str(raw.get("formula") or "")[:600], important=str(raw.get("important") or "")[:600],
        example_graph_spec=_visual(raw.get("example_graph_spec")),
    )


def _example(x) -> str | dict | None:
    """Строка примера или вычисление столбиком."""
    if isinstance(x, str):
        return x[:600]
    if isinstance(x, dict) and all(k in x for k in ("top", "operator", "bottom", "result")):
        return {k: str(x[k])[:40] for k in ("top", "operator", "bottom", "result")}
    return None


async def engine_check(user: User, task: dict, context_token: str | None, help_token: str | None,
                       answer: str, solution: str = "") -> tuple[dict, str]:
    """Проверка карточки её движком: (ответ движка, оценка). Общая для тренажёра и уроков.

    Модель проверяет только записанное решение части 2 — такие проверки берут билет дневного бюджета."""
    answer, solution = answer.strip(), solution.strip()
    if not answer and not (solution and (task.get("requires_solution") or task.get("workspace_type") != "short")):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Запиши ответ.")
    # Единое правило записи (гипотеза E1): неоднозначную запись уточняем, распознанную отдаём без «x =» и единиц
    kind = notation.engine_kind(task)
    notation.raise_if_ambiguous(notation.ambiguity(answer, kind))
    paid = bool(task.get("requires_solution") and solution)
    if paid:
        denied, _ = await ai_budget.take("skill_check", user.id)
        if denied:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS if denied == "user" else status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Проверки решений на сегодня закончились. Завтра можно продолжить, остальные задания доступны.")
    try:
        data = await _call("check", {"task_id": task["id"], "answer": notation.for_engine(answer, kind), "solution": solution,
                                     "context_token": context_token, "help_token": help_token})
    except HTTPException:
        if paid:
            await ai_budget.refund("skill_check", user.id)
        raise
    if data.get("ai_used"):
        await ai_budget.record("hint", user.id)
    assessment = data.get("assessment") if data.get("assessment") in ("correct", "partial", "incorrect") else "incorrect"
    return data, assessment


def attempt_row(user: User, task: dict, number: int, branch: str, answer: str, assessment: str, data: dict, **extra) -> PracticeAttempt:
    return PracticeAttempt(user_id=user.id, number=number, branch=branch, task_id=task["id"],
                           task_text=str(task.get("statement") or "")[:300] or None, skill_id=task.get("skill_id"),
                           difficulty=task["difficulty"], answer=answer.strip() or "[решение]", assessment=assessment,
                           assisted=bool(data.get("assisted")), ai_used=bool(data.get("ai_used")), **extra)


async def engine_ask(user: User, task_id: str, context_token: str | None, body: PracticeAskIn) -> tuple[str, str | None]:
    """«Спросить ИИ» о задании: (ответ, токен помощи). Билет — из лимита вопросов помощнику."""
    denied, _ = await ai_budget.take("chat", user.id)
    if denied:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS if denied == "user" else status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Вопросы помощнику на сегодня закончились. Подсказка по шагам работает.")
    try:
        data = await _call("ask", {"task_id": task_id, "context_token": context_token or "-", "question": body.question,
                                   "answer": body.answer, "solution": body.solution,
                                   "dialogue": [t.model_dump() for t in body.dialogue]})
    except HTTPException:
        await ai_budget.refund("chat", user.id)
        raise
    if not data.get("ai_used"):
        await ai_budget.refund("chat", user.id)
    return str(data.get("reply") or "")[:3000], data.get("help_token")


async def _progress(state: PracticeState) -> PracticeProgressOut:
    data = await _call("progress", {"number": state.number, "branch": state.branch or None, "receipts": state.receipts,
                                    "context_token": state.context_token, "progress_token": state.progress_token})
    state.progress_token = data.get("progress_token") or state.progress_token
    return PracticeProgressOut(
        number=state.number, branch=state.branch, title=str(data.get("title") or ""),
        stages=[{k: s[k] for k in ("id", "title", "fraction", "completed", "current")} for s in data.get("stages") or []],
        percent=int(data.get("percent") or 0), completed_stages=int(data.get("completed_stages") or 0),
        current_stage=int(data.get("current_stage") or 1), remedial=bool(data.get("remedial")),
        task=state.task,
    )


def _current(state: PracticeState, task_id: str) -> dict:
    if not state.task or state.task["id"] != task_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание уже сменилось. Открой практику заново.")
    return state.task


@router.get("/catalogue", response_model=PracticeCatalogueOut, dependencies=[Depends(require_practice)])
async def catalogue(user: User = Depends(get_current_user)):
    return await _catalogue()


@router.get("/{number}/progress", response_model=PracticeProgressOut, dependencies=[Depends(require_practice)])
async def progress(number: int, branch: str = Query("", max_length=30),
                   user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    state = await _state(db, user, number, await _branch(number, branch))
    out = await _progress(state)
    await db.commit()
    return out


@router.post("/{number}/next", response_model=PracticeTaskOut,
             dependencies=[Depends(require_practice), Depends(user_write_limit)])
async def next_task(number: int, body: PracticeNextIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    state = await _state(db, user, number, await _branch(number, body.branch))
    raw = await _call("next", {"number": number, "branch": state.branch or None, "difficulty": body.difficulty,
                               "previous_ids": state.previous_ids[-MAX_PREVIOUS:], "receipts": state.receipts,
                               "context_token": state.context_token, "restart": body.restart})
    task = _task_out(raw)
    state.task, state.context_token, state.help_token = task, raw.get("context_token"), None
    state.previous_ids = [*state.previous_ids, task["id"]][-MAX_PREVIOUS:]
    await db.commit()
    return task


@router.post("/{number}/check", response_model=PracticeCheckOut,
             dependencies=[Depends(require_practice), Depends(user_write_limit)])
async def check(number: int, body: PracticeAnswerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                key: uuid.UUID | None = Depends(idempotency.idempotency_key)):
    # Idempotency-Key: повтор того же ответа после обрыва получает сохранённый результат — без второй попытки и без
    # второго вызова её движка (гипотеза E3, app/core/idempotency.py)
    if key is not None and (saved := await idempotency.claim(db, user.id, key, "practice_check")) is not None:
        return PracticeCheckOut(**saved)
    state = await _state(db, user, number, await _branch(number, body.branch))
    task = _current(state, body.task_id)
    data, assessment = await engine_check(user, task, state.context_token, state.help_token, body.answer, body.solution)
    db.add(attempt_row(user, task, number, state.branch, body.answer, assessment, data))
    if data.get("receipt"):
        state.receipts = [*state.receipts, data["receipt"]][-MAX_RECEIPTS:]
    if data.get("correct"):
        state.task, state.help_token = None, None
    elif data.get("help_token"):
        state.help_token = data["help_token"]      # подсказку показали: следующий верный ответ — «с помощью»
    result = PracticeCheckOut(correct=bool(data.get("correct")), assessment=assessment, verdict=str(data.get("verdict") or ""),
                              hint=str(data.get("hint") or "")[:3000], lesson=_lesson(data.get("lesson")),
                              progress=await _progress(state))
    if key is not None:
        await idempotency.remember(db, user.id, key, result.model_dump(mode="json"))
    await db.commit()
    return result


@router.post("/{number}/hint", response_model=PracticeHintOut,
             dependencies=[Depends(require_practice), help_guard(), Depends(user_write_limit)])
async def hint(number: int, body: PracticeHintIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Кнопка «?» до ответа или после ошибки. Ответ с подсказкой засчитывается как «с помощью»."""
    state = await _state(db, user, number, await _branch(number, body.branch))
    task = _current(state, body.task_id)
    data = await _call("hint", {"task_id": task["id"], "answer": notation.for_engine(body.answer.strip(), notation.engine_kind(task)),
                                "level": 0})
    if data.get("ai_used"):
        await ai_budget.record("hint", user.id)
    state.help_token = data.get("help_token") or state.help_token
    await db.commit()
    return PracticeHintOut(hint=str(data.get("hint") or "")[:3000], lesson=_lesson(data.get("lesson")))


@router.post("/{number}/ask", response_model=PracticeAskOut,
             dependencies=[Depends(require_practice), help_guard(), Depends(user_write_limit)])
async def ask(number: int, body: PracticeAskIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """«Спросить ИИ»: объясняет непонятный шаг текущего задания, ответа не называет. Дальше решение — «с помощью»."""
    state = await _state(db, user, number, await _branch(number, body.branch))
    task = _current(state, body.task_id)
    reply, token = await engine_ask(user, task["id"], state.context_token, body)
    state.help_token = token or state.help_token
    await db.commit()
    return PracticeAskOut(reply=reply)


async def _blitz_tasks() -> list[dict]:
    """5 заданий быстрой проверки в её порядке (так их принимает её проверка): id, условие, подтема. Без ответов."""
    if _blitz_cache["data"] is None or time.monotonic() - _blitz_cache["at"] > CATALOGUE_TTL:
        ids = (await _call("blitz_catalogue")).get("task_ids") or []
        bank = {t.get("id"): t for t in (await _call("blitz_tasks")).get("tasks") or [] if isinstance(t, dict)}
        # «… $$\frac{4}{25}$$.» — точка после формулы на телефоне висит отдельной строкой, убираем
        tasks = [{"id": i, "statement": re.sub(r"\$\$\s*\.\s*$", "$$", str(bank[i].get("condition") or "")[:2000]),
                  "subtopic": bank[i].get("subtopic_id")}
                 for i in ids if i in bank]
        if not tasks or len(tasks) != len(ids):
            logger.warning("practice blitz: %s of %s tasks in bank", len(tasks), len(ids))
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=UNAVAILABLE)
        _blitz_cache.update(at=time.monotonic(), data=tasks)
    return _blitz_cache["data"]


@router.get("/6/blitz", response_model=BlitzTasksOut, dependencies=[Depends(require_practice)])
async def blitz_tasks(user: User = Depends(get_current_user)):
    """Быстрая проверка перед №6: 5 заданий как на ОГЭ, ответы покажем в конце."""
    await _branch(6, "")
    return {"tasks": [{"id": t["id"], "statement": t["statement"]} for t in await _blitz_tasks()]}


@router.post("/6/blitz", response_model=BlitzOut, dependencies=[Depends(require_practice), Depends(user_write_limit)])
async def blitz_check(body: BlitzIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Проверяет все 5 ответов у неё (без модели) и советует ветку: первая группа с ошибкой, иначе «вместе».
    Каждый ответ пишется в practice_attempts с веткой blitz."""
    await _branch(6, "")                         # №6 открыт в каталоге
    entry = next(n for n in (await _catalogue())["numbers"] if n["number"] == 6)
    branches = {b["id"]: b["title"] for b in entry["branches"]}
    tasks = await _blitz_tasks()
    given = {a.task_id: a.answer.strip() for a in body.answers}
    if set(given) != {t["id"] for t in tasks}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Ответь на все задания проверки.")
    data = await _call("blitz", {"answers": [{"task_id": t["id"], "answer": given[t["id"]]} for t in tasks]})
    verdict = {r.get("task_id"): r for r in data.get("results") or [] if isinstance(r, dict)}
    results, groups = [], {}
    for t in tasks:
        r = verdict.get(t["id"], {})
        answer = given[t["id"]]
        correct, skipped = bool(r.get("correct")) and bool(answer), not answer
        results.append({"task_id": t["id"], "statement": t["statement"], "answer": answer, "correct": correct, "skipped": skipped})
        db.add(PracticeAttempt(user_id=user.id, number=6, branch="blitz", task_id=t["id"], answer=answer,
                               assessment="correct" if correct else "skipped" if skipped else "incorrect"))
        branch = BLITZ_BRANCH.get(t["subtopic"])
        if branch in branches:
            g = groups.setdefault(branch, {"branch": branch, "title": branches[branch], "correct": 0, "total": 0})
            g["correct"] += correct
            g["total"] += 1
    await db.commit()
    weak = next((g["branch"] for g in groups.values() if g["correct"] < g["total"]), None)
    recommended = weak or (BLITZ_FALLBACK if BLITZ_FALLBACK in branches else next(iter(branches), ""))
    return {"correct": sum(r["correct"] for r in results), "total": len(results), "results": results,
            "groups": list(groups.values()), "recommended": recommended}
