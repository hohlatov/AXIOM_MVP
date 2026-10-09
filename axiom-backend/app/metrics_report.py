r"""
Отчёт по метрикам пилота (docs/PRD.md, раздел 7; docs/audit/defense-audit-2026-10.md, раздел 6).

Считается по доменным таблицам (пользователи, попытки, занятия, ошибки), а не по событиям браузера: событие может
не дойти, попытка — нет. Каждая доля печатается с числителем и знаменателем: на выборке в десятки учеников проценты
без них вводят в заблуждение. Удержание считается только по ученикам, у которых нужный день уже наступил.

Тестовые аккаунты (e2e, демо, ручные проверки) исключаются по шаблонам адресов — см. TEST_EMAIL_PATTERNS.

Запуск:
    python -m app.metrics_report                 # все ученики
    python -m app.metrics_report --since 2026-10-19
    python -m app.metrics_report --json          # для дашборда или слайдов
    python -m app.metrics_report --exclude "@axiom-team\.ru$"   # исключить аккаунты команды
"""
import argparse
import asyncio
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

import app.db.session as db_session
from app.models.analytics import AnalyticsEvent
from app.models.progress import Mistake
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

TEST_EMAIL_PATTERNS = (r"^e2e_", r"^demo_", r"^probe_", r"@example\.(com|org|net)$", r"@test\.[a-z]+$")
WAPS_THRESHOLD = 10                      # North Star: ≥ 10 заданий за неделю
ACTIVATION_WINDOW = timedelta(hours=48)
FINISHED_LESSON = {"passed", "control_failed", "stuck"}   # занятие дошло до итога, а не брошено посередине
D7_DAYS = (6, 7, 8)                      # «вернулся через неделю» — любой из дней 6–8


# --- Входные данные (заполняет load(), в тестах — вручную) -----------------------------------------------------

@dataclass(frozen=True)
class Student:
    id: str
    created_at: datetime
    tz: str = "Europe/Moscow"
    goal_set: bool = False
    utm_source: str | None = None


@dataclass(frozen=True)
class Attempt:
    user_id: str
    at: datetime
    is_correct: bool
    from_kb: bool = False


@dataclass(frozen=True)
class Session:
    user_id: str
    mode: str                 # lesson | review | placement | plan
    started_at: datetime
    finished_at: datetime | None
    outcome: str | None
    completed: bool


@dataclass(frozen=True)
class MistakeRow:
    user_id: str
    status: str
    error_code: str | None


# --- Результат --------------------------------------------------------------------------------------------------

@dataclass
class Ratio:
    num: int
    den: int

    @property
    def pct(self) -> float | None:
        return None if self.den == 0 else round(100 * self.num / self.den, 1)

    def __str__(self) -> str:
        return "нет данных" if self.den == 0 else f"{self.num} из {self.den} ({self.pct}%)"


@dataclass
class Report:
    generated_at: str
    students: int
    funnel: list[tuple[str, Ratio]] = field(default_factory=list)
    activation: Ratio = field(default_factory=lambda: Ratio(0, 0))
    d1: Ratio = field(default_factory=lambda: Ratio(0, 0))
    d7: Ratio = field(default_factory=lambda: Ratio(0, 0))
    waps10: list[tuple[str, int, int]] = field(default_factory=list)   # (неделя, WAPS10, активных за неделю)
    lessons_finished: Ratio = field(default_factory=lambda: Ratio(0, 0))
    control_passed: Ratio = field(default_factory=lambda: Ratio(0, 0))
    reviews_passed: Ratio = field(default_factory=lambda: Ratio(0, 0))
    mistakes_fixed: Ratio = field(default_factory=lambda: Ratio(0, 0))
    kb_errors_recognized: Ratio = field(default_factory=lambda: Ratio(0, 0))
    channels: list[tuple[str, int, Ratio]] = field(default_factory=list)  # (источник, учеников, активация)


# --- Расчёт -------------------------------------------------------------------------------------------------------

def is_test_email(email: str | None, extra: tuple[str, ...] = ()) -> bool:
    return bool(email) and any(re.search(p, email, re.IGNORECASE) for p in TEST_EMAIL_PATTERNS + extra)


def _local_day(at: datetime, tz: str) -> date:
    try:
        return at.astimezone(ZoneInfo(tz)).date()
    except Exception:  # неизвестный пояс в данных не должен ронять отчёт
        return at.astimezone(timezone.utc).date()


def _activated(s: Student, sessions: list[Session]) -> bool:
    return any(
        x.mode == "lesson" and x.outcome in FINISHED_LESSON and x.finished_at is not None
        and x.finished_at - s.created_at <= ACTIVATION_WINDOW
        for x in sessions
    )


