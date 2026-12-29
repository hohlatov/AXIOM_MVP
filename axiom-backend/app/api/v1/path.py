"""
«Путь» — главный экран ученика (шаг 03), цель (шаг 02) и входная диагностика
(шаги 04–05).

Диагностика честная и без ИИ-модели. С 22.11.2026 — по номерам 6–19 ОГЭ на движке Валентины
(app/core/placement_oge.py): 1–2 задания на номер, до 28, итог — уровень, ожидаемые баллы, риск по геометрии,
маршрут по номерам и отметки тем «Пути». Сид и ответы хранит наш сервер. Её сервис недоступен на старте или
OGE_PLACEMENT_ENABLED=false — прежняя диагностика (решение 22.09.2026): по два задания на ступень пути из нашего
банка. Верность ответов по ходу не показываем, «не знаю» — нормальный ответ.
Старый /diagnostics (заглушка ИИ-сервиса) интерфейсом больше не используется.
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.lessons import finalize, finalize_stale, path_states, pick_task
from app.api.v1.oge import task_out as oge_task_out
from app.api.v1.practice import _task_out as practice_card
from app.api.v1.trainer import record_answer
from app.core import ai_client
from app.core import answer_notation as notation
from app.core import path as P
from app.core import placement_oge as PO
from app.core.config import settings
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.progress import XpEvent
from app.models.session import LearningSession
from app.models.trainer import TrainerTask
from app.models.user import User
from app.schemas.learning import (
    GoalIn, GoalOut, PathOut, PathStepOut, PlacementAnswerIn, PlacementBrief, PlacementNumberOut, PlacementOgeOut,
    PlacementQuestionOut, PlacementResultOut, PlacementStepOut,
)
from app.schemas.practice import PracticeTaskOut
from app.schemas.trainer import TrainerTaskOut

log = logging.getLogger(__name__)

router = APIRouter(tags=["path"])

SUBJECT = "math"  # путь пока только по математике (решение 16.09.2026)
XP_PLACEMENT = 50
COMMENT_EVERY = 5


# --- Цель -------------------------------------------------------------------------


def _goal_out(user: User) -> GoalOut:
    days = [int(d) for d in user.study_days.split(",")] if user.study_days else []
    return GoalOut(goal_set=user.goal_set_at is not None, target_grade=user.target_grade,
                   rhythm_goal=user.rhythm_goal, study_days=days, exam_hint=P.EXAM_HINT)


@router.get("/progress/goal", response_model=GoalOut)
async def read_goal(user: User = Depends(get_current_user)):
    return _goal_out(user)


@router.put("/progress/goal", response_model=GoalOut)
async def set_goal(payload: GoalIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Три вопроса после регистрации. «Пропустить» тоже отмечает цель как
    заданную — со значениями по умолчанию, чтобы экран не появлялся снова."""
    if any(d not in range(7) for d in payload.study_days):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Дни недели задаются числами от 0 до 6")
    if not payload.skipped:
        user.target_grade = payload.target_grade
        if payload.rhythm_goal is not None:
            user.rhythm_goal = payload.rhythm_goal
        user.study_days = ",".join(str(d) for d in sorted(set(payload.study_days))) or None
    user.goal_set_at = datetime.now(timezone.utc)
    await db.commit()
    return _goal_out(user)


# --- Путь ------------------------------------------------------------------------


async def _active_placement(db: AsyncSession, user: User) -> LearningSession | None:
    return await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == "placement", LearningSession.status == "active"))


