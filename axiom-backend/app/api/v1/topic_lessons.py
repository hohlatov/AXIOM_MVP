"""
Раздел «Уроки» — уроки Валентины по темам номеров ОГЭ 6–25 (axiom-ai: backend/app/lessons.py).

Каталог, подбор следующего урока и сборку урока из банка ведёт её движок; он ничего не хранит. Мы храним урок целиком
в learning_sessions (mode="topic_lesson", plan): задания с подписанными токенами, место, на котором ученик остановился,
и результаты проверок. Браузер получает урок без токенов, поэтому продолжить его можно с другого устройства, а счёт
итоговой проверки нельзя подделать.

Подбор урока учитывает ответы в тренажёре и уроках, варианты ОГЭ, проверку уровня и пройденные уроки. Всё это помощь и
рекомендации, поэтому контрольной группе эксперимента раздел закрыт целиком (help_guard).
"""
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.lessons import finalize
from app.api.v1.practice import (
    CATALOGUE_TTL, _call, _lesson as rule_out, _task_out, _visual, attempt_row, engine_ask, engine_check, require_practice,
)
from app.core import ai_budget, idempotency
from app.core import answer_notation as notation
from app.core import oge_topics
from app.core import placement_oge as PO
from app.core.experiment import help_guard
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.practice import PracticeAttempt, PracticeState
from app.models.session import LearningSession
from app.models.trainer import OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.practice import PracticeAskIn, PracticeAskOut
from app.schemas.topic_lessons import (
    CatalogueOut, CheckIn, CheckOut, CurrentBrief, FinishOut, HintOut, LessonOut, Position, RecommendationOut, StartIn,
)

router = APIRouter(prefix="/topic-lessons", tags=["topic-lessons"],
                   dependencies=[Depends(require_practice), help_guard()])

MODE = "topic_lesson"
BLOCK = "topic"               # practice_attempts.session_block
MAX_EVIDENCE = 300            # больше её API не принимает
FULL_SCORE = 2                # задание части 2 решено — полный балл
RECENT_ERRORS = timedelta(days=30)     # столько же движок помнит ошибки в вариантах (lessons.py, RECENT_DAYS)

_catalogue_cache: dict = {"at": 0.0, "data": None}


def _ms(at: datetime) -> int:
    return int(at.timestamp() * 1000)


# --- Что известно об ученике — для подбора --------------------------------------------------------------------------


async def _receipts(db: AsyncSession, user: User) -> list[dict]:
    """Подписанные квитанции проверок со временем: тренажёр (practice_states) и уроки. Времени в квитанции нет —
    в тренажёре берём его у попыток той же ветки: они пишутся парами, свежие в конце."""
    out: list[dict] = []
    times: dict[tuple[int, str], list[datetime]] = {}
    for number, branch, at in await db.execute(
            select(PracticeAttempt.number, PracticeAttempt.branch, PracticeAttempt.created_at)
            .where(PracticeAttempt.user_id == user.id, PracticeAttempt.session_id.is_(None),
                   PracticeAttempt.session_block.is_(None))      # ответы из журнала ошибок — не тренажёр, квитанций там нет
            .order_by(PracticeAttempt.created_at)):
        times.setdefault((number, branch), []).append(at)
    for s in await db.scalars(select(PracticeState).where(PracticeState.user_id == user.id)):
        stamps = times.get((s.number, s.branch), [])[-len(s.receipts):] if s.receipts else []
        stamps = [s.updated_at] * (len(s.receipts) - len(stamps)) + stamps
        out += [{"receipt": r, "ts": _ms(at)} for r, at in zip(s.receipts, stamps)]
    for receipts in await db.scalars(select(LearningSession.plan["receipts"]).where(
            LearningSession.user_id == user.id, LearningSession.mode == MODE)):
        out += receipts or []
    return sorted(out, key=lambda r: r["ts"])[-MAX_EVIDENCE:]


