"""
Метрики пилота для оператора (docs/product/pilot-metrics.md): работает ли адаптивная траектория у первых учеников.

Считается из учебных таблиц, а не из событий браузера: попытка ученика (task_attempts) — единый след всех видов
практики (занятие, тренажёр, варианты ОГЭ, навыки, «Пятиминутка»), его не теряют блокировщики и закрытые вкладки.
Только агрегаты — ни почт, ни id: страница для решений о продукте, не для слежки за конкретным учеником.

Доступ — почтам из ADMIN_EMAILS; остальным эндпоинт отвечает 404, как будто его нет. Тестовые аккаунты
(METRICS_EXCLUDE_EMAIL_SUFFIX, по умолчанию @example.com: e2e, демо) и сами админы в выборку не попадают.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from statistics import median
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import progress as rules
from app.core.admin import Staff, require_permission, staff_ids
from app.core.config import settings
from app.db.session import get_db
from app.core.lesson_cards import CARD_TOPICS
from app.models.knowledge import KnowledgeState
from app.models.practice import PracticeAttempt
from app.models.progress import Mistake
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["admin"])

LESSON_BLOCKS = {"warmup", "focus", "fix"}
CURVE_BUCKETS = [(1, 5), (6, 10), (11, 20), (21, None)]   # номер попытки ученика в теме
WEEKS = 8


@dataclass(frozen=True)
class Student:
    id: uuid.UUID
    created_at: datetime
    goal_set_at: datetime | None


@dataclass(frozen=True)
class Attempt:
    user_id: uuid.UUID
    at: datetime
    correct: bool
    block: str | None
    topic: str


@dataclass(frozen=True)
class MistakeRow:
    user_id: uuid.UUID
    created_at: datetime
    fixed_at: datetime | None


@dataclass(frozen=True)
class Knowledge:
    user_id: uuid.UUID
    topic: str
    ability: float
    attempts: int


def is_excluded(email: str | None) -> bool:
    """Тестовые аккаунты (e2e, демо, нагрузочный тест). Сотрудники исключаются отдельно — по роли (staff_ids)."""
    suffix = settings.metrics_exclude_email_suffix.strip().lower()
    return bool(email and suffix and email.lower().endswith(suffix))


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _block(block: str | None) -> str:
    if block is None or block == "journal":     # похожая карточка из журнала — как похожее задание нашего банка
        return "trainer"
    return "lesson" if block in LESSON_BLOCKS else block


def _returned(student: Student, attempts: list[Attempt], start: timedelta, end: timedelta, now: datetime) -> bool | None:
    """Была ли попытка в окне [регистрация + start, регистрация + end). None — окно ещё не закончилось."""
    if student.created_at + end > now:
        return None
    lo, hi = student.created_at + start, student.created_at + end
    return any(lo <= a.at < hi for a in attempts)


def build_metrics(students: list[Student], attempts: list[Attempt], mistakes: list[MistakeRow],
                  knowledge: list[Knowledge], now: datetime) -> dict:
    ids = {s.id for s in students}
    attempts = sorted((a for a in attempts if a.user_id in ids), key=lambda a: a.at)
    by_user: dict[uuid.UUID, list[Attempt]] = defaultdict(list)
    for a in attempts:
        by_user[a.user_id].append(a)
    week_ago = now - timedelta(days=7)
    active_7d = {a.user_id for a in attempts if a.at >= week_ago}

    funnel = [
        {"step": "registered", "count": len(students)},
        {"step": "goal_set", "count": sum(1 for s in students if s.goal_set_at)},
        {"step": "first_attempt", "count": sum(1 for s in students if by_user.get(s.id))},
        {"step": "attempts_10", "count": sum(1 for s in students if len(by_user.get(s.id, [])) >= 10)},
        {"step": "active_7d", "count": len(active_7d)},
    ]

    retention = {}
    for key, start, end in (("day_1", timedelta(days=1), timedelta(days=2)),
                            ("week_2", timedelta(days=7), timedelta(days=14))):
        results = [_returned(s, by_user.get(s.id, []), start, end, now) for s in students]
        eligible = [r for r in results if r is not None]
        retention[key] = {"eligible": len(eligible), "returned": sum(eligible), "rate": _rate(sum(eligible), len(eligible))}

    recent = [a for a in attempts if a.at >= week_ago]
    activity = {
        "active_7d": len(active_7d),
        "attempts_7d": len(recent),
        "attempts_per_active_7d": round(len(recent) / len(active_7d), 1) if active_7d else None,
        "accuracy_7d": _rate(sum(a.correct for a in recent), len(recent)),
        "by_block": dict(Counter(_block(a.block) for a in attempts).most_common()),
    }

    # Кривая обучения: точность по номеру попытки ученика в теме. Растёт — практика по теме работает.
    index: Counter = Counter()
    buckets = {b: [0, 0] for b in CURVE_BUCKETS}
    for a in attempts:
        index[(a.user_id, a.topic)] += 1
        n = index[(a.user_id, a.topic)]
        for lo, hi in CURVE_BUCKETS:
            if n >= lo and (hi is None or n <= hi):
                buckets[(lo, hi)][0] += 1
                buckets[(lo, hi)][1] += a.correct
    learning_curve = [{"attempt_from": lo, "attempt_to": hi, "attempts": total, "accuracy": _rate(right, total)}
                      for (lo, hi), (total, right) in buckets.items()]

    own = [m for m in mistakes if m.user_id in ids]
    fixed = [m for m in own if m.fixed_at]
    mistake_loop = {
        "created": len(own),
        "fixed": len(fixed),
        "fixed_rate": _rate(len(fixed), len(own)),
        "median_days_to_fix": round(median((m.fixed_at - m.created_at).total_seconds() / 86400 for m in fixed), 1)
        if fixed else None,
    }

    # Освоение тем — по тем же правилам, что карта навыков ученика (app/core/progress.skill_state).
    first_at: dict[tuple, datetime] = {}
    last_correct: dict[tuple, datetime] = {}
    for a in attempts:
        key = (a.user_id, a.topic)
        first_at.setdefault(key, a.at)
        if a.correct:
            last_correct[key] = a.at
    states = Counter()
    students_confident = set()
    for k in knowledge:
        if k.user_id not in ids:
            continue
        key = (k.user_id, k.topic)
        state = rules.skill_state(k.ability, k.attempts, first_at.get(key), last_correct.get(key))
        states[state] += 1
        if state in (rules.CONFIDENT, rules.MASTERED):
            students_confident.add(k.user_id)
    mastery = {
        "topics_by_state": {s: states.get(s, 0) for s in (rules.INTRO, rules.PRACTICE, rules.CONFIDENT, rules.MASTERED)},
        "students_with_confident_topic": len(students_confident),
    }

    this_monday = (now - timedelta(days=now.weekday())).date()
    weekly = []
    for w in range(WEEKS - 1, -1, -1):
        start_day: date = this_monday - timedelta(weeks=w)
        lo = datetime.combine(start_day, datetime.min.time(), tzinfo=timezone.utc)
        hi = lo + timedelta(days=7)
        week = [a for a in attempts if lo <= a.at < hi]
        weekly.append({
            "week_start": start_day.isoformat(),
            "new_students": sum(1 for s in students if lo <= s.created_at < hi),
            "active_students": len({a.user_id for a in week}),
            "attempts": len(week),
            "accuracy": _rate(sum(a.correct for a in week), len(week)),
        })

    return {"funnel": funnel, "retention": retention, "activity": activity, "learning_curve": learning_curve,
            "mistakes": mistake_loop, "mastery": mastery, "weekly": weekly}


@router.get("/metrics")
async def pilot_metrics(
    since: date | None = Query(None, description="Только ученики, зарегистрированные с этой даты (когорта пилота)"),
    _: Staff = Depends(require_permission("metrics.read")),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    rows = (await db.execute(select(User.id, User.email, User.created_at, User.goal_set_at))).all()
    if since:
        cutoff = datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc)
        rows = [r for r in rows if r.created_at >= cutoff]
    staff = await staff_ids(db)
    students = [Student(r.id, r.created_at, r.goal_set_at) for r in rows
                if not is_excluded(r.email) and r.id not in staff]
    excluded = len(rows) - len(students)
    ids = [s.id for s in students]

    attempts, mistakes, knowledge = [], [], []
    if ids:
        attempts = [Attempt(*r) for r in (await db.execute(
            select(TaskAttempt.user_id, TaskAttempt.created_at, TaskAttempt.is_correct, TaskAttempt.session_block,
                   TrainerTask.topic)
            .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
            .where(TaskAttempt.user_id.in_(ids)))).all()]
        # ответы занятий «Пути» на карточках Валентины (app/core/lesson_cards.py) — те же занятия, другой банк
        topic_of = {n: t for t, n in CARD_TOPICS.items()}
        attempts += [Attempt(uid, at, assessment == "correct", block, topic_of.get(number, f"№{number}"))
                     for uid, at, assessment, block, number in (await db.execute(
                         select(PracticeAttempt.user_id, PracticeAttempt.created_at, PracticeAttempt.assessment,
                                PracticeAttempt.session_block, PracticeAttempt.number)
                         .where(PracticeAttempt.user_id.in_(ids), or_(PracticeAttempt.session_id.is_not(None), PracticeAttempt.session_block == "journal")))).all()]
        mistakes = [MistakeRow(*r) for r in (await db.execute(
            select(Mistake.user_id, Mistake.created_at, Mistake.fixed_at).where(Mistake.user_id.in_(ids)))).all()]
        knowledge = [Knowledge(*r) for r in (await db.execute(
            select(KnowledgeState.user_id, KnowledgeState.topic, KnowledgeState.ability_score,
                   KnowledgeState.attempts_count).where(KnowledgeState.user_id.in_(ids)))).all()]

    return {"generated_at": now.isoformat(), "since": since.isoformat() if since else None,
            "students": len(students), "excluded_accounts": excluded,
            **build_metrics(students, attempts, mistakes, knowledge, now)}
