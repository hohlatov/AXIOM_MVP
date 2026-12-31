"""
«Пятиминутка» — ежедневные 5 заданий (функция Б, docs/product/new-features.md): короткий ритуал, чтобы
возвращаться каждый день (метрики D1/D7 в отчёте пилота).

Набор фиксируется на местный день ученика (LearningSession mode="daily") и собирается без модели:
  1) до 2 похожих заданий на открытые ошибки (верный ответ через день закрывает ошибку обычным механизмом журнала);
     ошибка по карточке занятия «Пути» даёт карточку того же навыка (app/core/card_mistakes.py) — со следующего дня;
  2) до 2 заданий на повторение — темы, где ученик уверенно отвечал, но не возвращался неделю и больше;
  3) добор до 5 — номера ОГЭ 6–19 с самой низкой долей верных ответов (и ещё не решавшиеся).
Только задания с кратким ответом, которые проверяем сами. Серия — дни подряд с выполненной пятиминуткой.
"""
import asyncio
import logging
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.mistake_cards import check_card, record_card_answer, settle_daily
from app.api.v1.practice import _lesson as practice_lesson_out
from app.api.v1.progress import pick_analog_task
from app.api.v1.skills import solution_visual
from app.content.task_edits import active_task
from app.api.v1.trainer import record_answer
from app.core import ai_client, card_mistakes
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.knowledge import KnowledgeState
from app.models.progress import Mistake
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.practice import PracticeLessonOut, PracticeTaskOut

router = APIRouter(prefix="/daily", tags=["daily"])
logger = logging.getLogger("axiom.daily")

MODE = "daily"
SIZE = 5
MAX_MISTAKES = 2
MAX_REVIEW = 2
REVIEW_AFTER = timedelta(days=7)
REVIEW_ABILITY = 0.6
STREAK_LOOKBACK = 60
CARD_TIMEOUT = 6                    # секунд на подбор карточки: набор не должен ждать зависший сервис


class DailyTask(BaseModel):
    id: str
    source: str                         # oge | skills | bank | kb | generated | card — от него зависит, как рисовать рисунок
    reason: str                         # mistake | review | weak
    topic: str
    question: str
    options: list[str] | None
    oge_number: int | None
    visual: dict | None
    card: PracticeTaskOut | None = None # source="card": карточка занятия «Пути» вместо question/options/visual
    answered: bool | None = None        # None — ещё не отвечал; True/False — как ответил


class DailyOut(BaseModel):
    date: date
    tasks: list[DailyTask]
    done: int
    completed: bool
    streak: int                         # дней подряд с выполненной пятиминуткой


class DailyAnswerIn(BaseModel):
    task_id: str = Field(min_length=1, max_length=150)
    answer: str = Field(min_length=1, max_length=255)


class DailyAnswerOut(BaseModel):
    is_correct: bool
    correct_answer: str
    explanation: str
    # карточка: что не так и разбор по шагам; correct_answer и explanation у неё пустые
    verdict: str | None = None
    hint: str | None = None
    lesson: PracticeLessonOut | None = None
    xp_awarded: int
    mistakes_fixed: int
    done: int
    completed: bool
    streak: int


def local_today(user: User) -> date:
    try:
        tz = ZoneInfo(user.timezone or "Europe/Moscow")
    except Exception:
        tz = ZoneInfo("Europe/Moscow")
    return datetime.now(tz).date()


def eligible():
    """Задания, которые проверяем сами и решаем без общего контекста: краткий ответ, без развёрнутого решения."""
    return and_(active_task(), or_(
        and_(TrainerTask.source == "skills", TrainerTask.auto_check.is_(True)),
        and_(TrainerTask.source == "oge", TrainerTask.oge_number.between(6, 19), TrainerTask.context_key.is_(None)),
        TrainerTask.source.in_(("bank", "kb", "generated", "custom")),
    ))


def is_eligible(t: TrainerTask) -> bool:
    if t.disabled_at is not None:   # снято с выдачи командой
        return False
    if t.source == "skills":
        return bool(t.auto_check)
    if t.source == "oge":
        return t.oge_number is not None and 6 <= t.oge_number <= 19 and t.context_key is None
    return t.source in ("bank", "kb", "generated", "custom")