def build_report(students: list[Student], attempts: list[Attempt], sessions: list[Session],
                 mistakes: list[MistakeRow], now: datetime) -> Report:
    ids = {s.id for s in students}
    by_user_attempts: dict[str, list[Attempt]] = defaultdict(list)
    for a in attempts:
        if a.user_id in ids:
            by_user_attempts[a.user_id].append(a)
    by_user_sessions: dict[str, list[Session]] = defaultdict(list)
    for x in sessions:
        if x.user_id in ids:
            by_user_sessions[x.user_id].append(x)
    own_mistakes = [m for m in mistakes if m.user_id in ids]

    n = len(students)
    r = Report(generated_at=now.isoformat(timespec="minutes"), students=n)

    # Воронка: каждый шаг — доля от всех учеников когорты.
    def count(pred) -> Ratio:
        return Ratio(sum(1 for s in students if pred(s)), n)

    lessons = lambda s, *modes: [x for x in by_user_sessions[s.id] if x.mode in (modes or ("lesson",))]  # noqa: E731
    r.funnel = [
        ("Зарегистрировались", Ratio(n, n)),
        ("Задали цель", count(lambda s: s.goal_set)),
        ("Прошли диагностику", count(lambda s: any(x.mode == "placement" and x.completed for x in by_user_sessions[s.id]))),
        ("Начали первое занятие", count(lambda s: bool(lessons(s)))),
        ("Завершили занятие", count(lambda s: any(x.outcome in FINISHED_LESSON for x in lessons(s)))),
        ("Освоили тему (контроль сдан)", count(lambda s: any(x.outcome == "passed" for x in lessons(s)))),
        ("Прошли повторение", count(lambda s: any(x.outcome == "review_ok" for x in lessons(s, "review")))),
        ("Вернулись на второй неделе", count(lambda s: any(
            7 <= (_local_day(a.at, s.tz) - _local_day(s.created_at, s.tz)).days <= 13 for a in by_user_attempts[s.id]))),
    ]
    r.activation = count(lambda s: _activated(s, by_user_sessions[s.id]))

    # Удержание: только ученики, у которых день уже наступил (иначе доля занижена искусственно).
    def retention(days: tuple[int, ...]) -> Ratio:
        eligible = [s for s in students if (_local_day(now, s.tz) - _local_day(s.created_at, s.tz)).days >= max(days)]
        hit = sum(
            1 for s in eligible
            if any((_local_day(a.at, s.tz) - _local_day(s.created_at, s.tz)).days in days for a in by_user_attempts[s.id])
        )
        return Ratio(hit, len(eligible))

    r.d1 = retention((1,))
    r.d7 = retention(D7_DAYS)

    # WAPS10 по календарным неделям (понедельник — воскресенье) в поясе ученика.
    weekly: dict[date, Counter] = defaultdict(Counter)
    tz_of = {s.id: s.tz for s in students}
    for uid, items in by_user_attempts.items():
        for a in items:
            d = _local_day(a.at, tz_of[uid])
            weekly[d - timedelta(days=d.weekday())][uid] += 1
    r.waps10 = [
        (week.isoformat(), sum(1 for c in per_user.values() if c >= WAPS_THRESHOLD), len(per_user))
        for week, per_user in sorted(weekly.items())
    ]

    all_lessons = [x for s in students for x in lessons(s)]
    r.lessons_finished = Ratio(sum(1 for x in all_lessons if x.outcome in FINISHED_LESSON), len(all_lessons))
    with_control = [x for x in all_lessons if x.outcome in ("passed", "control_failed")]
    r.control_passed = Ratio(sum(1 for x in with_control if x.outcome == "passed"), len(with_control))
    reviews = [x for s in students for x in lessons(s, "review") if x.outcome in ("review_ok", "review_weak")]
    r.reviews_passed = Ratio(sum(1 for x in reviews if x.outcome == "review_ok"), len(reviews))
    r.mistakes_fixed = Ratio(sum(1 for m in own_mistakes if m.status == "fixed"), len(own_mistakes))
    kb_wrong = sum(1 for a in attempts if a.user_id in ids and a.from_kb and not a.is_correct)
    r.kb_errors_recognized = Ratio(sum(1 for m in own_mistakes if m.error_code), kb_wrong)

    groups: dict[str, list[Student]] = defaultdict(list)
    for s in students:
        groups[s.utm_source or "без метки"].append(s)
    r.channels = sorted(
        ((src, len(g), Ratio(sum(1 for s in g if _activated(s, by_user_sessions[s.id])), len(g))) for src, g in groups.items()),
        key=lambda t: -t[1],
    )
    return r


# --- Вывод --------------------------------------------------------------------------------------------------------

