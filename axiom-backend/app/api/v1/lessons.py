"""
Занятие по теме — «Путь ученика», шаги 06–11. Заменяет «сессию План AXIOM»
(решение 22.09.2026: одна единица занятия вместо двух).

Занятие ведёт сервер: чек темы (4 задания) → развилка по результату → тренировка
тремя блоками по 5 с подстройкой сложности → контроль (3 задания, нужно 2) →
итог. Выходы: успех, частичный («Закончить»), зависание (3 ошибки подряд, после
смены подхода — «отложим»), обрыв (закрывается само через 24 часа).

Повторение (mode="review") — 5 заданий по освоенной теме; 4 верных подтверждают,
что знание держится, и отодвигают следующее повторение.

Состояние занятия лежит в LearningSession.plan (JSONB): это внутренняя структура
одного занятия, по ней не строятся запросы. Выданное задание запоминается в
plan["pending"] — ответ засчитывается только на него.
"""
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.mistake_cards import daily_with, settle_daily
from app.api.v1.practice import _lesson as practice_lesson_out, _task_out as practice_task_out
from app.api.v1.progress import active_seconds_today, card_answer_xp, xp_total
from app.api.v1.rhythm import compute_rhythm, local_now
from app.api.v1.trainer import record_answer, update_topic_knowledge
from app.content.kb_import import visible_clause
from app.core import ai_budget, ai_client, card_mistakes
from app.core import answer_notation as notation
from app.core import lesson as L
from app.core import lesson_cards as LC
from app.core import path as P
from app.core import progress as progress_rules
from app.core import rhythm as rhythm_rules
from app.core.config import settings
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.practice import PracticeAttempt, PracticeState
from app.models.progress import Mistake, XpEvent
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.learning import (
    BlockBreakOut, BranchOut, LessonActionIn, LessonAnswerOut, LessonBrief, LessonProgress, LessonStartIn,
    LessonAnswerIn, LessonStepOut, LessonSummaryOut, StageProgress, StuckOut, TopicLessonOut, WorkedExample,
)
from app.schemas.practice import PracticeTaskOut
from app.schemas.session import RhythmOut
from app.schemas.trainer import TrainerTaskOut

router = APIRouter(tags=["lessons"])
logger = logging.getLogger("axiom.lessons")

STALE_AFTER = timedelta(hours=24)
PLACEMENT_STALE_AFTER = timedelta(days=7)   # прерванная диагностика (решение 28.12.2026)
LESSON_MODES = ("lesson", "review")
XP_TOPIC_CHECK = 20
XP_LESSON_PASSED = 50


# --- Факты о темах и статусы пути --------------------------------------------------


async def topic_facts(db: AsyncSession, user: User, subject: str) -> dict[str, P.TopicFacts]:
    sessions = (await db.scalars(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.subject == subject)
        .order_by(LearningSession.started_at)
    )).all()
    active: set[str] = set()
    confirmations: dict[str, list[datetime]] = {}
    last_lesson: dict[str, LearningSession] = {}
    placement_scores: dict[str, int] = {}
    for s in sessions:
        plan = s.plan or {}
        if s.mode in LESSON_MODES:
            topic = plan.get("topic")
            if s.status == "active":
                active.add(topic)
            elif plan.get("outcome") in ("passed", "review_ok"):
                confirmations.setdefault(topic, []).append(s.finished_at or s.started_at)
            if s.mode == "lesson" and s.status != "active":
                last_lesson[topic] = s
        elif s.mode == "placement" and s.status == "completed" and plan.get("scores"):
            placement_scores = plan["scores"]  # последняя завершённая диагностика
    topics = {st.topic for st in P.PATHS.get(subject, ())}
    return {
        t: P.TopicFacts(
            active_lesson=t in active,
            resumable=t in last_lesson and _resumable(last_lesson[t]),
            confirmations=len(confirmations.get(t, [])),
            last_confirmed_at=max(confirmations[t]) if t in confirmations else None,
            placement_score=placement_scores.get(t),
        )
        for t in topics
    }


def _resumable(lesson: LearningSession) -> bool:
    """Частичный выход или обрыв посреди занятия — следующее занятие по теме
    продолжит с того же этапа, а ступень на пути остаётся «в работе»."""
    plan = lesson.plan or {}
    return plan.get("outcome") in ("partial", "abandoned") and plan.get("phase") not in (None, "done")


async def path_states(db: AsyncSession, user: User, subject: str, now: datetime) -> list[P.StepState]:
    return P.step_states(P.PATHS[subject], await topic_facts(db, user, subject), now)


def _step_for(subject: str, topic: str) -> P.Step | None:
    return next((s for s in P.PATHS.get(subject, ()) if s.topic == topic), None)


# --- Подбор заданий -------------------------------------------------------------------


async def pick_task(db: AsyncSession, user: User, subject: str, topic: str, difficulty: int,
                    exclude: set[str]) -> TrainerTask | None:
    """Задание темы нужной сложности: не встречалось в этом занятии, без незакрытой
    ошибки ученика (исправить ошибку можно только другим заданием). Сначала — ни
    разу не решавшиеся; если нужной сложности нет — ближайшая."""
    tasks = (await db.scalars(
        select(TrainerTask).where(TrainerTask.subject == subject, TrainerTask.topic == topic, visible_clause())
    )).all()
    unfixed = {str(t) for t in (await db.scalars(
        select(Mistake.task_id).where(Mistake.user_id == user.id, Mistake.status != "fixed")
    )).all()}
    attempted = {str(t) for t in (await db.scalars(
        select(TaskAttempt.task_id).where(TaskAttempt.user_id == user.id)
    )).all()}
    pool = [t for t in tasks if str(t.id) not in exclude and str(t.id) not in unfixed]
    if not pool:
        return None
    for fresh_only in (True, False):
        for delta in (0, 1, 2):
            candidates = [t for t in pool if abs(t.difficulty - difficulty) == delta
                          and (not fresh_only or str(t.id) not in attempted)]
            if candidates:
                return random.choice(candidates)
    return None


