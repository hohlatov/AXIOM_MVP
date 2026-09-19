"""
Ритм недели — детерминированные правила без обращения к БД.

Замысел: [docs/product/core-loop.md](../../../docs/product/core-loop.md), часть 4.
Ритм недельный, не ежедневный: образовательная модель — 3 сессии по 30–40 минут
в неделю.

Правило целиком объясняется одной фразой: **три сессии в неделю, неделя за
неделей; на каникулы можно поставить паузу, и тогда неделя не считается.**
Щиты, история целей, лимит пауз за четверть и ретроспектива в 48 часов были
в первой версии и убраны 19.09.2026 — их никто не встретил бы за первые месяцы,
а объяснять пришлось бы всем.
"""
from dataclasses import dataclass
from datetime import date, timedelta

DEFAULT_GOAL = 3
ALLOWED_GOALS = (2, 3, 4)
MIN_COUNTED_ACTIVE_SECONDS = 20 * 60
# Нижняя граница для пути «пройден весь план»: без неё план из ~10 заданий можно
# «пройти» случайными ответами за минуту и получить засчитанную сессию (найдено
# на проверке в рабочем режиме). 10 заданий реально решить не быстрее ~8 минут.
MIN_PLAN_ACTIVE_SECONDS = 8 * 60
MAX_PAUSE_LENGTH_DAYS = 14


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def is_counted(active_seconds: int, blocks_completed: bool) -> bool:
    """Сессия засчитывается в ритм: ≥ 20 минут активной работы или пройдены все
    блоки плана (разминка, фокус, работа над ошибками) не быстрее чем за 8 минут.
    Лимит «1 в день» — отдельно, на уровне БД (частичный уникальный индекс)."""
    if active_seconds >= MIN_COUNTED_ACTIVE_SECONDS:
        return True
    return blocks_completed and active_seconds >= MIN_PLAN_ACTIVE_SECONDS


@dataclass(frozen=True)
class WeekInput:
    monday: date
    done: int
    goal: int
    paused: bool


@dataclass(frozen=True)
class StreakResult:
    current_streak: int         # подряд недель в ритме, включая текущую, если цель уже выполнена
    best_streak: int
    last_week_met: bool | None  # None — прошлой недели в истории нет или она была на паузе
    streak_ended_last_week: bool


def replay_streak(closed_weeks: list[WeekInput], current: WeekInput | None) -> StreakResult:
    """closed_weeks — завершённые недели по порядку, начиная с недели первой
    засчитанной сессии; current — идущая неделя (не может «сломать» серию, пока
    не закончилась, но добавляет +1, если цель уже выполнена).

    Неделя с недобором обрывает серию, если на неё не приходится пауза.
    Лучшая серия сохраняется навсегда."""
    streak = best = 0
    last_met: bool | None = None
    ended = False
    for week in closed_weeks:
        ended = False
        if week.done >= week.goal:
            streak += 1
            best = max(best, streak)
            last_met = True
        elif week.paused:
            last_met = None
        else:
            ended = streak > 0
            streak = 0
            last_met = False

    current_streak = streak
    if current and current.done >= current.goal:
        current_streak += 1
        best = max(best, current_streak)
    return StreakResult(current_streak=current_streak, best_streak=best,
                        last_week_met=last_met, streak_ended_last_week=ended)


def week_paused(pauses: list[tuple[date, date]], monday: date) -> bool:
    sunday = monday + timedelta(days=6)
    return any(start <= sunday and end >= monday for start, end in pauses)


def earliest_pause_start(today: date) -> date:
    """Паузу можно поставить с понедельника текущей недели: задним числом дальше —
    уже переписывание истории."""
    return week_start(today)


def pause_is_valid(start: date, end: date, today: date) -> str | None:
    """Возвращает текст ошибки или None, если пауза допустима."""
    if end < start:
        return "Дата окончания паузы раньше даты начала"
    if start < earliest_pause_start(today):
        return "Паузу можно поставить начиная с понедельника текущей недели"
    if (end - start).days + 1 > MAX_PAUSE_LENGTH_DAYS:
        return "Пауза — не дольше 14 дней"
    return None