@router.get("/path", response_model=PathOut)
async def read_path(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    await finalize_stale(db, user, now)
    states = await path_states(db, user, SUBJECT, now)
    active = {s.plan.get("topic"): s.id for s in (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.status == "active",
        LearningSession.mode.in_(("lesson", "review"))))).all()}

    placement = await _active_placement(db, user)
    if placement and _is_oge(placement):
        brief = PlacementBrief(state="in_progress", answered=len(placement.plan.get("answers", [])), total=PO.MAX_QUESTIONS)
    elif placement:
        brief = PlacementBrief(state="in_progress", answered=len(placement.plan["results"]),
                               total=len(placement.plan["items"]))
    else:
        # «пройдена» — только если есть итог: зависшая и закрытая сама диагностика не считается
        finished = (await db.scalars(select(LearningSession).where(
            LearningSession.user_id == user.id, LearningSession.mode == "placement",
            LearningSession.status == "completed"))).all()
        done = any((f.plan or {}).get("scores") or (f.plan or {}).get("result") for f in finished)
        brief = PlacementBrief(state="done" if done else "none", answered=0, total=0)

    steps = []
    for order, (step, state) in enumerate(zip(P.PATHS[SUBJECT], states), start=1):
        steps.append(PathStepOut(
            topic=step.topic, order=order, minutes=step.minutes, blurb=step.blurb, status=state.status,
            reason=state.reason, missing_prereqs=list(state.missing_prereqs), placement=state.placement,
            active_lesson_id=active.get(step.topic),
        ))
    return PathOut(subject=SUBJECT, steps=steps, recommended_topic=P.recommended_topic(states),
                   placement=brief, exam_hint=P.EXAM_HINT)


# --- Входная диагностика ------------------------------------------------------------


def _remaining_minutes(plan: dict) -> int:
    left = len(plan["items"]) - len(plan["results"])
    return max(1, round(left * P.SECONDS_PER_TASK / 60)) if left else 0


async def _own_placement(db: AsyncSession, user: User, placement_id: uuid.UUID) -> LearningSession:
    s = await db.get(LearningSession, placement_id)
    if not s or s.user_id != user.id or s.mode != "placement":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Диагностика не найдена")
    return s


def _step_out(s: LearningSession, task: TrainerTask | None, comment: str | None) -> PlacementStepOut:
    plan = s.plan
    return PlacementStepOut(
        id=s.id, task=TrainerTaskOut.model_validate(task) if task else None,
        answered=len(plan["results"]), total=len(plan["items"]),
        remaining_minutes=_remaining_minutes(plan), comment=comment,
        done=len(plan["results"]) >= len(plan["items"]),
    )


# --- Диагностика по номерам ОГЭ (движок Валентины) ------------------------------------------------------------------


def _oge_placement_enabled() -> bool:
    return settings.oge_placement_enabled and not settings.ai_service_mock


def _is_oge(s: LearningSession) -> bool:
    return (s.plan or {}).get("engine") == PO.ENGINE


async def _engine(plan: dict, finish: bool = False) -> dict:
    """Шаг её диагностики: она воспроизводит выбор заданий по сиду и проверяет ответы. Сбой — 503, состояние не меняется."""
    payload = {"answers": PO.answers_for_engine(plan.get("answers", [])), "seed": plan.get("seed"),
               "version": plan.get("version"), "finish": finish}
    try:
        return await ai_client.practice("placement_step", payload)
    except ai_client.AIServiceError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Проверка сейчас недоступна. Ответы сохранены — попробуй через пару минут")
    except ai_client.PracticeRejected as e:   # её движок не принял историю: сменилась версия диагностики
        raise _Outdated(str(e)) from e


class _Outdated(Exception):
    pass


async def _close_outdated(db: AsyncSession, s: LearningSession) -> HTTPException:
    """Версия её диагностики сменилась посреди прохождения: старые ответы ей не воспроизвести — начинаем заново."""
    s.status, s.finished_at = "abandoned", datetime.now(timezone.utc)
    s.plan = {**s.plan, "not_counted_reason": "outdated"}
    await db.commit()
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Проверка обновилась. Начни её заново")