def render_markdown(r: Report) -> str:
    out = [f"# Метрики AXIOM на {r.generated_at}", "", f"Учеников в выборке: **{r.students}** (тестовые аккаунты исключены).", ""]
    if r.students == 0:
        out.append("Учеников пока нет — метрики появятся после старта пилота.")
        return "\n".join(out)
    out += ["## Воронка", "", "| Шаг | Учеников |", "|---|---|"]
    out += [f"| {name} | {ratio} |" for name, ratio in r.funnel]
    out += ["", "## Активация и удержание", "", "| Метрика | Значение |", "|---|---|",
            f"| Активация (завершили занятие за 48 ч) | {r.activation} |",
            f"| D1 (вернулись на следующий день) | {r.d1} |",
            f"| D7 (вернулись на 6–8 день) | {r.d7} |",
            "", "## WAPS10 (North Star)", "", "| Неделя с | WAPS10 | Активных за неделю |", "|---|---|---|"]
    out += [f"| {week} | {waps} | {active} |" for week, waps, active in r.waps10] or ["| — | 0 | 0 |"]
    out += ["", "## Обучение", "", "| Метрика | Значение |", "|---|---|",
            f"| Занятия, дошедшие до итога | {r.lessons_finished} |",
            f"| Контроль сдан (из занятий с контролем) | {r.control_passed} |",
            f"| Повторения сданы | {r.reviews_passed} |",
            f"| Ошибки закрыты | {r.mistakes_fixed} |",
            f"| Опознанные типовые ошибки (из неверных ответов на заданиях базы знаний) | {r.kb_errors_recognized} |",
            "", "## Каналы (первая utm-метка)", "", "| Источник | Учеников | Активация |", "|---|---|---|"]
    out += [f"| {src} | {k} | {ratio} |" for src, k, ratio in r.channels]
    out += ["", "Доли меньше чем по 20 ученикам — ориентир, а не вывод."]
    return "\n".join(out)


def to_json(r: Report) -> str:
    ratio = lambda x: {"num": x.num, "den": x.den, "pct": x.pct}  # noqa: E731
    data = {
        "generated_at": r.generated_at,
        "students": r.students,
        "funnel": [{"step": name, **ratio(x)} for name, x in r.funnel],
        "waps10": [{"week": w, "waps10": k, "active": a} for w, k, a in r.waps10],
        "channels": [{"source": src, "students": k, "activation": ratio(x)} for src, k, x in r.channels],
    }
    for key in ("activation", "d1", "d7", "lessons_finished", "control_passed", "reviews_passed",
                "mistakes_fixed", "kb_errors_recognized"):
        data[key] = ratio(getattr(r, key))
    return json.dumps(data, ensure_ascii=False, indent=2)


# --- Загрузка из БД ------------------------------------------------------------------------------------------------

async def load(since: date | None, exclude: tuple[str, ...] = ()) -> tuple[list[Student], list[Attempt], list[Session], list[MistakeRow]]:
    async with db_session.AsyncSessionLocal() as db:
        q = select(User)
        if since:
            q = q.where(User.created_at >= datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc))
        users = [u for u in (await db.scalars(q)).all() if not is_test_email(u.email, exclude)]
        ids = [u.id for u in users]
        if not ids:
            return [], [], [], []

        utm: dict = {}
        for uid, props in (await db.execute(
            select(AnalyticsEvent.user_id, AnalyticsEvent.properties)
            .where(AnalyticsEvent.event_name == "signup", AnalyticsEvent.user_id.in_(ids))
            .order_by(AnalyticsEvent.occurred_at)
        )).all():
            utm.setdefault(uid, (props or {}).get("utm_source"))

        students = [Student(str(u.id), u.created_at, u.timezone or "Europe/Moscow", u.goal_set_at is not None,
                            utm.get(u.id)) for u in users]
        attempts = [
            Attempt(str(uid), at, ok, source == "kb")
            for uid, at, ok, source in (await db.execute(
                select(TaskAttempt.user_id, TaskAttempt.created_at, TaskAttempt.is_correct, TrainerTask.source)
                .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id).where(TaskAttempt.user_id.in_(ids))
            )).all()
        ]
        sessions = [
            Session(str(x.user_id), x.mode, x.started_at, x.finished_at, (x.plan or {}).get("outcome"), x.status == "completed")
            for x in (await db.scalars(select(LearningSession).where(LearningSession.user_id.in_(ids)))).all()
        ]
        mistakes = [
            MistakeRow(str(uid), status, code)
            for uid, status, code in (await db.execute(
                select(Mistake.user_id, Mistake.status, Mistake.error_code).where(Mistake.user_id.in_(ids))
            )).all()
        ]
    return students, attempts, sessions, mistakes


def main() -> int:
    ap = argparse.ArgumentParser(description="Отчёт по метрикам пилота AXIOM")
    ap.add_argument("--since", type=date.fromisoformat, help="только ученики, зарегистрированные с этой даты (ГГГГ-ММ-ДД)")
    ap.add_argument("--json", action="store_true", help="вывести JSON вместо Markdown")
    ap.add_argument("--exclude", action="append", default=[], metavar="REGEX",
                    help="дополнительно исключить адреса (например, аккаунты команды); можно повторять")
    args = ap.parse_args()
    report = build_report(*asyncio.run(load(args.since, tuple(args.exclude))), now=datetime.now(timezone.utc))
    sys.stdout.reconfigure(encoding="utf-8")
    print(to_json(report) if args.json else render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