async def pick(db: AsyncSession, user: User) -> tuple[list[tuple[TrainerTask, str]], list[dict]]:
    """(задания нашего банка с причиной, похожие карточки) — вместе не больше SIZE."""
    now = datetime.now(timezone.utc)
    recent_ok = set((await db.scalars(select(TaskAttempt.task_id).where(
        TaskAttempt.user_id == user.id, TaskAttempt.is_correct.is_(True), TaskAttempt.created_at >= now - timedelta(days=3)))).all())
    chosen: list[tuple[TrainerTask, str]] = []
    cards: list[dict] = []
    taken: set[uuid.UUID] = set()

    def add(task: TrainerTask | None, reason: str) -> bool:
        if task and task.id not in taken and task.id not in recent_ok and is_eligible(task):
            chosen.append((task, reason))
            taken.add(task.id)
            return True
        return False

    # 1) Ошибки: похожее задание (та же тема/номер) — верный ответ через день закроет ошибку
    cards_down = False
    mistakes = (await db.execute(select(Mistake, TrainerTask).outerjoin(TrainerTask, TrainerTask.id == Mistake.task_id)
                                 .where(Mistake.user_id == user.id, Mistake.status != "fixed",
                                        or_(Mistake.card.is_(None), card_mistakes.ripe(user, now)))   # сегодняшнюю карточку сегодня не закрыть
                                 .order_by(Mistake.created_at))).all()
    for mistake, task in mistakes:
        if len(cards) + sum(r == "mistake" for _, r in chosen) >= MAX_MISTAKES:
            break
        if mistake.card is not None:
            if cards_down:
                continue
            before = card_mistakes.issued(mistake)
            try:
                repeat = await asyncio.wait_for(card_mistakes.pick_repeat(db, user, mistake), CARD_TIMEOUT)
            except ai_client.PracticeRejected as e:
                logger.warning("daily card rejected: %s", e)
                continue
            except (TimeoutError, ai_client.AIServiceError) as e:
                logger.warning("daily card: %r", e)
                cards_down = True                           # не ждём таймаут на каждую ошибку
                continue
            if repeat and (repeat := await card_mistakes.store_repeat(db, mistake, before, repeat)):
                cards.append({"card": repeat["card"], "ctx": repeat["ctx"], "mistake_id": str(mistake.id), "topic": mistake.topic, "number": mistake.number})
            continue
        add(await pick_analog_task(db, user, task), "mistake")

    # 2) Повторение: темы, где ученик был уверен, но давно не возвращался
    stale = (await db.scalars(select(KnowledgeState.topic).where(
        KnowledgeState.user_id == user.id, KnowledgeState.ability_score >= REVIEW_ABILITY,
        KnowledgeState.updated_at <= now - REVIEW_AFTER).order_by(KnowledgeState.updated_at).limit(MAX_REVIEW))).all()
    for topic in stale:
        options = (await db.scalars(select(TrainerTask).where(TrainerTask.topic == topic, eligible()).limit(30))).all()
        random.shuffle(options)
        for t in options:
            if add(t, "review"):
                break

    # 3) Слабые места: номера ОГЭ 6–19 с наименьшей долей верных (не решавшиеся — первыми)
    stats = dict((n, (ok or 0) / total) for n, ok, total in (await db.execute(
        select(TrainerTask.oge_number, func.sum(case((TaskAttempt.is_correct, 1), else_=0)), func.count())
        .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
        .where(TaskAttempt.user_id == user.id, TrainerTask.oge_number.between(6, 19))
        .group_by(TrainerTask.oge_number))).all())
    numbers = sorted(range(6, 20), key=lambda n: (stats.get(n, -1), random.random()))
    for n in numbers:
        if len(chosen) + len(cards) >= SIZE:
            break
        options = (await db.scalars(select(TrainerTask).where(TrainerTask.oge_number == n, eligible()).limit(40))).all()
        random.shuffle(options)
        for t in options:
            if add(t, "weak"):
                break
    return chosen[:SIZE - len(cards)], cards


async def _today_session(db: AsyncSession, user: User, today: date) -> LearningSession | None:
    rows = (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == MODE)
        .order_by(LearningSession.started_at.desc()).limit(3))).all()
    return next((s for s in rows if s.plan.get("date") == today.isoformat()), None)


async def streak(db: AsyncSession, user: User, today: date) -> int:
    done_days = {date.fromisoformat(s.plan["date"]) for s in (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == MODE, LearningSession.status == "completed")
        .order_by(LearningSession.started_at.desc()).limit(STREAK_LOOKBACK))).all() if s.plan.get("date")}
    day = today if today in done_days else today - timedelta(days=1)   # сегодня ещё не сделал — серия не рвётся
    n = 0
    while day in done_days:
        n += 1
        day -= timedelta(days=1)
    return n