async def _question_out(db: AsyncSession, q: dict) -> PlacementQuestionOut:
    task = q.get("task") or {}
    oge = card = None
    if q.get("kind") == "oge":
        row = await db.scalar(select(TrainerTask).where(TrainerTask.source == "oge", TrainerTask.external_id == q.get("bank_key")))
        if row is not None:
            oge = oge_task_out(row)
        else:   # банк ещё не пересобран (scripts/export_oge.py): условие и варианты как у неё, без рисунка
            log.warning("placement: задания %s нет в банке ОГЭ", q.get("bank_key"))
            card = PracticeTaskOut(id=str(task.get("id") or q.get("id")), statement=str(task.get("condition") or ""), difficulty=2,
                                   options=[str(o)[:200] for o in task.get("options") or []][:8],
                                   unit_help=str(task.get("answer_format") or "")[:300])
    else:
        card = PracticeTaskOut(**{k: v for k, v in practice_card(task).items() if k != "skill_id"})
    progress = q.get("progress") or {}
    return PlacementQuestionOut(
        id=str(q["id"]), kind=str(q.get("kind")), number=int(q.get("number") or 0), number_title=str(q.get("number_title") or ""),
        reason=str(q.get("reason") or ""), oge=oge, card=card,
        number_index=int(progress.get("number_index") or 1), numbers_total=int(progress.get("numbers_total") or 14))


async def _oge_step_out(db: AsyncSession, s: LearningSession) -> PlacementStepOut:
    plan = s.plan
    answered = len(plan.get("answers", []))
    done = bool(plan.get("complete"))
    question = await _question_out(db, plan["question"]) if plan.get("question") and not done else None
    return PlacementStepOut(id=s.id, task=None, answered=answered, total=PO.MAX_QUESTIONS,
                            remaining_minutes=0 if done else PO.remaining_minutes(answered), comment=None,
                            done=done, question=question)


def _oge_result_out(s: LearningSession, plan: dict, xp_awarded: int) -> PlacementResultOut:
    result = plan.get("result") or {}
    scores = plan.get("scores") or {}
    strong, growth, _ = P.placement_summary(scores, P.PATHS[SUBJECT])
    practice = {int(x) for x in settings.practice_numbers.split(",") if x.strip().isdigit()}

    def number(x: dict) -> PlacementNumberOut:
        n = int(x.get("number") or 0)
        note = PO.NOT_CHECKED_NOTE if x.get("status") == "not_checked" else str(x.get("note") or "")
        return PlacementNumberOut(number=n, title=str(x.get("title") or ""), status=str(x.get("status") or ""),
                                  status_title=str(x.get("status_title") or ""), note=note,
                                  topic=PO.NUMBER_TOPIC.get(n), practice=n in practice)

    oge = PlacementOgeOut(
        level=str((result.get("level") or {}).get("title") or ""), expected_points=float(result.get("expected_points") or 0),
        max_points=int(result.get("max_points") or 0), checked_numbers=int(result.get("checked_numbers") or 0),
        geometry_risk=PO.geometry_risk(result), summary=PO.summary(result),
        route=[number(x) for x in result.get("route") or []], numbers=[number(x) for x in result.get("numbers") or []])
    return PlacementResultOut(id=s.id, scores=scores, strong=strong, growth=growth, comment=oge.summary,
                              xp_awarded=xp_awarded, oge=oge)


async def _start_oge_placement(db: AsyncSession, user: User) -> LearningSession | None:
    try:
        data = await ai_client.practice("placement_step", {"answers": [], "finish": False})
    except (ai_client.AIServiceError, ai_client.PracticeRejected) as e:
        log.warning("placement: движок Валентины недоступен, прежняя диагностика: %s", e)
        return None
    if not data.get("question") or not isinstance(data.get("seed"), int):
        return None
    s = LearningSession(id=uuid.uuid4(), user_id=user.id, subject=SUBJECT, mode="placement", status="active",
                        plan={"engine": PO.ENGINE, "seed": data["seed"], "version": data.get("version"), "answers": [],
                              "question": data["question"], "complete": False},
                        skills_before={})
    db.add(s)
    await db.commit()
    return s