def _example(task: TrainerTask) -> WorkedExample:
    return WorkedExample(question=task.question, answer=task.correct_answer, explanation=task.explanation)


# --- Занятие по карточкам Валентины (app/core/lesson_cards.py) ----------------------------


def cards_enabled() -> bool:
    return settings.lesson_cards_enabled and not settings.ai_service_mock


async def _ai(path: str, payload: dict) -> dict:
    """Вызов её движка из занятия. Сбой — 503: состояние занятия не меняется, ученик повторит позже."""
    try:
        return await ai_client.practice(path, payload)
    except (ai_client.PracticeRejected, ai_client.AIServiceError) as e:
        logger.warning("lesson %s: %s", path, e)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=LC.UNAVAILABLE) from e


async def _card_history(db: AsyncSession, user: User, topic: str, number: int) -> tuple[list[str], list[str]]:
    """Её квитанции для выбора цели (практика по номеру и прошлые занятия по теме) и навыки прошлых уроков темы."""
    practice = [r for rs in (await db.scalars(select(PracticeState.receipts).where(
        PracticeState.user_id == user.id, PracticeState.number == number))).all() for r in (rs or [])]
    lessons = [s for s in (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode.in_(LESSON_MODES),
        LearningSession.plan["topic"].astext == topic).order_by(LearningSession.started_at))).all()
        if (s.plan or {}).get("source") == "cards"]
    receipts = [r for s in lessons for r in s.plan.get("receipts") or []]
    skills = list(dict.fromkeys(s.plan["skill_id"] for s in lessons if s.plan.get("skill_id")))
    return (practice + receipts)[-LC.MAX_RECEIPTS:], skills


async def _card_setup(db: AsyncSession, user: User, topic: str, number: int, review: bool = False) -> dict:
    """Цель урока из её движка по истории ученика. Сбой — HTTPException: занятие пойдёт на нашем банке."""
    receipts, skills = await _card_history(db, user, topic, number)
    goal = await _ai("lesson_target", {"number": number, "receipts": receipts})
    if not goal.get("skill_id"):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=LC.UNAVAILABLE)
    plan = LC.card_plan(number, goal)
    if review:
        plan["review_skills"] = skills[-5:] or [goal["skill_id"]]
    return plan


async def _recent_cards(db: AsyncSession, user: User, number: int) -> list[str]:
    """Карточки номера, которые ученик уже решал (практика и занятия): не повторять их без нужды."""
    return list((await db.scalars(select(PracticeAttempt.task_id).where(
        PracticeAttempt.user_id == user.id, PracticeAttempt.number == number)
        .order_by(PracticeAttempt.created_at.desc()).limit(100))).all())


async def _explain(db: AsyncSession, user: User, plan: dict, used: set[str], skill_id: str) -> dict:
    """Теория навыка и разобранный пример. Разобранная карточка больше не выдаётся заданием — решение уже видно.
    Похожую карточку, что ждёт ответа в «Пятиминутке» и журнале, примером не показываем: её решение — это ответ."""
    waiting = await card_mistakes.waiting_cards(db, user, plan["number"])
    data = await _ai("lesson_explain", {"number": plan["number"], "skill_id": skill_id,
                                        "seen": sorted({*used, *waiting})[-LC.MAX_SEEN:]})
    worked = data.get("worked") if isinstance(data.get("worked"), dict) else None
    if worked and worked.get("id") in waiting:      # seen у движка — пожелание, а не запрет
        worked = None
    if worked and worked.get("id"):
        used.add(str(worked["id"]))
        plan["used"] = sorted(used)
        await card_mistakes.remember_shown(db, user, plan["number"], skill_id, str(worked["id"]))
    return {"skill_id": skill_id, "theory": data.get("theory") if isinstance(data.get("theory"), dict) else None,
            "worked": worked}


def _explained(explain: dict | None) -> tuple[WorkedExample | None, object]:
    """(разобранный пример, теория) из сохранённого разбора; поля example/theory вычищает фильтр контрольной группы."""
    if not explain:
        return None, None
    w = explain.get("worked")
    example = WorkedExample(question=str(w.get("statement") or ""), answer=str(w.get("answer") or ""),
                            explanation=str(w.get("solution") or "")) if w else None
    return example, practice_lesson_out(explain.get("theory"))


async def _answer_times(db: AsyncSession, session: LearningSession) -> list[tuple[datetime, bool]]:
    """Ответы занятия из обоих источников: наш банк (task_attempts) и её карточки (practice_attempts). Диагностика по
    номерам ОГЭ (app/core/placement_oge.py) попыток не пишет — её ответы со временем лежат в плане сессии (верность
    известна только в итоге, здесь она не нужна)."""
    rows = [(a.created_at, a.is_correct) for a in await _attempts(db, session)]
    rows += [(t, a == "correct") for t, a in (await db.execute(select(
        PracticeAttempt.created_at, PracticeAttempt.assessment).where(PracticeAttempt.session_id == session.id))).all()]
    plan = session.plan or {}
    if session.mode == "placement" and plan.get("engine") == "oge":
        rows += [(datetime.fromisoformat(a["at"]), False) for a in plan.get("answers", []) if a.get("at")]
    return sorted(rows, key=lambda r: r[0])