async def _out(db: AsyncSession, user: User, session: LearningSession, today: date) -> DailyOut:
    cards = session.plan.get("cards", {})
    ids = [uuid.UUID(x) for x in session.plan["tasks"] if x not in cards]
    tasks = {t.id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.id.in_(ids)))).all()}
    answers = session.plan.get("answers", {})
    bank = {str(t.id): DailyTask(id=str(t.id), source=t.source, reason=session.plan["reasons"][str(t.id)], topic=t.topic, question=t.question,
                     options=t.options, oge_number=t.oge_number,
                     visual=None if solution_visual(t) else t.visual, answered=answers.get(str(t.id)))
            for i in ids if (t := tasks.get(i))}
    own = {key: DailyTask(id=key, source="card", reason=session.plan["reasons"][key], topic=c["topic"],
                          question=c["card"]["statement"], options=None, oge_number=c["number"], visual=None,
                          card=PracticeTaskOut.model_validate(c["card"]), answered=answers.get(key))
           for key, c in cards.items()}
    out = [t for key in session.plan["tasks"] if (t := bank.get(key) or own.get(key))]
    return DailyOut(date=today, tasks=out, done=len(answers), completed=session.status == "completed",
                    streak=await streak(db, user, today))


@router.get("", response_model=DailyOut)
async def today_set(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Пятиминутка на сегодня: собирается при первом открытии за день и дальше не меняется."""
    today = local_today(user)
    session = await _today_session(db, user, today)
    if session is None:
        chosen, cards = await pick(db, user)
        if not chosen and not cards:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задания для пятиминутки пока не загружены")
        session = LearningSession(user_id=user.id, subject="math", mode=MODE, plan={
            "date": today.isoformat(), "tasks": [*(c["card"]["id"] for c in cards), *(str(t.id) for t, _ in chosen)],
            "reasons": {**{c["card"]["id"]: "mistake" for c in cards}, **{str(t.id): r for t, r in chosen}},
            "cards": {c["card"]["id"]: c for c in cards}, "answers": {}})
        db.add(session)
        await db.commit()
        await db.refresh(session)
    return await _out(db, user, session, today)


async def _answer_card(db: AsyncSession, user: User, session: LearningSession, key: str, answer: str, today: date) -> DailyAnswerOut:
    """Ответ на похожую карточку: проверяет движок Валентины, остальное — как у заданий нашего банка. Проверить нельзя
    (сервис лежит или карточку сняли) — набор на сегодня короче: серия дней от чужого сервиса не зависит."""
    given = session.plan["cards"][key]
    gone = "Это задание больше не выдаём. Реши остальные."
    try:
        checked = await check_card(user, given, answer)
    except HTTPException as e:
        if e.status_code != status.HTTP_503_SERVICE_UNAVAILABLE:
            raise
        checked, gone = None, "Это задание сейчас не проверить. Оно осталось в журнале ошибок, а пока реши остальные."
    await db.refresh(session, with_for_update=True)     # двойное нажатие: второй ответ на ту же карточку не пишем
    if key not in session.plan["cards"] or key in session.plan.get("answers", {}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="На это задание ты уже ответил сегодня")
    mistake = await db.get(Mistake, uuid.UUID(given["mistake_id"]), with_for_update=True, populate_existing=True)
    if checked is None or mistake is None:
        settle_daily(session, key, None)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=gone)
    data, assessment = checked
    xp, fixed = await record_card_answer(db, user, mistake, given["card"], data, assessment, answer, MODE, session.id)
    correct = assessment == "correct"
    settle_daily(session, key, correct)
    await db.commit()
    return DailyAnswerOut(
        is_correct=correct, correct_answer="", explanation="", verdict=str(data.get("verdict") or "")[:1000],
        hint=str(data.get("hint") or "")[:3000], lesson=practice_lesson_out(data.get("lesson")),
        xp_awarded=xp, mistakes_fixed=fixed, done=len(session.plan["answers"]),
        completed=session.status == "completed", streak=await streak(db, user, today))


@router.post("/answer", response_model=DailyAnswerOut, dependencies=[Depends(user_write_limit)])
async def answer(payload: DailyAnswerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    today = local_today(user)
    session = await _today_session(db, user, today)
    key = payload.task_id
    if session is None or key not in session.plan["tasks"]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Этого задания нет в сегодняшней пятиминутке")
    if key in session.plan.get("answers", {}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="На это задание ты уже ответил сегодня")
    if key in session.plan.get("cards", {}):
        return await _answer_card(db, user, session, key, payload.answer, today)
    task = await db.get(TrainerTask, uuid.UUID(key))
    attempt, progress = await record_answer(db, user, task, payload.answer, session_id=session.id, block="daily")
    answers = {**session.plan.get("answers", {}), key: attempt.is_correct}
    session.plan = {**session.plan, "answers": answers}
    if len(answers) == len(session.plan["tasks"]):
        session.status = "completed"
        session.finished_at = datetime.now(timezone.utc)
    await db.commit()
    return DailyAnswerOut(
        is_correct=attempt.is_correct, correct_answer=task.correct_answer, explanation=task.explanation,
        xp_awarded=progress.xp_awarded, mistakes_fixed=progress.mistakes_fixed, done=len(answers),
        completed=session.status == "completed", streak=await streak(db, user, today))