async def _evidence(db: AsyncSession, user: User) -> dict:
    """Всё, что её подбор умеет учитывать: ответы, задания ОГЭ, проверка уровня, пройденные уроки."""
    oge = [{"number": n, "correct": ok, "ts": _ms(at)} for n, ok, at in await db.execute(
        select(TrainerTask.oge_number, TaskAttempt.is_correct, TaskAttempt.created_at)
        .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
        .where(TaskAttempt.user_id == user.id, TrainerTask.source == "oge", TrainerTask.oge_number.between(1, 19))
        .order_by(TaskAttempt.created_at.desc()).limit(MAX_EVIDENCE))]
    oge += [{"number": n, "correct": score >= FULL_SCORE, "ts": _ms(at)} for n, score, at in await db.execute(
        select(TrainerTask.oge_number, OgeSubmission.score, OgeSubmission.created_at)
        .join(TrainerTask, TrainerTask.id == OgeSubmission.task_id)
        .where(OgeSubmission.user_id == user.id, OgeSubmission.score.is_not(None), TrainerTask.oge_number.between(20, 25))
        .order_by(OgeSubmission.created_at.desc()).limit(MAX_EVIDENCE))]
    placement = None
    plan = await db.scalar(select(LearningSession.plan).where(
        LearningSession.user_id == user.id, LearningSession.mode == "placement", LearningSession.status == "completed")
        .order_by(LearningSession.finished_at.desc()).limit(1))
    if plan and (result := plan.get("result")):
        placement = {"numbers": {str(x["number"]): x["status"] for x in result.get("numbers") or [] if x.get("status")},
                     "geometry_risk": PO.geometry_risk(result)}
    completed = [{"lesson_id": p["topic"], "completed_at": _ms(at), "correct": p.get("correct", 0), "total": p.get("total", 0)}
                 for p, at in await db.execute(
                     select(LearningSession.plan, LearningSession.finished_at)
                     .where(LearningSession.user_id == user.id, LearningSession.mode == MODE,
                            LearningSession.status == "completed").order_by(LearningSession.finished_at.desc())
                     .limit(MAX_EVIDENCE))]
    return {"attempts": await _receipts(db, user), "oge": sorted(oge, key=lambda x: x["ts"])[-MAX_EVIDENCE:],
            "placement": placement, "completed": completed}


async def _oge_errors(db: AsyncSession, user: User) -> list[tuple[int, str]]:
    """Номер и подтема недавних ошибок в заданиях ОГЭ, от свежих к старым, без повторов."""
    since = datetime.now(timezone.utc) - RECENT_ERRORS
    rows = [*await db.execute(
        select(TaskAttempt.created_at, TrainerTask.oge_number, TrainerTask.subtopic_title)
        .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
        .where(TaskAttempt.user_id == user.id, TaskAttempt.is_correct.is_(False), TaskAttempt.created_at >= since,
               TrainerTask.source == "oge", TrainerTask.oge_number.between(6, 19))
        .order_by(TaskAttempt.created_at.desc()).limit(MAX_EVIDENCE)), *await db.execute(
        select(OgeSubmission.created_at, TrainerTask.oge_number, TrainerTask.subtopic_title)
        .join(TrainerTask, TrainerTask.id == OgeSubmission.task_id)
        .where(OgeSubmission.user_id == user.id, OgeSubmission.score < FULL_SCORE, OgeSubmission.created_at >= since,
               TrainerTask.oge_number.between(20, 25))
        .order_by(OgeSubmission.created_at.desc()).limit(MAX_EVIDENCE))]
    return list(dict.fromkeys((n, sub) for _, n, sub in sorted(rows, key=lambda r: r[0], reverse=True) if sub))


# --- Урок: хранение и вид для ученика -------------------------------------------------------------------------------


def _all_tasks(lesson: dict) -> list[dict]:
    return [*lesson["warmup"], *(t for s in lesson["stages"] for b in s["blocks"] for t in b["tasks"]), *lesson["final"]]


def _worked(raw) -> dict | None:
    if not isinstance(raw, dict) or not raw.get("statement"):
        return None
    solution = str(raw.get("solution") or "")
    answer = raw.get("answer")
    return {"statement": str(raw["statement"])[:2000], "options": [str(o)[:200] for o in raw.get("options") or []][:8],
            "graph_spec": _visual(raw.get("graph_spec")), "diagram": _visual(raw.get("diagram")),
            "steps": [str(s)[:1500] for s in raw.get("steps") or ([solution] if solution else [])][:15],
            "answer": "" if answer is None or "Ответ:" in solution else str(answer)[:300]}


def _pack(raw: dict) -> dict:
    """Ответ её сборщика → урок, который храним: задания публичные, токены отдельно."""
    tokens: dict[str, dict] = {}

    def tasks(items) -> list[dict]:
        out = []
        for t in items or []:
            tokens[t["id"]] = {"context": t.get("context_token"), "branch": str(t.get("practice_branch") or "")[:30]}
            out.append(_task_out(t))
        return out

    stages = []
    for s in raw["stages"]:
        rule = rule_out(s.get("theory"))
        stages.append({"skill_id": s["skill_id"], "title": s["title"], "rule": rule.model_dump() if rule else None,
                       "rule_task": _worked(s.get("theory_task")), "worked": _worked(s.get("worked")),
                       "blocks": [{"level": b["level"], "title": b["title"], "advance_after": int(b.get("advance_after") or 2),
                                   "tasks": tasks(b["tasks"])} for b in s["blocks"]]})
    lesson = {
        **{k: raw[k] for k in ("lesson_id", "number", "title", "goal", "minutes", "part2", "opening", "intro")},
        "sample": raw.get("model_solution"), "warmup": tasks(raw.get("warmup")), "stages": stages,
        "final": tasks(raw.get("final")), "summary": raw.get("summary") or [], "mistake": raw.get("mistake") or "",
    }
    return {"lesson": lesson, "tokens": tokens}