# --- Состояние занятия -----------------------------------------------------------------


async def _attempts(db: AsyncSession, session: LearningSession) -> list[TaskAttempt]:
    return list((await db.scalars(
        select(TaskAttempt).where(TaskAttempt.session_id == session.id).order_by(TaskAttempt.created_at)
    )).all())


def _progress(plan: dict, active_seconds: int) -> LessonProgress:
    training = plan.get("training", {}).get("results", [])
    total_training = L.BLOCKS * L.BLOCK_SIZE
    return LessonProgress(
        check=StageProgress(done=len(plan.get("check", {}).get("results", [])), target=len(L.CHECK_DIFFICULTIES)),
        training=StageProgress(done=len(training), target=plan.get("training", {}).get("target", total_training)),
        block=min(len(training) // L.BLOCK_SIZE + 1, L.BLOCKS),
        blocks=L.BLOCKS,
        control=StageProgress(done=len(plan.get("control", {}).get("results", [])), target=len(L.CONTROL_DIFFICULTIES)),
        review=StageProgress(done=len(plan.get("review", {}).get("results", [])), target=len(L.REVIEW_DIFFICULTIES)),
        active_seconds=active_seconds,
    )


def _save(session: LearningSession, plan: dict) -> None:
    session.plan = plan  # новый объект — SQLAlchemy увидит изменение JSONB


async def _award(db: AsyncSession, user: User, session: LearningSession, amount: int, reason: str) -> None:
    db.add(XpEvent(user_id=user.id, amount=amount, reason=reason, session_id=session.id))


async def _check_xp_already_given(db: AsyncSession, user: User, topic: str, current: uuid.UUID) -> bool:
    lessons = (await db.scalars(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.mode == "lesson",
                                      LearningSession.id != current)
    )).all()
    return any((s.plan or {}).get("topic") == topic and (s.plan or {}).get("check_awarded") for s in lessons)


def _topic_lesson(plan: dict) -> TopicLessonOut | None:
    raw = plan.get("topic_lesson") if plan.get("source") == "cards" else None
    return TopicLessonOut.model_validate(raw) if raw else None


