"""Правила коинов, серии и заданий дня — чистые функции без базы (тесты: tests/test_game_rules.py).

Коины не начисляются в роутах ответов: сервер пересчитывает награды из уже записанной истории (app/api/v1/game.sync).
У каждой награды есть ключ (ref), в журнале он уникален для ученика, поэтому повторный пересчёт ничего не удваивает,
а экраны заданий о коинах не знают. Награда за задачу — один раз: повтор той же задачи коинов не даёт.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core import game_catalog as C
from app.core.progress import active_seconds

POINTS = {1: 5, 2: 8, 3: 12}
OGE_POINTS, FIRST_TRY_POINTS, PART2_POINTS = 8, 3, 15
LESSON_COINS, REVIEW_COINS, DAILY_COINS = 40, 25, 15
REPEAT_LESSON_GAP = timedelta(days=3)      # ту же тему засчитываем снова не раньше чем через 3 дня
ACTIVE_MINUTES = 10                        # день засчитан в серию: верное решение, занятие или 10 минут за заданиями


@dataclass(frozen=True)
class Answer:
    """Одна проверка ответа из любого режима."""
    at: datetime
    key: str                  # задача: награда за неё одна
    kind: str                 # oge | skill | other
    correct: bool
    partial: bool = False
    assisted: bool = False
    difficulty: int = 1
    number: int | None = None
    score: int | None = None  # вторая часть: первичные баллы


@dataclass(frozen=True)
class Finished:
    """Законченное занятие, повторение, Пятиминутка или входная проверка."""
    at: datetime
    id: str
    mode: str                 # lesson | review | daily | placement
    topic: str = ""


@dataclass(frozen=True)
class Award:
    ref: str
    amount: int
    label: str
    at: datetime
    kind: str = "coins"       # coins | quest | quests_all | achievement


@dataclass
class Day:
    correct: int = 0
    skill: int = 0
    oge: int = 0
    hard: int = 0
    fixed: int = 0
    lessons: int = 0
    daily: int = 0
    run: int = 0
    clean_run: int = 0
    minutes: int = 0


@dataclass
class History:
    awards: list[Award] = field(default_factory=list)
    days: dict[date, Day] = field(default_factory=dict)
    correct: int = 0
    hard: int = 0
    part2: int = 0
    lessons: int = 0
    reviews: int = 0
    placement: int = 0
    best_clean: int = 0
    numbers: set[int] = field(default_factory=set)

    def active_days(self) -> set[date]:
        return {d for d, x in self.days.items() if x.correct or x.lessons or x.daily or x.minutes >= ACTIVE_MINUTES}


def replay(answers: list[Answer], finished: list[Finished], tz: ZoneInfo) -> History:
    """Вся история ученика по порядку → награды и счётчики."""
    h = History()
    given: dict[str, int] = {}        # сколько коинов за задачу уже дано
    seen: dict[str, bool] = {}        # задача уже встречалась → была ли решена полностью
    clean = 0
    stamps: dict[date, list[datetime]] = {}

    def day(at: datetime) -> Day:
        return h.days.setdefault(at.astimezone(tz).date(), Day())

    for a in sorted(answers, key=lambda x: x.at):
        d = day(a.at)
        stamps.setdefault(a.at.astimezone(tz).date(), []).append(a.at)
        tried, solved = a.key in seen, seen.get(a.key, False)
        if a.score is not None:
            full, some, raw = a.score >= 2, a.score > 0, PART2_POINTS * min(2, a.score)
        else:
            full, some = a.correct, a.correct or a.partial
            base = OGE_POINTS if a.kind == "oge" else POINTS[min(3, max(1, a.difficulty))]
            first = full and not tried and not a.assisted
            raw = 0 if not some else (base + 1) // 2 if a.assisted or not full else base + (FIRST_TRY_POINTS if first else 0)
        if solved:
            continue                  # уже решённая задача: ни награды, ни влияния на серии
        if a.score is None:
            clean = clean + 1 if full and not tried and not a.assisted else 0
            d.run = d.run + 1 if full and not tried and not a.assisted else 0
            h.best_clean, d.clean_run = max(h.best_clean, clean), max(d.clean_run, d.run)
        seen[a.key] = full
        extra = raw - given.get(a.key, 0)
        if extra > 0:
            h.awards.append(Award(f"task:{a.key}:{raw}", extra, _label(a, full, tried), a.at))
            if a.score is not None and not given.get(a.key):
                h.part2 += 1
            if a.kind == "oge" and not given.get(a.key):
                d.oge += 1
            given[a.key] = raw
        if not full:
            continue
        h.correct += 1
        d.correct += 1
        if a.kind == "skill":
            d.skill += 1
        if tried:
            d.fixed += 1
        if a.difficulty >= 3 and a.kind != "oge":
            h.hard += 1
            d.hard += 1
        if a.number:
            h.numbers.add(a.number)

    for day_, times in stamps.items():
        h.days[day_].minutes = active_seconds(times) // 60

    last: dict[str, datetime] = {}
    for f in sorted(finished, key=lambda x: x.at):
        if f.mode == "placement":
            h.placement = 1
            continue
        if f.mode == "daily":
            day(f.at).daily += 1
            h.awards.append(Award(f"session:{f.id}", DAILY_COINS, "Пятиминутка пройдена", f.at))
            continue
        previous = last.get(f.topic)
        if previous is not None and f.at - previous < REPEAT_LESSON_GAP:
            continue
        last[f.topic] = f.at
        repeat = previous is not None or f.mode == "review"
        h.lessons += 1
        h.reviews += repeat
        day(f.at).lessons += 1
        h.awards.append(Award(f"session:{f.id}", REVIEW_COINS if repeat else LESSON_COINS,
                              "Урок повторён" if repeat else "Урок пройден", f.at))
    return h


def _label(a: Answer, full: bool, tried: bool) -> str:
    if a.score is not None:
        return "Задание второй части"
    if not full:
        return "Частично верно"
    return "Верно с подсказкой" if a.assisted else "Решение доведено до верного" if tried else "Верно с первой попытки"


# --- Серия и заморозки --------------------------------------------------------------------------------------------


def spend_freezes(active: set[date], frozen: set[date], freezes: int, today: date) -> list[date]:
    """Какие пропущенные дни закрыть заморозками: весь промежуток до вчера или ничего."""
    known = active | frozen
    gap: list[date] = []
    cursor = today - timedelta(days=1)
    while cursor not in known and len(gap) <= freezes:
        gap.append(cursor)
        cursor -= timedelta(days=1)
    return gap if gap and cursor in known and len(gap) <= freezes else []


def current_streak(active: set[date], frozen: set[date], today: date) -> int:
    """Дни подряд. Замороженный день серию не рвёт, но и не прибавляет; сегодня ещё можно успеть."""
    cursor = today if today in active else today - timedelta(days=1)
    count = 0
    while cursor in active or cursor in frozen:
        count += cursor in active
        cursor -= timedelta(days=1)
    return count


def best_streak(active: set[date], frozen: set[date]) -> int:
    best = run = 0
    previous = None
    for d in sorted(active | frozen):
        run = run if previous is not None and d - previous == timedelta(days=1) else 0
        run += d in active
        best, previous = max(best, run), d
    return best


# --- Задания дня --------------------------------------------------------------------------------------------------


def quests_for(day: date) -> list[str]:
    """Три задания, одинаковые в течение дня. Наборы меняются по дням, случайности на сервере нет."""
    n = day.toordinal()
    return [pool[(n * step) % len(pool)] for pool, step in zip(C.QUEST_POOLS, (1, 3, 2))]


def quest_awards(day: date, today: Day, now: datetime) -> list[Award]:
    ids = quests_for(day)
    done = [q for q in ids if getattr(today, C.QUESTS[q].metric) >= C.QUESTS[q].target]
    awards = [Award(f"quest:{day}:{q}", C.QUESTS[q].coins, f"Задание дня: {C.QUESTS[q].title}", now, "quest") for q in done]
    if len(done) == len(ids):
        awards.append(Award(f"quest:{day}:all", C.QUESTS_BONUS, "Все задания дня выполнены", now, "quests_all"))
    return awards