def _out(s: LearningSession) -> LessonOut:
    return LessonOut(id=s.id, position=s.plan.get("position") or {"step": 0}, **s.plan["lesson"])


async def _active(db: AsyncSession, user: User, lock: bool = False) -> LearningSession | None:
    q = select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.mode == MODE,
                                      LearningSession.status == "active").order_by(LearningSession.started_at.desc()).limit(1)
    return await db.scalar(q.with_for_update() if lock else q)


async def _own(db: AsyncSession, user: User, id_: uuid.UUID) -> LearningSession:
    s = await db.scalar(select(LearningSession).where(
        LearningSession.id == id_, LearningSession.user_id == user.id, LearningSession.mode == MODE).with_for_update())
    if s is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Урок не найден")
    if s.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Этот урок уже закончен")
    return s


def _task(s: LearningSession, task_id: str) -> tuple[dict, dict]:
    task = next((t for t in _all_tasks(s.plan["lesson"]) if t["id"] == task_id), None)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Такого задания в уроке нет")
    return task, s.plan["tokens"][task_id]


def _set_help(s: LearningSession, task_id: str, token: str | None) -> None:
    """Подсказку или помощника к заданию открывали: верный ответ дальше считается решённым с помощью."""
    if token:
        s.plan = {**s.plan, "help": {**s.plan["help"], task_id: token}}


def _closed(plan: dict) -> dict:
    """Закрытый урок хранит только итог и квитанции: сам урок больше не нужен, а план читают другие экраны."""
    return {k: v for k, v in plan.items() if k not in ("lesson", "tokens", "help", "position", "results")}


def _abandon(s: LearningSession) -> None:
    s.status, s.finished_at, s.plan = "abandoned", datetime.now(timezone.utc), {**_closed(s.plan), "outcome": "abandoned"}


# --- API ------------------------------------------------------------------------------------------------------------


async def _catalogue() -> dict:
    if _catalogue_cache["data"] is None or time.monotonic() - _catalogue_cache["at"] > CATALOGUE_TTL:
        _catalogue_cache.update(at=time.monotonic(), data=await _call("topic_lessons"))
    return _catalogue_cache["data"]


