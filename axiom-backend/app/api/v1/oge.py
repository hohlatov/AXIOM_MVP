"""
«Варианты ОГЭ»: полный вариант части 1 и тренировка по номерам (docs/architecture/valentina-ui-migration.md, фаза 1).

Банк — задания Валентины (source="oge", app/content/oge_import.py). В отличие от её сервиса прогресс хранится у нас:
ответ записывается той же функцией, что и в практике (попытка, XP, журнал ошибок, карта навыков), а вариант —
учебной сессией mode="oge_variant", поэтому его можно продолжить с другого устройства и он попадает в метрики.
"""
import json
import logging
import re
import random
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.progress import pick_analog_task, xp_total
from app.api.v1.trainer import record_answer
from app.core import ai_budget, ai_client
from app.content.task_edits import active_task
from app.core import progress as rules
from app.core.config import settings
from app.core.error_match import match_error
from app.core.experiment import help_guard
from app.core import idempotency, oge_variant
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.session import LearningSession
from app.models.trainer import OgeContext, OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.oge import (
    OgeAnswerIn, OgeAnswerOut, OgeBlockOut, OgeCatalogOut, OgeContextOut, OgeGradeIn, OgeGradeOut, OgeHintIn, OgeHintOut,
    OgeTogetherIn, OgeTogetherOut,
    OgeNumberOut,
    OgeNumberTasksOut, OgeReviewItem, OgeReviewOut, OgeSolutionIn, OgeSolutionOut, OgeStructural, OgeSubmissionOut, OgeTaskOut, OgeVariantOut, OgeWork,
)

router = APIRouter(prefix="/oge", tags=["oge"])
logger = logging.getLogger("axiom.oge")

SOURCE = "oge"
MODE = oge_variant.MODE
PART1 = range(1, 20)
PART2 = range(20, 26)
VARIANT = range(1, 26)
MAX_WORK_BYTES = 200_000   # шаги + график + построение; редакторы Валентины дают десятки килобайт


def require_oge() -> None:
    if not settings.oge_tasks_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Варианты ОГЭ пока недоступны")


def answer_format(task: TrainerTask) -> str | None:
    """Подсказка формата для №13 (интервалы) — как у Валентины: показывает форму записи, не раскрывая ответа."""
    if task.oge_number != 13:
        return None
    answer = task.correct_answer
    if "∪" in answer:
        return "Пример записи: (-∞; -2] ∪ [3; +∞)"
    if any(ch in answer for ch in "()[]"):
        return "Пример записи: (1/2; 3,5)"
    return "Пример записи: 2,5 или 5/2. Несколько чисел через ;"


def task_out(t: TrainerTask) -> OgeTaskOut:
    criteria = (t.grading or {}).get("grading_focus") if t.oge_number in PART2 else None
    return OgeTaskOut(id=t.id, number=t.oge_number, topic=t.topic, subtopic=t.subtopic_title, difficulty=t.difficulty,
                      question=t.question, options=t.options, visual=t.visual, answer_format=answer_format(t),
                      context_key=t.context_key, criteria=criteria)


def context_out(c: OgeContext) -> OgeContextOut:
    return OgeContextOut(key=c.key, topic=c.topic, subtopic=c.subtopic, text=c.text, images=c.images, table=c.table)


async def _oge_task(db: AsyncSession, task_id: uuid.UUID) -> TrainerTask:
    task = await db.get(TrainerTask, task_id)
    if not task or task.source != SOURCE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    return task


@router.get("/catalog", response_model=OgeCatalogOut, dependencies=[Depends(require_oge)])
async def catalog(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(TrainerTask.oge_number, func.min(TrainerTask.topic), func.count())
        .where(TrainerTask.source == SOURCE, active_task()).group_by(TrainerTask.oge_number).order_by(TrainerTask.oge_number)
    )).all()
    numbers = [OgeNumberOut(number=n, title=title, count=count) for n, title, count in rows if n in VARIANT]
    return OgeCatalogOut(numbers=numbers, part2_available=any(n.number in PART2 for n in numbers))