async def _placement_engine_answer(db: AsyncSession, q: dict, typed: str) -> str:
    """Единое правило записи (гипотеза E1): неоднозначную запись — 422 на уточнение, распознанную — в её движок без
    «x =» и единиц. Вид ответа: у карточки-пробы — её answer_type, у задания ОГЭ — по эталону в нашем банке
    (её публичное задание эталона не содержит). Варианты ответа или нет задания в банке — запись как есть."""
    if not typed:
        return typed
    task = q.get("task") or {}
    if q.get("kind") != "oge":
        kind = notation.engine_kind(task)
        notation.raise_if_ambiguous(notation.ambiguity(typed, kind))
        return notation.for_engine(typed, kind)
    if task.get("options"):
        return typed
    correct = await db.scalar(select(TrainerTask.correct_answer).where(
        TrainerTask.source == "oge", TrainerTask.external_id == q.get("bank_key")))
    ref = notation.reference(correct) if correct else None
    if ref is None:
        return typed
    kind = notation.NUMBER if len(ref.values) == 1 else notation.NUMBER_SET
    notation.raise_if_ambiguous(notation.ambiguity(typed, kind, len(ref.values)))
    return notation.for_engine(typed, kind, ref)


async def _answer_oge(db: AsyncSession, s: LearningSession, payload: PlacementAnswerIn) -> PlacementStepOut:
    plan = dict(s.plan)
    q = plan.get("question")
    if plan.get("complete") or not q or payload.question_id != q.get("id"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
    typed = (payload.answer or "").strip()
    answer = await _placement_engine_answer(db, q, typed)
    answers = [*plan.get("answers", []), {"question_id": q["id"], "answer": answer, "typed": typed,
                                          "number": q.get("number"), "at": datetime.now(timezone.utc).isoformat()}]
    try:
        data = await _engine({**plan, "answers": answers})
    except _Outdated:
        raise await _close_outdated(db, s)
    plan.update(answers=answers, question=data.get("question"), complete=bool(data.get("complete")))
    if plan["complete"]:
        plan["result"] = data.get("result")
    s.plan = plan
    await db.commit()
    return await _oge_step_out(db, s)


@router.post("/placement", response_model=PlacementStepOut, dependencies=[Depends(user_write_limit)])
async def start_placement(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Начать входную диагностику или продолжить прерванную."""
    await finalize_stale(db, user, datetime.now(timezone.utc))
    existing = await _active_placement(db, user)
    if existing:
        return await next_placement(existing.id, user, db)
    if _oge_placement_enabled():
        s = await _start_oge_placement(db, user)
        if s is not None:
            return await _oge_step_out(db, s)

    items: list[str] = []
    for step in P.PATHS[SUBJECT]:
        for difficulty in P.PLACEMENT_DIFFICULTIES:
            task = await pick_task(db, user, SUBJECT, step.topic, difficulty, set(items))
            if task:
                items.append(str(task.id))
    if not items:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Для диагностики пока нет заданий")
    s = LearningSession(id=uuid.uuid4(), user_id=user.id, subject=SUBJECT, mode="placement", status="active",
                        plan={"items": items, "results": []}, skills_before={})
    db.add(s)
    await db.commit()
    return await next_placement(s.id, user, db)


@router.get("/placement/{placement_id}/next", response_model=PlacementStepOut)
async def next_placement(placement_id: uuid.UUID, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    s = await _own_placement(db, user, placement_id)
    if _is_oge(s):
        return await _oge_step_out(db, s)
    plan = s.plan
    n = len(plan["results"])
    task = await db.get(TrainerTask, uuid.UUID(plan["items"][n])) if n < len(plan["items"]) else None
    comment = None
    if n and n % COMMENT_EVERY == 0 and task is not None:
        comment = P.placement_running_comment(sum(1 for r in plan["results"] if r), n)
    return _step_out(s, task, comment)


@router.post("/placement/{placement_id}/answer", response_model=PlacementStepOut, dependencies=[Depends(user_write_limit)])
async def answer_placement(placement_id: uuid.UUID, payload: PlacementAnswerIn,
                           user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _own_placement(db, user, placement_id)
    if s.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Диагностика уже завершена")
    if _is_oge(s):
        return await _answer_oge(db, s, payload)
    if payload.task_id is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
    plan = dict(s.plan)
    n = len(plan["results"])
    if n >= len(plan["items"]) or plan["items"][n] != str(payload.task_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
    task = await db.get(TrainerTask, payload.task_id)
    # Разведка: ни XP за ответ, ни ошибок в журнал; карта навыков получает честный сигнал
    attempt, _ = await record_answer(db, user, task, payload.answer, session_id=s.id, block="placement",
                                     with_progress=False)
    plan["results"] = [*plan["results"], None if payload.answer is None else attempt.is_correct]
    s.plan = plan
    await db.commit()
    return await next_placement(s.id, user, db)


@router.post("/placement/{placement_id}/finish", response_model=PlacementResultOut, dependencies=[Depends(user_write_limit)])
async def finish_placement(placement_id: uuid.UUID, user: User = Depends(get_current_user),
                           db: AsyncSession = Depends(get_db)):
    """Итог диагностики: по каждой ступени 0–2 верных, сильные стороны, точки роста.
    Прерванная на середине диагностика тоже даёт результат — по отвеченным ступеням, а по номерам ОГЭ — по законченным
    номерам; пока не закончен ни один — 409, проверка остаётся открытой.
    Идемпотентно: 50 XP начисляются один раз за всю историю ученика.
    Закрытая без итога (по сроку или из-за смены версии) — 409: пустой итог выглядел бы как настоящий."""
    s = await _own_placement(db, user, placement_id)
    plan = dict(s.plan)
    if s.status != "active" and "scores" not in plan:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Эта проверка закрыта без итога. Начни её заново")
    xp_awarded = 0
    if _is_oge(s):
        if s.status == "active":
            finished = PO.finished_answers(plan)
            if not finished:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                    detail="Пока не проверен ни один номер. Продолжи проверку")
            try:
                result = plan.get("result") or (await _engine({**plan, "answers": finished}, finish=True)).get("result") or {}
            except _Outdated:
                raise await _close_outdated(db, s)
            plan["result"], plan["scores"] = result, PO.topic_scores(result)
            if plan.get("complete") and not await db.scalar(select(XpEvent.id).where(
                    XpEvent.user_id == user.id, XpEvent.reason == "placement_done").limit(1)):
                db.add(XpEvent(user_id=user.id, amount=XP_PLACEMENT, reason="placement_done", session_id=s.id))
                xp_awarded = XP_PLACEMENT
            s.plan = plan
            await finalize(db, user, s, datetime.now(timezone.utc))
        return _oge_result_out(s, plan, xp_awarded)
    if s.status == "active":
        tasks = {str(t.id): t for t in (await db.scalars(
            select(TrainerTask).where(TrainerTask.id.in_([uuid.UUID(i) for i in plan["items"]]))
        )).all()}
        scores: dict[str, int] = {}
        for task_id, result in zip(plan["items"], plan["results"]):
            topic = tasks[task_id].topic
            scores[topic] = scores.get(topic, 0) + (1 if result else 0)
        plan["scores"] = scores
        complete = len(plan["results"]) >= len(plan["items"])
        if complete and not await db.scalar(select(XpEvent.id).where(
                XpEvent.user_id == user.id, XpEvent.reason == "placement_done").limit(1)):
            db.add(XpEvent(user_id=user.id, amount=XP_PLACEMENT, reason="placement_done", session_id=s.id))
            xp_awarded = XP_PLACEMENT
        s.plan = plan
        await finalize(db, user, s, datetime.now(timezone.utc))
    strong, growth, comment = P.placement_summary(plan.get("scores", {}), P.PATHS[SUBJECT])
    return PlacementResultOut(id=s.id, scores=plan.get("scores", {}), strong=strong, growth=growth,
                              comment=comment, xp_awarded=xp_awarded)