async def _serve(db: AsyncSession, user: User, session: LearningSession) -> LessonStepOut:
    """Следующий шаг занятия. Меняет plan (выданное задание, этап) и коммитит."""
    plan = dict(session.plan)
    topic = plan["topic"]
    used = set(plan.get("used", []))
    cards = plan.get("source") == "cards"
    active = progress_rules.active_seconds([t for t, _ in await _answer_times(db, session)])

    def out(phase: str, task: TrainerTask | dict | None = None, **extra) -> LessonStepOut:
        card = task if isinstance(task, dict) else None
        return LessonStepOut(id=session.id, topic=topic, mode=session.mode, phase=phase,
                             task=TrainerTaskOut.model_validate(task) if task is not None and card is None else None,
                             card=PracticeTaskOut(**{k: v for k, v in card.items() if k != "skill_id"}) if card else None,
                             skill=plan.get("skill") if cards else None,
                             progress=_progress(plan, active), outcome=plan.get("outcome"),
                             topic_lesson=_topic_lesson(plan), **extra)

    async def give_card(stage: str, difficulty: int) -> dict | None:
        pending = plan.get("pending")
        if pending and pending["stage"] == stage:
            return pending["card"]
        index = len((plan.get(stage) or {}).get("results", [])) if stage != "training" else 0
        skill, level, related = LC.pick(plan, stage, difficulty, index)
        request = {"number": plan["number"], "skill_id": skill, "level": level, "related": related,
                   "lesson_id": session.id.hex[:20]}
        recent = await _recent_cards(db, user, plan["number"])
        waiting = await card_mistakes.waiting_cards(db, user, plan["number"])
        raw, tried = None, None
        # сначала — карточки, которых ученик не видел нигде; кончились — можно из прошлых занятий, но не из этого.
        # Похожая карточка, что ждёт в «Пятиминутке» и журнале, — самая последняя очередь: иначе её решают дважды
        for ids in ([*recent, *used, *waiting], [*used, *waiting], [*used]):
            seen = sorted(list(dict.fromkeys(ids))[-LC.MAX_SEEN:])      # не влезает — забываем самое старое из прошлых занятий
            if seen == tried:
                continue
            tried = seen
            raw = (await _ai("lesson_card", {**request, "seen": seen})).get("task")
            if raw:
                break
        if not isinstance(raw, dict) or not raw.get("id"):
            return None
        card = practice_task_out(raw)
        used.add(card["id"])
        plan["used"] = sorted(used)
        plan["pending"] = {"task_id": card["id"], "stage": stage, "card": card, "ctx": raw.get("context_token")}
        return card

    async def give(stage: str, difficulty: int) -> TrainerTask | dict | None:
        if cards:
            return await give_card(stage, difficulty)
        pending = plan.get("pending")
        if pending and pending["stage"] == stage:
            # задание уже выдано и не отвечено (перезагрузили страницу) — отдаём его же
            return await db.get(TrainerTask, uuid.UUID(pending["task_id"]))
        task = await pick_task(db, user, session.subject, topic, difficulty, used)
        if task:
            used.add(str(task.id))
            plan["used"] = sorted(used)
            plan["pending"] = {"task_id": str(task.id), "stage": stage}
        return task

    async def done() -> LessonStepOut:
        plan["phase"] = "done"
        plan["pending"] = None
        _save(session, plan)
        await db.commit()
        return out("done")

    phase = plan["phase"]

    if phase == "done":
        return out("done")

    if phase == "review":
        results = plan["review"]["results"]
        if len(results) < len(L.REVIEW_DIFFICULTIES):
            task = await give("review", L.REVIEW_DIFFICULTIES[len(results)])
            if task:
                _save(session, plan)
                await db.commit()
                return out("review", task)
        correct = sum(1 for r in results if r)
        plan["outcome"] = "review_ok" if results and L.review_passed(correct) else "review_weak"
        return await done()

    if phase == "check":
        results = plan["check"]["results"]
        if len(results) < len(L.CHECK_DIFFICULTIES):
            task = await give("check", L.CHECK_DIFFICULTIES[len(results)])
            if task:
                _save(session, plan)
                await db.commit()
                return out("check", task)
        # задания кончились раньше — развилка по тому, что успели
        plan["phase"] = phase = "branch"
        plan["branch"] = L.branch_for(sum(1 for r in results if r), max(len(results), 1))

    if phase == "branch":
        kind = plan["branch"]
        results = plan["check"]["results"]
        correct, total = sum(1 for r in results if r), len(results)
        example = theory = None
        actions: list[str]
        if cards and kind in (L.ZERO, L.GAP):
            if kind == L.GAP:
                wrong = next((tid for tid, r in zip(plan["check"]["tasks"], results) if not r), None)
                skill = LC.check_skill_of(plan, wrong) if wrong else plan["skill_id"]
            else:
                skill = plan["skill_id"]
            if not plan.get("explain"):
                plan["explain"] = await _explain(db, user, plan, used, skill)
                plan["examples"] = [*plan.get("examples", []), skill]
            example, theory = _explained(plan["explain"])
            actions = (["intro_done"] + (["explain_again"] if len(plan["examples"]) < 2 else [])
                       if kind == L.ZERO else ["start_training"])
        elif kind == L.ZERO:
            ids = plan.setdefault("examples", [])
            if not ids:
                t = await pick_task(db, user, session.subject, topic, 1, used)
                if t:
                    ids.append(str(t.id))
                    used.add(str(t.id))
                    plan["used"] = sorted(used)
            if ids:
                example = _example(await db.get(TrainerTask, uuid.UUID(ids[-1])))
            actions = ["intro_done"] + (["explain_again"] if len(ids) < 2 else [])
        elif kind == L.GAP:
            wrong = next((tid for tid, r in zip(plan["check"]["tasks"], results) if not r), None)
            if wrong:
                example = _example(await db.get(TrainerTask, uuid.UUID(wrong)))
            actions = ["start_training"]
        else:
            actions = ["confirm", "train"]
        _save(session, plan)
        await db.commit()
        return out("branch", branch=BranchOut(
            kind=kind, score=correct, total=total,
            comment=L.check_comment(topic, correct, total, kind), example=example, actions=actions, theory=theory))

    if phase == "training":
        tr = plan["training"]
        results = tr["results"]
        target = tr.get("target", L.BLOCKS * L.BLOCK_SIZE)
        if len(results) >= target:
            plan["phase"] = phase = "control"
        else:
            completed_blocks = len(results) // L.BLOCK_SIZE
            if completed_blocks > tr["acked"]:
                block = results[(completed_blocks - 1) * L.BLOCK_SIZE: completed_blocks * L.BLOCK_SIZE]
                return out("block_break", block_break=BlockBreakOut(
                    block=completed_blocks, correct=sum(1 for r in block if r), total=len(block),
                    blocks_left=L.BLOCKS - completed_blocks, suggest_finish=active >= L.SUGGEST_FINISH_SECONDS))
            if L.is_stuck(tr["bad"]):
                example = theory = None
                if cards and tr.get("stuck_explain"):
                    example, theory = _explained(tr["stuck_explain"])
                elif tr.get("stuck_example"):
                    example = _example(await db.get(TrainerTask, uuid.UUID(tr["stuck_example"])))
                step = _step_for(session.subject, topic)
                facts = await topic_facts(db, user, session.subject)
                prereq = next((p for p in (step.prereqs if step else ()) if facts[p].confirmations == 0), None)
                return out("stuck", stuck=StuckOut(
                    can_explain_again=not tr.get("explain_used"), example=example, prereq=prereq, theory=theory))
            task = await give("training", tr["difficulty"])
            if task:
                _save(session, plan)
                await db.commit()
                return out("training", task)
            tr["target"] = len(results)  # тема исчерпана в банке — идём на контроль
            plan["phase"] = phase = "control"

    if phase == "control":
        results = plan.setdefault("control", {"results": []})["results"]
        if len(results) < len(L.CONTROL_DIFFICULTIES):
            task = await give("control", L.CONTROL_DIFFICULTIES[len(results)])
            if task:
                _save(session, plan)
                await db.commit()
                return out("control", task)
        correct = sum(1 for r in results if r)
        passed = len(results) == len(L.CONTROL_DIFFICULTIES) and L.control_passed(correct)
        plan["outcome"] = "passed" if passed else "control_failed"
        if passed and not plan.get("passed_awarded"):
            plan["passed_awarded"] = True
            await _award(db, user, session, XP_LESSON_PASSED, "lesson_passed")
        return await done()

    raise HTTPException(status_code=500, detail=f"Неизвестный этап занятия: {phase}")


# --- Завершение, итог, ленивое закрытие ---------------------------------------------------