@router.get("/numbers/{number}", response_model=OgeNumberTasksOut, dependencies=[Depends(require_oge)])
async def tasks_by_number(number: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Тренировка по номеру 6–25: все варианты этого номера, в постоянном порядке банка."""
    if not 6 <= number <= 25:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Задания 1–5 решаются блоком с общим условием")
    tasks = (await db.scalars(
        select(TrainerTask).where(TrainerTask.source == SOURCE, TrainerTask.oge_number == number, active_task())
        .order_by(TrainerTask.difficulty, TrainerTask.external_id)
    )).all()
    return OgeNumberTasksOut(number=number, tasks=[task_out(t) for t in tasks])


@router.get("/tasks/{task_id}/similar", response_model=OgeTaskOut | None, dependencies=[Depends(require_oge)])
async def similar_task(task_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Похожее задание вместо повтора того же: после показанного решения верный ответ проверял бы память. Подбор — как
    в журнале ошибок. None — похожих нет: у заданий 1–5 общее условие."""
    task = await _oge_task(db, task_id)
    if task.oge_number in PART2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Похожие задания есть только для заданий с кратким ответом")
    similar = await pick_analog_task(db, user, task)
    return task_out(similar) if similar else None


@router.get("/blocks", response_model=list[OgeBlockOut], dependencies=[Depends(require_oge)])
async def blocks(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Задания 1–5: практико-ориентированные блоки с общим условием.

    К одному условию в банке бывает по 3–4 варианта каждого номера («Мобильная связь», «Печи»). Показывать их подряд
    нельзя: ученик видит четыре «задания 1» и не понимает, что решать. Поэтому условие с вариантами делится на наборы,
    как на экзамене: в каждом по одному заданию на номер (i-й набор берёт i-й вариант, у номеров с меньшим числом
    вариантов они повторяются по кругу)."""
    contexts = (await db.scalars(select(OgeContext).order_by(OgeContext.subtopic, OgeContext.key))).all()
    tasks = (await db.scalars(
        select(TrainerTask).where(TrainerTask.source == SOURCE, TrainerTask.context_key.is_not(None), active_task())
        .order_by(TrainerTask.oge_number, TrainerTask.external_id)
    )).all()
    by_ctx: dict[str, dict[int, list[TrainerTask]]] = defaultdict(lambda: defaultdict(list))
    for t in tasks:
        by_ctx[t.context_key][t.oge_number].append(t)
    out = []
    for c in contexts:
        numbers = by_ctx.get(c.key)
        if not numbers:
            continue
        for i in range(max(len(v) for v in numbers.values())):
            out.append(OgeBlockOut(context=context_out(c),
                                   tasks=[task_out(numbers[n][i % len(numbers[n])]) for n in sorted(numbers)]))
    return out


_max_score = oge_variant.max_score


def _solution(task: TrainerTask) -> str:
    """Что показываем как решение: в части 2 — образец."""
    return ((task.grading or {}).get("reference_solution") if task.oge_number in PART2 else None) or task.explanation


async def _variant_out(db: AsyncSession, session: LearningSession) -> OgeVariantOut:
    plan = session.plan
    numbers = sorted(int(n) for n in plan["tasks"])        # варианты до фазы 2 — только 1–19
    ids = [uuid.UUID(plan["tasks"][str(n)]) for n in numbers]
    tasks = {t.id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.id.in_(ids)))).all()}
    context = await db.get(OgeContext, plan["context"])
    answers = plan.get("answers", {})
    part2 = plan.get("part2", {})
    by_number = {tasks[i].oge_number: tasks[i] for i in ids}
    full_part2 = [int(n) for n, s in part2.items() if s is not None and s >= _max_score(by_number[int(n)])]
    points = sum(1 for ok in answers.values() if ok) + sum(s for s in part2.values() if s)
    return OgeVariantOut(
        id=session.id, context=context_out(context), tasks=[task_out(tasks[i]) for i in ids],
        solved=sorted([int(n) for n, ok in answers.items() if ok] + full_part2),
        answered=sorted({*(int(n) for n in answers), *(int(n) for n in part2)}),
        total=len(numbers), points=points, max_points=sum(_max_score(t) for t in tasks.values()),
        part2={n: s for n, s in part2.items()},
        no_point={str(n): why for n in numbers if (why := oge_variant.no_point(plan, by_number[n]))}, finished=session.status != "active",
    )


@router.post("/variants", response_model=OgeVariantOut, dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def new_variant(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Новый вариант ОГЭ: случайный полный блок 1–5 и по одному случайному заданию 6–25.
    Незаконченный прошлый вариант закрывается — одновременно идёт только один."""
    # блок 1–5 со снятым с выдачи заданием в новый вариант не берём: в варианте не хватило бы номера
    broken = set((await db.scalars(select(TrainerTask.context_key).where(
        TrainerTask.source == SOURCE, TrainerTask.context_key.is_not(None), TrainerTask.disabled_at.is_not(None)))).all())
    contexts = [c for c in (await db.scalars(select(OgeContext).where(OgeContext.complete.is_(True)))).all()
                if c.key not in broken]
    if not contexts:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Банк вариантов не загружен")
    context = random.choice(contexts)
    pool = defaultdict(list)
    for t in (await db.scalars(select(TrainerTask).where(TrainerTask.source == SOURCE, active_task()))).all():
        if t.oge_number in VARIANT and (t.oge_number > 5 or t.context_key == context.key):
            pool[t.oge_number].append(t)
    missing = [n for n in VARIANT if not pool[n]]
    if missing:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"В банке нет заданий № {missing}")

    now = datetime.now(timezone.utc)
    previous = await oge_variant.active_variant(db, user.id)
    if previous:
        previous.status, previous.finished_at = "abandoned", now
    session = LearningSession(
        id=uuid.uuid4(), user_id=user.id, subject="math", mode=MODE, status="active", started_at=now,
        plan={"context": context.key, "tasks": {str(n): str(random.choice(pool[n]).id) for n in VARIANT},
              "answers": {}, "part2": {}, "seen": {}},
    )
    db.add(session)
    await db.commit()
    return await _variant_out(db, session)


@router.get("/variants/current", response_model=OgeVariantOut | None, dependencies=[Depends(require_oge)])
async def current_variant(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await oge_variant.active_variant(db, user.id)
    return await _variant_out(db, session) if session else None


class VariantSummary(BaseModel):
    id: uuid.UUID
    finished_at: datetime | None
    points: int
    solved: list[int]


class VariantHistoryOut(BaseModel):
    variants: list[VariantSummary]          # завершённые, новые сверху (до 12)
    delta: int | None                       # последний минус предыдущий
    gained: list[int]                       # номера, решённые в последнем и не решённые в предыдущем
    lost: list[int]
    mock_due: bool                          # месяц без завершённого варианта — пора на пробник (growth-features R2)


def _summary(s: LearningSession) -> VariantSummary:
    answers = s.plan.get("answers", {})
    part2 = s.plan.get("part2", {})
    solved = sorted([int(n) for n, ok in answers.items() if ok] + [int(n) for n, sc in part2.items() if sc and sc >= 2])
    return VariantSummary(id=s.id, finished_at=s.finished_at, solved=solved,
                          points=sum(1 for ok in answers.values() if ok) + sum(sc for sc in part2.values() if sc))


@router.get("/variants/history", response_model=VariantHistoryOut, dependencies=[Depends(require_oge)])
async def variant_history(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """«Было → стало» по пробникам (growth-features R2): рост баллов и номеров между двумя последними вариантами."""
    sessions = (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == MODE, LearningSession.status == "completed")
        .order_by(LearningSession.finished_at.desc()).limit(12))).all()
    items = [_summary(s) for s in sessions]
    last, prev = (items + [None, None])[:2]
    now = datetime.now(timezone.utc)
    return VariantHistoryOut(
        variants=items, delta=last.points - prev.points if last and prev else None,
        gained=sorted(set(last.solved) - set(prev.solved)) if last and prev else [],
        lost=sorted(set(prev.solved) - set(last.solved)) if last and prev else [],
        mock_due=not last or not last.finished_at or now - last.finished_at > timedelta(days=30),
    )


@router.post("/variants/{variant_id}/finish", response_model=OgeVariantOut,
             dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def finish_variant(variant_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await db.get(LearningSession, variant_id)
    if not session or session.user_id != user.id or session.mode != MODE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Вариант не найден")
    if session.status == "active":
        session.status, session.finished_at = "completed", datetime.now(timezone.utc)
        await db.commit()
    return await _variant_out(db, session)


@router.post("/variants/{variant_id}/solution", response_model=OgeSolutionOut,
             dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def open_solution(variant_id: uuid.UUID, payload: OgeSolutionIn, user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
    """Решение задания идущего варианта — после первого ответа. С этого момента новый ответ балла не даёт."""
    session = await db.get(LearningSession, variant_id, with_for_update=True)
    if not session or session.user_id != user.id or session.mode != MODE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Вариант не найден")
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Вариант завершён, решения есть в разборе")
    plan, num = session.plan, str(payload.number)
    if num not in plan["tasks"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    task = await db.get(TrainerTask, uuid.UUID(plan["tasks"][num]))
    if num not in plan.get("answers", {}) and num not in plan.get("part2", {}) and not oge_variant.solution_open(plan, task):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Решение откроется после первого ответа")
    session.plan = oge_variant.with_seen(plan, task)
    out = OgeSolutionOut(correct_answer=task.correct_answer, explanation=_solution(task),
                         no_point=oge_variant.no_point(session.plan, task))
    await db.commit()
    return out


def _review_item(task: TrainerTask, plan: dict, attempt: TaskAttempt | None) -> OgeReviewItem:
    answers, part2 = plan.get("answers", {}), plan.get("part2", {})
    num, max_score = str(task.oge_number), _max_score(task)
    score, your_answer, error = None, None, None
    if task.oge_number in PART2:
        score = part2.get(num)
        if num not in part2:
            state = "skipped"
        elif score is None:
            state = "ungraded"
        else:
            state = "correct" if score >= max_score else "partial" if score > 0 else "wrong"
    else:
        state = "skipped" if num not in answers else "correct" if answers[num] else "wrong"
        score = 1 if state == "correct" else 0
        if attempt:
            your_answer = attempt.submitted_answer
            error = None if attempt.is_correct else match_error(task.error_hints, your_answer)
    return OgeReviewItem(
        task=task_out(task), status=state, your_answer=your_answer, correct_answer=task.correct_answer,
        explanation=_solution(task), error_title=error.title if error else None, error_hint=error.hint if error else None,
        score=score, max_score=max_score, no_point=oge_variant.no_point(plan, task), retryable=task.disabled_at is None,
    )


@router.get("/variants/{variant_id}/review", response_model=OgeReviewOut, dependencies=[Depends(require_oge)])
async def review_variant(variant_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Разбор завершённого варианта: что ответил ученик, что верно и как решать. Пока вариант идёт, ответы не отдаём."""
    session = await db.get(LearningSession, variant_id)
    if not session or session.user_id != user.id or session.mode != MODE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Вариант не найден")
    if session.status != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Разбор откроется после завершения варианта")

    plan = session.plan
    ids = [uuid.UUID(plan["tasks"][n]) for n in sorted(plan["tasks"], key=int)]
    tasks = {t.id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.id.in_(ids)))).all()}
    attempts: dict[uuid.UUID, TaskAttempt] = {}
    for a in (await db.scalars(select(TaskAttempt).where(TaskAttempt.user_id == user.id, TaskAttempt.session_id == session.id)
                               .order_by(TaskAttempt.created_at))).all():
        task = tasks.get(a.task_id)
        num = str(task.oge_number) if task else ""
        if plan.get("answers", {}).get(num):
            # номер засчитан — «свой ответ» верный
            if a.is_correct or a.task_id not in attempts:
                attempts[a.task_id] = a
            continue
        # не засчитан — последний ответ до просмотра решения, а в заданиях с выбором первый: по нему и нет балла
        seen = plan.get("seen", {}).get(num)
        if a.is_correct or (seen and a.created_at >= datetime.fromisoformat(seen)):
            continue
        if not (task and task.options and a.task_id in attempts):
            attempts[a.task_id] = a
    context = await db.get(OgeContext, plan["context"])
    return OgeReviewOut(
        id=session.id, context=context_out(context),
        items=[_review_item(tasks[i], plan, attempts.get(i)) for i in ids],
    )


@router.post("/answer", response_model=OgeAnswerOut, dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def answer(payload: OgeAnswerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                 key: uuid.UUID | None = Depends(idempotency.idempotency_key)):
    """Ответ на задание ОГЭ — из варианта или из тренировки по номерам. В варианте балл даёт только
    самостоятельный ответ (app/core/oge_variant.py); решать дальше можно, но решение приходит отдельным запросом.

    Idempotency-Key: повтор того же ответа после обрыва (ответ сервера не дошёл) получает сохранённый ответ и не
    записывается второй раз (гипотеза E3, app/core/idempotency.py)."""
    if key is not None and (saved := await idempotency.claim(db, user.id, key, "oge_answer")) is not None:
        return OgeAnswerOut(**saved)
    task = await _oge_task(db, payload.task_id)
    if task.oge_number in PART2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Задания 20–25 проверяются развёрнутым решением")
    session = None
    if payload.variant_id:
        # блокировка: одновременные ответ и просмотр решения не должны затереть отметки друг друга в plan
        session = await db.get(LearningSession, payload.variant_id, with_for_update=True)
        if (not session or session.user_id != user.id or session.mode != MODE or session.status != "active"
                or session.plan["tasks"].get(str(task.oge_number)) != str(task.id)):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание не из текущего варианта")
    else:
        await oge_variant.mark_solution_seen(db, user.id, task)   # в тренировке решение приходит вместе с результатом

    level_before = rules.level_for_xp(await xp_total(db, user.id)).level
    attempt, progress = await record_answer(db, user, task, payload.answer, session_id=session.id if session else None,
                                            block="oge")
    solved = counted = why = None
    hidden = False
    if session:
        answers = dict(session.plan.get("answers", {}))
        num = str(task.oge_number)
        answers[num] = bool(answers.get(num)) or (attempt.is_correct and not oge_variant.no_point(session.plan, task))
        session.plan = {**session.plan, "answers": answers}   # новый dict: JSONB отслеживается по присваиванию
        solved = sum(1 for ok in answers.values() if ok)
        counted, why = answers[num], oge_variant.no_point(session.plan, task)
        hidden = not oge_variant.solution_open(session.plan, task)

    level_after = rules.level_for_xp(await xp_total(db, user.id))   # до commit: ответ сохраняется при ключе
    out = OgeAnswerOut(
        is_correct=attempt.is_correct, correct_answer="" if hidden else task.correct_answer,
        explanation="" if hidden else task.explanation,
        xp_awarded=progress.xp_awarded, xp_total=level_after.xp_total, level=level_after.level,
        level_up=level_after.level > level_before, mistake_id=progress.mistake_id, mistakes_fixed=progress.mistakes_fixed,
        error_code=progress.error_code, error_title=progress.error_title, error_hint=progress.error_hint,
        variant_solved=solved, counted=counted, no_point=why, solution_hidden=hidden,
    )
    if key is not None:
        await idempotency.remember(db, user.id, key, out.model_dump(mode="json"))
    await db.commit()
    return out


# --- Подсказки 1–4 (фаза 4) ------------------------------------------------------------------------------------------

async def _hint_task(db: AsyncSession, task: TrainerTask) -> dict:
    """Задание для подсказки в формате её банка: условие (с вариантами ответа), тема, эталон, общий контекст 1–5."""
    condition = task.question
    if task.options:
        condition += "\nВарианты ответа: " + "; ".join(f"{i}) {o}" for i, o in enumerate(task.options, 1))
    payload = {"task_number": task.oge_number, "condition": condition, "topic": task.topic,
               "subtopic": task.subtopic_title, "solution": task.explanation, "answer": task.correct_answer}
    if task.context_key:
        ctx = await db.get(OgeContext, task.context_key)
        if ctx:
            payload["_context_block"] = {"context": {"text": ctx.text}}
    return payload


@router.post("/hint", response_model=OgeHintOut, dependencies=[Depends(require_oge), help_guard(), Depends(user_write_limit)])
async def hint(payload: OgeHintIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Подсказка к заданию 1–19 — как у Валентины: уровень растёт с числом ошибок ученика на этом задании
    (1 — направление мысли, 2 — следующий шаг, 3 — первый существенный шаг, 4 — полный разбор). Ученик может задать
    вопрос. Модель — в рамках дневного бюджета; без неё или сверх лимита — её шаблонные подсказки того же уровня."""
    task = await _oge_task(db, payload.task_id)
    if task.oge_number in PART2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Подсказки есть только для заданий 1–19")
    rows = (await db.execute(select(TaskAttempt.submitted_answer, TaskAttempt.is_correct)
                             .where(TaskAttempt.user_id == user.id, TaskAttempt.task_id == task.id)
                             .order_by(TaskAttempt.created_at))).all()
    attempts = [{"answer": a, "correct": ok} for a, ok in rows]
    mistakes = sum(1 for a in attempts if not a["correct"])
    task_payload = await _hint_task(db, task)

    if not ai_client.skills_use_model():
        return OgeHintOut(**ai_client.local_hint(task_payload, mistakes))
    denied, _ = await ai_budget.take("hint", user.id)
    if denied:
        return OgeHintOut(**ai_client.local_hint(task_payload, mistakes))
    try:
        result = await ai_client.task_hint(task_payload, attempts, [q[:500] for q in payload.questions], payload.question)
    except ai_client.AIServiceError:
        await ai_budget.refund("hint", user.id)
        logger.warning("hint: AI service unavailable, local hint")
        return OgeHintOut(**ai_client.local_hint(task_payload, mistakes))
    if not result["ai_used"]:
        await ai_budget.refund("hint", user.id)
    elif (task.oge_number == ai_client.STATEMENTS_NUMBER and ai_client.hint_level(mistakes) < 4
          and ai_client.reveals_statements(result["hint"])):
        # билет не возвращаем: модель уже вызвана
        logger.warning("hint: statements answer revealed, replaced")
        return OgeHintOut(**ai_client.local_hint(task_payload, mistakes))
    elif ai_client.hint_level(mistakes) >= 4:   # полный разбор модели; шаблоны ответа не раскрывают
        await oge_variant.mark_solution_seen(db, user.id, task)
        await db.commit()
    return OgeHintOut(**result)


# --- «Решаем вместе»: пошаговый разбор 1–19 ---------------------------------------------------------------------------

SAFE_REPLY = "Ты почти у цели. Сделай последний шаг сам и впиши ответ в поле."


def reveals_answer(reply: str, correct: str) -> bool:
    """Предохранитель: модель не должна называть итоговый ответ. Ловим явные формы «ответ: 2», «x = 2», «равно 2»,
    а не любое вхождение числа — в условии и шагах те же числа встречаются постоянно."""
    value = re.sub(r"[\s$]", "", correct.replace("{,}", ",")).rstrip(".")
    if not value:
        return False
    text = re.sub(r"[\s$]", "", reply.replace("{,}", ",")).lower()
    pattern = r"(ответ\w*[:—-]?|=|равн\w*)" + re.escape(value.lower()) + r"(?!\d|[,.]\d)"
    return re.search(pattern, text) is not None


@router.post("/together", response_model=OgeTogetherOut, dependencies=[Depends(require_oge), help_guard(), Depends(user_write_limit)])
async def together(payload: OgeTogetherIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """«Решаем вместе»: ИИ ведёт к решению вопросами, проверяет каждый шаг ученика, ответ не называет.
    Каждый шаг — вызов модели в рамках дневного бюджета; без модели — подсказки-шаблоны по числу шагов."""
    task = await _oge_task(db, payload.task_id)
    if task.oge_number in PART2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Пошаговый разбор есть только для заданий 1–19")
    task_payload = await _hint_task(db, task)
    dialog = [m.model_dump() for m in payload.dialog]
    students = sum(1 for m in dialog if m["role"] == "student")
    local = OgeTogetherOut(reply="Подсказка: " + ai_client.local_hint(task_payload, students + 1)["hint"])
    if not ai_client.skills_use_model():
        return local
    denied, _ = await ai_budget.take("together", user.id)
    if denied:
        return local
    try:
        result = await ai_client.together_turn(task_payload, dialog)
    except ai_client.AIServiceError:
        await ai_budget.refund("together", user.id)
        logger.warning("together: AI service unavailable, local hint")
        return local
    if not result["done"] and reveals_answer(result["reply"], task.correct_answer):
        logger.warning("together: reply revealed the answer, replaced")
        result["reply"] = SAFE_REPLY
    return OgeTogetherOut(**result, ai_used=True)


# --- Часть 2: развёрнутое решение ------------------------------------------------------------------------------------

# Почему проверка прошла без модели, если бюджет на сегодня не дал вызвать её (app/core/ai_budget.py).
BUDGET_VERDICTS = {
    "user": "Решение сохранено. Сегодня ты уже проверил {limit} решений, это дневной лимит автопроверки. "
            "Сравни своё решение с образцом по критериям, завтра проверка снова заработает.",
    "global": "Решение сохранено. Автопроверка на сегодня закончилась. Сравни своё решение с образцом по критериям, "
              "завтра проверка снова заработает.",
    "unavailable": "Решение сохранено. Автопроверка сейчас недоступна. Сравни своё решение с образцом по критериям.",
}

def _grading_task(task: TrainerTask) -> dict:
    """Задание для проверки в сервисе Валентины: публичная часть + закрытые эталоны (в её формате банка)."""
    return {**(task.grading or {}), "task_number": task.oge_number, "condition": task.question, "topic": task.topic,
            "subtopic": task.subtopic_title, "solution": task.explanation}


def strip_nul(value):
    """Postgres не хранит символ U+0000 ни в тексте, ни в JSONB («unsupported Unicode escape sequence») — а он бывает в
    ответе модели и во вставленном учеником тексте. Без чистки сохранение решения падало с 500 (14.10, №22 в e2e)."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {k: strip_nul(v) for k, v in value.items()}
    if isinstance(value, list):
        return [strip_nul(v) for v in value]
    return value


def _grade_out(result: dict, task: TrainerTask) -> OgeGradeOut:
    result = strip_nul(result)
    structural = result.get("structural_check") or {}
    return OgeGradeOut(
        score=result.get("score"), max_score=int(result.get("max_score") or _max_score(task)),
        ai_used=bool(result.get("ai_used")), verdict=str(result.get("verdict") or ""),
        strengths=[str(x) for x in result.get("strengths") or []][:4], issues=[str(x) for x in result.get("issues") or []][:4],
        next_step=str(result.get("next_step") or ""),
        structural=OgeStructural(status=str(structural.get("status") or "not_applicable"),
                                 findings=[str(x) for x in structural.get("findings") or []][:6]),
        reference_solution=(task.grading or {}).get("reference_solution"),
    )


@router.post("/grade", response_model=OgeGradeOut, dependencies=[Depends(require_oge), Depends(user_write_limit)])
async def grade(payload: OgeGradeIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Проверка развёрнутого решения 20–25 через сервис Валентины (POST /api/grade/task).
    Структурная проверка графика и построения работает всегда; балл ставит модель, без неё score=None — тогда ученик
    сверяется с образцом по критериям, а попытка не засчитывается ни верной, ни неверной."""
    task = await _oge_task(db, payload.task_id)
    if task.oge_number not in PART2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Развёрнутое решение только для заданий 20–25")
    work = strip_nul(payload.work.model_dump())
    if len(json.dumps(work, ensure_ascii=False).encode("utf-8")) > MAX_WORK_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Решение слишком большое")
    session = None
    if payload.variant_id:
        session = await db.get(LearningSession, payload.variant_id)
        if (not session or session.user_id != user.id or session.mode != MODE or session.status != "active"
                or session.plan["tasks"].get(str(task.oge_number)) != str(task.id)):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание не из текущего варианта")

    # до вызова модели: образец, открытый во время проверки, уже отправленному решению не помеха
    closed = bool(session and oge_variant.no_point(session.plan, task))
    grading_task = _grading_task(task)
    paid = ai_client.grading_uses_model()
    denied, used = await ai_budget.take("oge_grade", user.id) if paid else (None, 0)
    if denied:
        result = ai_client.ungraded(grading_task, BUDGET_VERDICTS[denied].format(limit=ai_budget.user_limit("oge_grade")))
    else:
        try:
            result = await ai_client.grade_extended(grading_task, {"solution": {"steps": work["steps"]},
                                                                   "graph": work["graph"], "geometry": work["geometry"]})
        except ai_client.AIGradeRejected as e:
            if paid:
                await ai_budget.refund("oge_grade", user.id)
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
        except ai_client.AIServiceError:
            if paid:
                await ai_budget.refund("oge_grade", user.id)
            logger.warning("grade: AI service unavailable")
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                detail="Проверка сейчас недоступна. Решение сохранено, попробуй через минуту.")
        if paid and not result.get("ai_used"):   # сервис ответил без модели — денег это не стоило
            await ai_budget.refund("oge_grade", user.id)
            used -= 1
    # Модель отвечает секунды — вариант блокируем только теперь и берём свежие отметки
    if session:
        await db.refresh(session, with_for_update=True)
    else:
        await oge_variant.mark_solution_seen(db, user.id, task)
    out = _grade_out(result, task)
    if paid and denied != "unavailable":
        out.ai_checks_left = max(0, await ai_budget.limit_for("oge_grade", user.id) - used)

    db.add(OgeSubmission(user_id=user.id, task_id=task.id, session_id=session.id if session else None, work=work,
                         result=out.model_dump(mode="json", exclude={"ai_checks_left"}), score=out.score, max_score=out.max_score, ai_used=out.ai_used))
    if out.score is not None:
        # Оценённое решение — попытка для карты навыков. XP — только за полный балл; в журнал ошибок 20–25 не пишем:
        # его «аналог» решается коротким ответом, а здесь нужен развёрнутый — разбор идёт по образцу и критериям.
        full = out.score >= out.max_score
        _, progress = await record_answer(db, user, task, "[развёрнутое решение]", session_id=session.id if session else None,
                                          block="oge", is_correct=full, with_progress=full)
        out.xp_awarded = progress.xp_awarded
    if session:
        part2 = dict(session.plan.get("part2", {}))
        key = str(task.oge_number)
        best = part2.get(key)
        # образец уже открыт — новая оценка балл не поднимает
        score = 0 if out.score is not None and closed else out.score
        part2[key] = score if best is None else (max(best, score) if score is not None else best)
        session.plan = {**session.plan, "part2": part2}
    await db.commit()
    if session:
        out.variant_points = (await _variant_out(db, session)).points
        out.variant_score = session.plan["part2"][str(task.oge_number)]
        out.no_point = oge_variant.no_point(session.plan, task)
        _hide_reference(out, session, task)
    return out


def _hide_reference(out: OgeGradeOut, session: LearningSession, task: TrainerTask) -> None:
    """Образец задания идущего варианта — только по кнопке: после него балл не растёт. Сохранено решение с образцом."""
    if out.reference_solution and not oge_variant.solution_open(session.plan, task):
        out.reference_solution, out.solution_hidden = None, True


@router.get("/tasks/{task_id}/submission", response_model=OgeSubmissionOut | None, dependencies=[Depends(require_oge)])
async def last_submission(task_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Последнее решение ученика по заданию — чтобы вернуться к нему с другого устройства."""
    row = await db.scalar(select(OgeSubmission).where(OgeSubmission.user_id == user.id, OgeSubmission.task_id == task_id)
                          .order_by(OgeSubmission.created_at.desc()).limit(1))
    if not row:
        return None
    result = OgeGradeOut(**row.result)
    task = await db.get(TrainerTask, task_id)
    if task and (session := await oge_variant.running_with_task(db, user.id, task)):
        _hide_reference(result, session, task)
    return OgeSubmissionOut(work=OgeWork(**row.work), result=result)