@router.get("", response_model=RecommendationOut)
async def recommendation(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    data = await _call("topic_recommend", await _evidence(db, user))
    picks = [data["recommended"], *(data.get("alternatives") or [])]
    if errors := await _oge_errors(db, user):
        try:
            by_number = {x["number"]: x["lessons"] for x in (await _catalogue())["numbers"]}
            picks = oge_topics.refine_lessons(picks, data.get("states") or {}, errors, by_number)
        except HTTPException:      # каталог недоступен — остаётся выбор движка
            pass

    def pick(x: dict) -> dict:
        return {**x, "why": x.get("reasons") or []}

    current = None
    if s := await _active(db, user):
        lesson = s.plan["lesson"]
        current = CurrentBrief(id=s.id, step=s.plan["position"]["step"],
                               **{k: lesson[k] for k in ("lesson_id", "number", "title", "goal", "minutes")})
    return {"recommended": pick(picks[0]), "alternatives": [pick(x) for x in picks[1:]],
            "states": data.get("states") or {}, "current": current}


@router.get("/catalogue", response_model=CatalogueOut)
async def catalogue(user: User = Depends(get_current_user)):
    return await _catalogue()


@router.get("/current", response_model=LessonOut | None)
async def current_lesson(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _active(db, user)
    return _out(s) if s else None


@router.post("", response_model=LessonOut, dependencies=[Depends(user_write_limit)])
async def start(body: StartIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Открыть урок. Тот же, что уже начат, — продолжить; другой — прежний закрывается, решённое в нём остаётся."""
    active = await _active(db, user, lock=True)
    if active and active.plan["topic"] == body.lesson_id:
        return _out(active)
    raw = await _call("topic_build", {"lesson_id": body.lesson_id, "attempts": await _receipts(db, user)})
    if active:
        _abandon(active)
    s = LearningSession(id=uuid.uuid4(), user_id=user.id, subject="math", mode=MODE, status="active", skills_before={},
                        plan={"topic": body.lesson_id, "title": str(raw["title"])[:200], "number": raw["number"],
                              **_pack(raw), "help": {}, "results": {}, "receipts": [], "position": {"step": 0}})
    db.add(s)
    await db.commit()
    return _out(s)


@router.put("/{id}/position", status_code=status.HTTP_204_NO_CONTENT)
async def save_position(id: uuid.UUID, body: Position, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Урок идёт только вперёд. Сохранения могут прийти не по порядку: место раньше записанного — опоздавшее, его пропускаем."""
    s = await _own(db, user, id)
    saved = s.plan["position"]
    if (body.step, body.index) > (saved["step"], saved.get("index", 0)):
        s.plan = {**s.plan, "position": body.model_dump()}
    await db.commit()


@router.post("/{id}/check", response_model=CheckOut, dependencies=[Depends(user_write_limit)])
async def check(id: uuid.UUID, body: CheckIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                key: uuid.UUID | None = Depends(idempotency.idempotency_key)):
    if key is not None and (saved := await idempotency.claim(db, user.id, key, "topic_lesson_check")) is not None:
        return CheckOut(**saved)
    s = await _own(db, user, id)
    task, token = _task(s, body.task_id)
    data, assessment = await engine_check(user, task, token["context"], s.plan["help"].get(task["id"]), body.answer, body.solution)
    correct = bool(data.get("correct"))
    before = s.plan["results"].get(task["id"])
    first_try = before["first_try"] if before else correct and not data.get("assisted")
    plan = {**s.plan, "results": {**s.plan["results"], task["id"]: {"first_try": first_try}}}
    if data.get("receipt"):
        plan["receipts"] = [*plan["receipts"], {"receipt": data["receipt"], "ts": _ms(datetime.now(timezone.utc))}]
    s.plan = plan
    db.add(attempt_row(user, task, plan["number"], token["branch"], body.answer, assessment, data,
                       session_id=s.id, session_block=BLOCK))
    out = CheckOut(correct=correct, assessment=assessment, verdict=str(data.get("verdict") or ""), first_try=first_try)
    if key is not None:
        await idempotency.remember(db, user.id, key, out.model_dump(mode="json"))
    await db.commit()
    return out


@router.post("/{id}/hint", response_model=HintOut, dependencies=[Depends(user_write_limit)])
async def hint(id: uuid.UUID, body: CheckIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _own(db, user, id)
    task, _ = _task(s, body.task_id)
    data = await _call("hint", {"task_id": task["id"], "solution": body.solution, "level": 0,
                                "answer": notation.for_engine(body.answer.strip(), notation.engine_kind(task))})
    if data.get("ai_used"):
        await ai_budget.record("hint", user.id)
    _set_help(s, task["id"], data.get("help_token"))
    await db.commit()
    return HintOut(hint=str(data.get("hint") or "")[:3000], lesson=rule_out(data.get("lesson")))


@router.post("/{id}/ask", response_model=PracticeAskOut, dependencies=[Depends(user_write_limit)])
async def ask(id: uuid.UUID, body: PracticeAskIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _own(db, user, id)
    task, token = _task(s, body.task_id)
    reply, help_token = await engine_ask(user, task["id"], token["context"], body)
    _set_help(s, task["id"], help_token)
    await db.commit()
    return PracticeAskOut(reply=reply)


@router.post("/{id}/abandon", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(user_write_limit)])
async def abandon(id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """«Выбрать другой урок»: урок закрывается без зачёта, решённые задания остаются в истории."""
    _abandon(await _own(db, user, id))
    await db.commit()


@router.post("/{id}/finish", response_model=FinishOut, dependencies=[Depends(user_write_limit)])
async def finish(id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Завершить урок. Счёт — по нашим записям: сколько заданий итоговой проверки решено с первой попытки. Дойти до
    итога, не ответив на его задания (или ни на одно, если итоговой проверки нет), нельзя."""
    s = await _own(db, user, id)
    results, final = s.plan["results"], [t["id"] for t in s.plan["lesson"]["final"]]
    if not results or any(t not in results for t in final):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Сначала реши задания урока до конца")
    out = FinishOut(correct=sum(results[t]["first_try"] for t in final), total=len(final))
    s.plan = {**_closed(s.plan), "outcome": "passed", **out.model_dump()}
    await finalize(db, user, s, datetime.now(timezone.utc))     # урок идёт в ритм недели, как и занятие
    return out