async def finalize(db: AsyncSession, user: User, session: LearningSession, now: datetime,
                   default_outcome: str = "partial") -> None:
    times = await _answer_times(db, session)
    active = progress_rules.active_seconds([t for t, _ in times])
    plan = dict(session.plan or {})
    plan["pending"] = None
    if session.mode in LESSON_MODES and not plan.get("outcome"):
        plan["outcome"] = default_outcome
    session.active_seconds = active
    session.finished_at = now

    if not times:
        session.status = "abandoned"
        plan["not_counted_reason"] = "empty"
    else:
        session.status = "completed"
        plan["not_counted_reason"] = None
        if session.mode == "placement":
            plan["not_counted_reason"] = "placement"  # диагностика в ритм не идёт
            if "scores" not in plan:                  # закрыта по сроку без итога (finish_placement): брошена, не пройдена
                session.status = "abandoned"
        else:
            local_day = local_now(user, times[-1][0]).date()
            completed = plan.get("outcome") in ("passed", "review_ok")
            if not rhythm_rules.is_counted(active, completed):
                plan["not_counted_reason"] = "too_short"
            elif await db.scalar(select(LearningSession.id).where(
                LearningSession.user_id == user.id, LearningSession.counted.is_(True),
                LearningSession.counted_local_date == local_day,
            )):
                plan["not_counted_reason"] = "already_counted_today"
            else:
                session.counted = True
                session.counted_local_date = local_day
    _save(session, plan)
    await db.commit()


def _placement_answered(plan: dict) -> bool:
    """В диагностике отвечено на всё, осталось показать итог: по номерам ОГЭ — complete, в прежней — по числу ответов."""
    return bool(plan.get("complete")) or ("items" in plan and len(plan.get("results", [])) >= len(plan["items"]))


async def finalize_stale(db: AsyncSession, user: User, now: datetime) -> None:
    """Обрыв: занятие без активности 24 часа закрывается само, прогресс остаётся. Прерванная диагностика ждёт 7 дней,
    а пройденная до конца — сколько угодно: отметки тем и XP появляются только вместе с итогом (finish_placement)."""
    active = (await db.scalars(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.status == "active",
                                      LearningSession.mode != "topic_lesson")   # урок по теме ждёт ученика сколько угодно
    )).all()
    for session in active:
        is_placement = session.mode == "placement"
        if is_placement and _placement_answered(session.plan or {}):
            continue
        last = max((t for t, _ in await _answer_times(db, session)), default=None)
        if now - (last or session.started_at) > (PLACEMENT_STALE_AFTER if is_placement else STALE_AFTER):
            await finalize(db, user, session, now, default_outcome="abandoned")


async def _summary(db: AsyncSession, user: User, session: LearningSession, now: datetime) -> LessonSummaryOut:
    plan = session.plan
    attempts = await _attempts(db, session)
    times = await _answer_times(db, session)
    ids = [a.id for a in attempts]
    xp_filter = XpEvent.session_id == session.id
    if ids:
        xp_filter = or_(xp_filter, XpEvent.attempt_id.in_(ids))
    xp_earned = int(await db.scalar(select(func.coalesce(func.sum(XpEvent.amount), 0)).where(xp_filter)))
    total = await xp_total(db, user.id)
    level = progress_rules.level_for_xp(total).level

    states = await path_states(db, user, session.subject, now)
    after = next((s.status for s in states if s.topic == plan["topic"]), P.AVAILABLE)
    opened = await db.scalar(select(func.count()).select_from(Mistake).where(Mistake.attempt_id.in_(ids))) if ids else 0
    fixed = await db.scalar(select(func.count()).select_from(Mistake).where(Mistake.fixed_by_attempt_id.in_(ids))) if ids else 0
    cards = select(PracticeAttempt.id).where(PracticeAttempt.session_id == session.id)      # занятие по карточкам
    opened = (opened or 0) + (await db.scalar(select(func.count()).select_from(Mistake).where(
        Mistake.practice_attempt_id.in_(cards))) or 0)
    fixed = (fixed or 0) + (await db.scalar(select(func.count()).select_from(Mistake).where(
        Mistake.fixed_by_practice_attempt_id.in_(cards))) or 0)
    return LessonSummaryOut(
        id=session.id, topic=plan["topic"], mode=session.mode, outcome=plan.get("outcome") or "partial",
        status_before=plan.get("status_before", P.AVAILABLE), status_after=after,
        tasks_answered=len(times), correct_answers=sum(1 for _, ok in times if ok),
        xp_earned=xp_earned, active_minutes=round(session.active_seconds / 60),
        counted=session.counted, not_counted_reason=plan.get("not_counted_reason"),
        mistakes_opened=opened, mistakes_fixed=fixed,
        level=level, level_up=progress_rules.level_for_xp(total - xp_earned).level < level,
        postpone_to=plan.get("postpone_to"), next_topic=P.recommended_topic(states),
        rhythm=await compute_rhythm(db, user, now), topic_lesson=_topic_lesson(plan),
    )


# --- API ------------------------------------------------------------------------------------


async def _own(db: AsyncSession, user: User, lesson_id: uuid.UUID) -> LearningSession:
    session = await db.get(LearningSession, lesson_id)
    if not session or session.user_id != user.id or session.mode not in LESSON_MODES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Занятие не найдено")
    return session


def _require_active(session: LearningSession) -> None:
    if session.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Занятие уже завершено")


