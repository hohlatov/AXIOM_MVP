"""
Ритм недели (M06) — детерминированные правила без обращения к БД.

Источник: docs/product/user-scenarios/05-gamification-system.md §3.3 и сценарий
S10. Ритм — недельный, не ежедневный: образовательная модель — 3 сессии по
30–40 минут в неделю. Серия считается «проигрыванием» всей истории недель —
при ~100 учениках и десятках недель это дешевле и надёжнее, чем хранить и
синхронизировать счётчики.

Восстановление серии (раз в сезон) в W0 не реализовано — сезонов ещё нет.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

DEFAULT_GOAL = 3
ALLOWED_GOALS = (2, 3, 4)
MIN_COUNTED_ACTIVE_SECONDS = 20 * 60
# Нижняя граница для пути «пройден весь план»: без неё план из ~10 заданий можно
# «пройти» случайными ответами за минуту и получить засчитанную сессию (найдено
# на проверке в рабочем режиме, W0 шаг 3). 10 заданий реально решить не быстрее ~8 минут.
MIN_PLAN_ACTIVE_SECONDS = 8 * 60
SHIELD_EVERY_WEEKS = 4
MAX_SHIELDS = 2
PAUSE_DAYS_PER_QUARTER = 14
RETRO_PAUSE_WINDOW = timedelta(hours=48)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def quarter_start(day: date) -> date:
    return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def goal_for_week(changes: list[tuple[date, int]], monday: date) -> int:
    """changes — (действует с понедельника, цель), в любом порядке."""
    applicable = [(effective_from, goal) for effective_from, goal in changes if effective_from <= monday]
    return max(applicable)[1] if applicable else DEFAULT_GOAL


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
    current_streak: int        # подряд недель в ритме, включая текущую, если цель уже выполнена
    best_streak: int
    shields: int
    last_week_met: bool | None  # None — прошлой недели в истории нет
    shield_used_last_week: bool
    streak_ended_last_week: bool


def replay_streak(closed_weeks: list[WeekInput], current: WeekInput | None) -> StreakResult:
    """closed_weeks — завершённые недели по порядку, начиная с недели первой
    засчитанной сессии; current — идущая неделя (не может «сломать» серию, пока
    не закончилась, но добавляет +1, если цель уже выполнена).

    Порядок правил для недели с недобором: пауза → щит (только если есть что
    защищать) → конец серии. Щит выдаётся автоматически за каждые 4 недели в
    ритме, хранится не больше 2."""
    streak = best = shields = met_since_shield = 0
    last_met: bool | None = None
    shield_used = ended = False
    for week in closed_weeks:
        shield_used = ended = False
        if week.done >= week.goal:
            streak += 1
            best = max(best, streak)
            met_since_shield += 1
            if met_since_shield == SHIELD_EVERY_WEEKS:
                shields = min(MAX_SHIELDS, shields + 1)
                met_since_shield = 0
            last_met = True
        elif week.paused:
            last_met = None
        elif streak > 0 and shields > 0:
            shields -= 1
            shield_used = True
            last_met = False
        else:
            ended = streak > 0
            streak = 0
            met_since_shield = 0
            last_met = False

    current_streak = streak
    if current and current.done >= current.goal:
        current_streak += 1
        best = max(best, current_streak)
    return StreakResult(current_streak=current_streak, best_streak=best, shields=shields, last_week_met=last_met,
                        shield_used_last_week=shield_used, streak_ended_last_week=ended)


def pause_bounds(now_local: datetime) -> date:
    """Самая ранняя дата начала паузы: понедельник прошлой недели, если с конца
    прошлой недели прошло не больше 48 часов, иначе понедельник текущей."""
    monday = week_start(now_local.date())
    monday_start = now_local.replace(year=monday.year, month=monday.month, day=monday.day,
                                     hour=0, minute=0, second=0, microsecond=0)
    if now_local - monday_start <= RETRO_PAUSE_WINDOW:
        return monday - timedelta(days=7)
    return monday


def pause_days_in_quarter(pauses: list[tuple[date, date]], quarter: date) -> int:
    next_quarter = quarter_start(quarter + timedelta(days=95))
    total = 0
    for start, end in pauses:
        lo, hi = max(start, quarter), min(end, next_quarter - timedelta(days=1))
        if lo <= hi:
            total += (hi - lo).days + 1
    return total


def week_paused(pauses: list[tuple[date, date]], monday: date) -> bool:
    sunday = monday + timedelta(days=6)
    return any(start <= sunday and end >= monday for start, end in pauses)