@router.post("/lessons", response_model=LessonStepOut, dependencies=[Depends(user_write_limit)])
async def start_lesson(payload: LessonStartIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Начать занятие или продолжить незаконченное. Одновременно открыто одно
    занятие: начатое по другой теме закрывается как частичное (прогресс сохранён)."""
    subject = "math"  # путь на W1 — только математика (решение 16.09.2026)
    if not _step_for(subject, payload.topic):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Такой ступени нет на пути")
    now = datetime.now(timezone.utc)
    await finalize_stale(db, user, now)

    active = (await db.scalars(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.status == "active",
                                      LearningSession.mode.in_(LESSON_MODES))
    )).all()
    for s in active:
        if s.plan.get("topic") == payload.topic and s.mode == payload.mode:
            return await _serve(db, user, s)
        await finalize(db, user, s, now)

    states = {s.topic: s for s in await path_states(db, user, subject, now)}
    before = states[payload.topic].status
    previous = await db.scalar(
        select(LearningSession).where(LearningSession.user_id == user.id, LearningSession.mode == "lesson",
                                      LearningSession.status != "active")
        .order_by(LearningSession.started_at.desc())
        .where(LearningSession.plan["topic"].astext == payload.topic).limit(1)
    )
    if payload.mode == "review" and before not in (P.MASTERED, P.REVIEW_DUE):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Повторение доступно для освоенных тем")
    plan: dict = {"topic": payload.topic, "status_before": before, "used": [], "pending": None, "outcome": None}
    number = LC.number_for(payload.topic) if cards_enabled() else None

    async def card_fields(review: bool = False) -> dict:
        """Тема на её карточках: цель урока из её движка. Сервис недоступен — занятие идёт на нашем банке."""
        if number is None:
            return {}
        try:
            return await _card_setup(db, user, payload.topic, number, review=review)
        except HTTPException:
            logger.warning("lesson %s: cards unavailable, using our bank", payload.topic)
            return {}

    resumable_cards = previous is not None and (previous.plan or {}).get("source") == "cards"
    if payload.mode == "review":
        plan.update(phase="review", review={"results": []})
        plan.update(await card_fields(review=True))
    elif previous is not None and _resumable(previous) and (cards_enabled() or not resumable_cards):
        # продолжаем с того этапа, где ученик остановился: чек, ветка и счётчики блоков сохраняются
        keys = ("phase", "check", "branch", "examples", "training", "control", "used") + (LC.CARRY if resumable_cards else ())
        carried = {k: previous.plan[k] for k in keys if k in previous.plan}
        plan.update(carried, resumed_from=str(previous.id), check_awarded=previous.plan.get("check_awarded", False))
    else:
        plan.update(phase="check", check={"results": [], "tasks": []}, branch=None,
                    training={"results": [], "acked": 0, "difficulty": 1, "ok": 0, "bad": 0,
                              "explain_used": False, "stuck_example": None})
        plan.update(await card_fields())
    session = LearningSession(id=uuid.uuid4(), user_id=user.id, subject=subject, mode=payload.mode,
                              status="active", plan=plan, skills_before={})
    db.add(session)
    await db.commit()
    return await _serve(db, user, session)


@router.get("/lessons/current", response_model=LessonBrief | None)
async def current_lesson(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await finalize_stale(db, user, datetime.now(timezone.utc))
    s = await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.status == "active", LearningSession.mode.in_(LESSON_MODES)))
    return LessonBrief(id=s.id, topic=s.plan["topic"], mode=s.mode, phase=s.plan["phase"], started_at=s.started_at) if s else None


@router.get("/lessons/{lesson_id}/next", response_model=LessonStepOut)
async def next_step(lesson_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await _own(db, user, lesson_id)
    _require_active(session)
    return await _serve(db, user, session)


async def _record_stage(db: AsyncSession, user: User, session: LearningSession, plan: dict, stage: str,
                        result: bool | None, is_correct: bool, task_id: str) -> None:
    """Ответ в план занятия: результаты этапа, развилка после чека, подстройка тренировки. Общее для обоих банков."""
    if stage == "check":
        plan["check"] = {"results": [*plan["check"]["results"], result], "tasks": [*plan["check"]["tasks"], task_id]}
        results = plan["check"]["results"]
        if len(results) == len(plan.get("check_plan") or L.CHECK_DIFFICULTIES):
            plan["phase"] = "branch"
            plan["branch"] = L.branch_for(sum(1 for r in results if r), len(results))
            if not await _check_xp_already_given(db, user, plan["topic"], session.id):
                plan["check_awarded"] = True
                await _award(db, user, session, XP_TOPIC_CHECK, "topic_check")
    elif stage == "training":
        tr = dict(plan["training"])
        tr["results"] = [*tr["results"], is_correct]
        a = L.adapt(tr["difficulty"], tr["ok"], tr["bad"], is_correct)
        tr.update(difficulty=a.difficulty, ok=a.streak_ok, bad=a.streak_bad)
        if plan.get("source") == "cards":
            tr = LC.after_training_answer(tr, is_correct, plan.get("prereq_skill"), plan["skill_id"])
        plan["training"] = tr
    elif stage == "control":
        plan["control"] = {"results": [*plan.get("control", {"results": []})["results"], is_correct]}
    elif stage == "review":
        plan["review"] = {"results": [*plan["review"]["results"], is_correct]}


async def _answer_card(db: AsyncSession, user: User, session: LearningSession, plan: dict,
                       payload: LessonAnswerIn) -> LessonAnswerOut:
    """Ответ на карточку её банка: проверяет её движок (по её context_token), попытку и XP пишем мы."""
    now = datetime.now(timezone.utc)
    level_before = progress_rules.level_for_xp(await xp_total(db, user.id)).level
    last = plan.get("last_answered")
    if payload.retry:
        # «Ещё раз» — только сразу после ошибки в тренировке и только один раз; после разбора верный ответ — «с помощью»
        if not (last and last["task_id"] == payload.card_id and last["stage"] == "training"
                and not last["correct"] and not last.get("retried") and last.get("card")):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Повторить можно только последнее задание один раз")
        card, ctx, help_token, stage = last["card"], last.get("ctx"), last.get("help"), "retry"
    else:
        pending = plan.get("pending")
        if not pending or pending["task_id"] != payload.card_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
        card, ctx, help_token, stage = pending["card"], pending.get("ctx"), None, pending["stage"]

    answer = (payload.answer or "").strip()
    if not answer and stage != "check":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Запиши ответ.")
    data: dict = {}
    if answer:      # «Не знаю» в чеке — честный сигнал, её движок не вызываем
        # Единое правило записи (гипотеза E1): неоднозначную запись уточняем, распознанную отдаём без «x =» и единиц
        kind = notation.engine_kind(card)
        notation.raise_if_ambiguous(notation.ambiguity(answer, kind))
        data = await _ai("check", {"task_id": card["id"], "answer": notation.for_engine(answer, kind),
                                   "context_token": ctx, "help_token": help_token})
        if data.get("ai_used"):
            await ai_budget.record("hint", user.id)
    # эта же карточка ждёт в «Пятиминутке» (новых не осталось) — второй раз её решать не нужно. Верность ответа в чеке
    # не раскрываем: карточку просто убираем из набора. Набор блокируем раньше ошибки — как в «Пятиминутке»
    daily_set = await daily_with(db, user, card["id"])
    correct = bool(data.get("correct"))
    if daily_set:
        settle_daily(daily_set, card["id"], None if stage == "check" else correct)
    assessment = data.get("assessment") if data.get("assessment") in ("correct", "partial", "incorrect") else (
        "incorrect" if answer else "skipped")
    xp = await card_answer_xp(db, user, card["id"], now, session.id) if correct and stage != "check" else 0
    attempt = PracticeAttempt(
        id=uuid.uuid4(), user_id=user.id, number=plan["number"], branch=plan.get("card_branch") or "", task_id=card["id"],
        task_text=str(card.get("statement") or "")[:300] or None, skill_id=card.get("skill_id"), difficulty=int(card.get("difficulty") or 1), answer=answer or "не знаю",
        assessment="correct" if correct else assessment, assisted=bool(data.get("assisted")),
        ai_used=bool(data.get("ai_used")), session_id=session.id, session_block=stage)
    db.add(attempt)
    # Журнал ошибок — как на нашем банке: чек только разведка, он не открывает и не закрывает
    mistake_id, fixed = None, 0
    if stage != "check":
        if correct:
            daily = progress_rules.daily_multiplier(await active_seconds_today(db, user, now))
            fixed, fix_xp = await card_mistakes.close_mistake(db, user, attempt, now, daily)
            xp += fix_xp
        else:
            mistake_id = await card_mistakes.open_mistake(db, user, attempt, card, session.subject, plan["topic"], now,
                                                          shown=plan.get("used", []))
    if data.get("receipt"):
        plan["receipts"] = [*plan.get("receipts", []), data["receipt"]][-LC.MAX_RECEIPTS:]
    await update_topic_knowledge(db, user, session.subject, plan["topic"], correct)

    if stage == "retry":
        plan["last_answered"] = {**last, "retried": True}
    else:
        plan["pending"] = None
        plan["last_answered"] = {"task_id": card["id"], "stage": stage, "correct": correct, "card": card, "ctx": ctx,
                                 "help": data.get("help_token")}
        await _record_stage(db, user, session, plan, stage, None if not answer else correct, correct, card["id"])

    _save(session, plan)
    await db.commit()
    total = await xp_total(db, user.id)
    level = progress_rules.level_for_xp(total).level
    hide = stage == "check"  # чек — разведка: верность и разбор не показываем
    return LessonAnswerOut(
        is_correct=None if hide else correct, correct_answer=None, explanation=None,
        xp_awarded=xp, xp_total=total, level=level, level_up=level > level_before,
        mistake_id=mistake_id, mistakes_fixed=fixed,
        verdict=None if hide else (str(data.get("verdict") or "")[:1000] or None),
        hint=None if hide else (str(data.get("hint") or "")[:3000] or None),
        lesson=None if hide else practice_lesson_out(data.get("lesson")),
    )


@router.post("/lessons/{lesson_id}/answer", response_model=LessonAnswerOut, dependencies=[Depends(user_write_limit)])
async def answer(lesson_id: uuid.UUID, payload: LessonAnswerIn,
                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await _own(db, user, lesson_id)
    _require_active(session)
    plan = dict(session.plan)
    if (plan.get("source") == "cards") != (payload.card_id is not None):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
    if plan.get("source") == "cards":
        return await _answer_card(db, user, session, plan, payload)
    task = await db.get(TrainerTask, payload.task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    level_before = progress_rules.level_for_xp(await xp_total(db, user.id)).level
    last = plan.get("last_answered")

    if payload.retry:
        # «Ещё раз» — только сразу после ошибки в тренировке и только один раз
        if not (last and last["task_id"] == str(task.id) and last["stage"] == "training"
                and not last["correct"] and not last.get("retried")):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Повторить можно только последнее задание один раз")
        attempt, progress = await record_answer(db, user, task, payload.answer, session_id=session.id, block="retry")
        plan["last_answered"] = {**last, "retried": True}
        stage = "retry"
    else:
        pending = plan.get("pending")
        if not pending or pending["task_id"] != str(task.id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это задание сейчас не выдано")
        stage = pending["stage"]
        scouting = stage == "check"
        attempt, progress = await record_answer(db, user, task, payload.answer, session_id=session.id,
                                                block=stage, with_progress=not scouting)
        result = None if payload.answer is None and scouting else attempt.is_correct
        plan["pending"] = None
        plan["last_answered"] = {"task_id": str(task.id), "stage": stage, "correct": attempt.is_correct}
        await _record_stage(db, user, session, plan, stage, result, attempt.is_correct, str(task.id))

    _save(session, plan)
    await db.commit()
    total = await xp_total(db, user.id)
    level = progress_rules.level_for_xp(total).level
    hide = stage == "check"  # чек — разведка: верность и ответ не показываем
    return LessonAnswerOut(
        is_correct=None if hide else attempt.is_correct,
        correct_answer=None if hide else task.correct_answer,
        explanation=None if hide else task.explanation,
        xp_awarded=progress.xp_awarded, xp_total=total, level=level, level_up=level > level_before,
        mistake_id=progress.mistake_id, mistakes_fixed=progress.mistakes_fixed,
        error_code=None if hide else progress.error_code,
        error_title=None if hide else progress.error_title,
        error_hint=None if hide else progress.error_hint,
    )


@router.post("/lessons/{lesson_id}/action", response_model=LessonStepOut, dependencies=[Depends(user_write_limit)])
async def action(lesson_id: uuid.UUID, payload: LessonActionIn,
                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    session = await _own(db, user, lesson_id)
    _require_active(session)
    plan = dict(session.plan)
    phase, act = plan["phase"], payload.action

    def conflict():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Это действие сейчас недоступно")

    if act == "skip_check":
        if phase != "check":
            conflict()
        # «Я эту тему совсем не знаю» — сразу к основам, без оставшихся заданий чека
        plan.update(phase="branch", branch=L.ZERO, pending=None)
    elif act in ("intro_done", "start_training", "train"):
        if phase != "branch" or (act == "train" and plan["branch"] != L.STRONG):
            conflict()
        tr = dict(plan["training"])
        tr["difficulty"] = L.training_start_difficulty(plan["branch"])
        plan.update(phase="training", training=tr)
    elif act == "confirm":
        if phase != "branch" or plan["branch"] != L.STRONG:
            conflict()
        plan.update(phase="control", control={"results": []})
    elif act == "explain_again" and plan.get("source") == "cards":
        used = set(plan.get("used", []))
        if phase == "branch" and plan["branch"] == L.ZERO and len(plan.get("examples", [])) < 2:
            plan["explain"] = await _explain(db, user, plan, used, plan["skill_id"])
            plan["examples"] = [*plan.get("examples", []), plan["skill_id"]]
        elif phase == "training" and L.is_stuck(plan["training"]["bad"]) and not plan["training"].get("explain_used"):
            tr = dict(plan["training"])
            tr.update(explain_used=True, stuck_explain=await _explain(db, user, plan, used, tr.get("focus") or plan["skill_id"]))
            plan["training"] = tr
        else:
            conflict()
    elif act == "explain_again":
        used = set(plan.get("used", []))
        if phase == "branch" and plan["branch"] == L.ZERO and len(plan.get("examples", [])) < 2:
            t = await pick_task(db, user, session.subject, plan["topic"], 1, used)
            if t:
                plan["examples"] = [*plan.get("examples", []), str(t.id)]
                plan["used"] = sorted(used | {str(t.id)})
        elif phase == "training" and L.is_stuck(plan["training"]["bad"]) and not plan["training"].get("explain_used"):
            t = await pick_task(db, user, session.subject, plan["topic"], 1, used)
            tr = dict(plan["training"])
            tr.update(explain_used=True, stuck_example=str(t.id) if t else None)
            plan["training"] = tr
            if t:
                plan["used"] = sorted(used | {str(t.id)})
        else:
            conflict()
    elif act == "keep_going":
        if phase != "training" or not L.is_stuck(plan["training"]["bad"]):
            conflict()
        tr = dict(plan["training"])
        tr.update(bad=0, ok=0, stuck_example=None, stuck_explain=None, focus=None, difficulty=max(1, tr["difficulty"] - 1))
        plan.update(training=tr, pending=None)
    elif act == "postpone":
        if phase != "training" or not L.is_stuck(plan["training"]["bad"]):
            conflict()
        step = _step_for(session.subject, plan["topic"])
        facts = await topic_facts(db, user, session.subject)
        prereq = next((p for p in (step.prereqs if step else ()) if facts[p].confirmations == 0), None)
        plan.update(outcome="stuck", postpone_to=prereq, phase="done", pending=None)
    elif act == "continue":
        tr = dict(plan.get("training", {}))
        if phase != "training" or len(tr.get("results", [])) // L.BLOCK_SIZE <= tr.get("acked", 0):
            conflict()
        tr["acked"] = len(tr["results"]) // L.BLOCK_SIZE
        plan["training"] = tr

    _save(session, plan)
    await db.commit()
    return await _serve(db, user, session)


@router.post("/lessons/{lesson_id}/finish", response_model=LessonSummaryOut, dependencies=[Depends(user_write_limit)])
async def finish(lesson_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Идемпотентно: повторный вызов для завершённого занятия возвращает тот же итог."""
    now = datetime.now(timezone.utc)
    session = await _own(db, user, lesson_id)
    if session.status == "active":
        await finalize(db, user, session, now)
    return await _summary(db, user, session, now)


@router.get("/progress/rhythm", response_model=RhythmOut)
async def read_rhythm(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    await finalize_stale(db, user, now)
    return await compute_rhythm(db, user, now)
