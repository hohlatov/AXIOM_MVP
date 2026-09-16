"""
Детерминированные правила прогресса ученика (волна W0 геймификации) — без
обращения к БД, чтобы каждое правило было проверяемо юнит-тестом.

Источник правил: docs/product/user-scenarios/05-gamification-system.md §3.1
(XP и уровень) и 01-foundations.md §4.3 (состояния владения). Все пороги —
стартовые гипотезы, калибруются по первым когортам; менять их нужно здесь и
в документации одновременно.

Гранулярность на W0 — тема тренажёра (TrainerTask.topic), а не навык из графа
знаний: графа в БД пока нет (docs/architecture/adaptive-learning-engine.md).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "Europe/Moscow"

# --- Уровень ---------------------------------------------------------------


def xp_to_next_level(level: int) -> int:
    """Стоимость перехода с `level` на `level + 1`: 100 + 40·(L−1), где L — новый уровень."""
    return 100 + 40 * level


@dataclass(frozen=True)
class LevelInfo:
    level: int
    xp_total: int
    xp_into_level: int
    xp_for_next_level: int


def level_for_xp(xp_total: int) -> LevelInfo:
    level, remaining = 1, max(xp_total, 0)
    while remaining >= xp_to_next_level(level):
        remaining -= xp_to_next_level(level)
        level += 1
    return LevelInfo(level=level, xp_total=max(xp_total, 0), xp_into_level=remaining,
                     xp_for_next_level=xp_to_next_level(level))


# --- Состояние владения темой ---------------------------------------------

NOT_STARTED = "not_started"
INTRO = "intro"            # «Знакомство»
PRACTICE = "practice"      # «Практика»
CONFIDENT = "confident"    # «Уверенно»
MASTERED = "mastered"      # «Освоено»

REVIEW_AFTER = timedelta(days=21)
MASTERY_CONFIRMATION_SPAN = timedelta(days=7)


def skill_state(ability: float | None, attempts: int, first_attempt_at: datetime | None,
                last_correct_at: datetime | None) -> str:
    """«Освоено» на W0 = «Уверенно» + верный ответ по теме спустя ≥ 7 дней после
    первой попытки (отложенная проверка). «Доказательство» (M09) появится в W1."""
    if ability is None or attempts == 0:
        return NOT_STARTED
    if attempts < 3 or ability < 0.4:
        return INTRO
    if ability < 0.7 or attempts < 6:
        return PRACTICE
    if first_attempt_at and last_correct_at and last_correct_at - first_attempt_at >= MASTERY_CONFIRMATION_SPAN:
        return MASTERED
    return CONFIDENT


def review_due(state: str, last_practiced_at: datetime | None, now: datetime) -> bool:
    """«Требует повторения» — метка поверх состояния, уровень не понижается."""
    return state in (CONFIDENT, MASTERED) and last_practiced_at is not None and now - last_practiced_at > REVIEW_AFTER


# --- Активное время --------------------------------------------------------

IDLE_GAP = timedelta(minutes=3)


def active_seconds(timestamps: list[datetime]) -> int:
    """Активное время по меткам попыток: суммируются промежутки между соседними
    попытками, но не длиннее IDLE_GAP — пауза дольше 3 минут считается бездействием.
    Считается на сервере, клиентскому таймеру не доверяем."""
    ordered = sorted(timestamps)
    return int(sum(min(b - a, IDLE_GAP).total_seconds() for a, b in zip(ordered, ordered[1:])))


def resolve_timezone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def is_valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


def local_day_start(now: datetime, tz: ZoneInfo) -> datetime:
    local = now.astimezone(tz)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


# --- XP ---------------------------------------------------------------------

XP_CORRECT_BASE = 10
XP_FIRST_TRY_BONUS = 5
XP_MISTAKE_FIXED = 20
XP_SESSION_COUNTED = 30

DAILY_SOFT_CAP = timedelta(minutes=60)   # дальше XP ×0.5
DAILY_HARD_CAP = timedelta(minutes=90)   # дальше XP не начисляется


def daily_multiplier(active_today_seconds: int) -> float:
    if active_today_seconds >= DAILY_HARD_CAP.total_seconds():
        return 0.0
    if active_today_seconds >= DAILY_SOFT_CAP.total_seconds():
        return 0.5
    return 1.0


def difficulty_multiplier(state_before: str, ability_before: float | None, difficulty: int) -> float:
    """k из 05 §3.1: 0.5 для освоенной темы, 1.5 для задания заметно выше текущего
    владения, иначе 1.0. Сложность 1–5 переводится в ожидаемое владение 0..1."""
    if state_before == MASTERED:
        return 0.5
    if ability_before is not None and (difficulty - 1) / 4 > ability_before + 0.25:
        return 1.5
    return 1.0


def xp_for_answer(*, is_correct: bool, already_solved: bool, first_attempt_on_task: bool,
                  k: float, daily: float) -> tuple[int, int]:
    """Возвращает (XP за верный ответ, бонус первой попытки).

    Неверный ответ — 0, никогда не отрицательный. Повторное верное решение того же
    задания XP не даёт (антифарм на маленьком банке заданий)."""
    if not is_correct or already_solved:
        return 0, 0
    base = round(XP_CORRECT_BASE * k * daily)
    bonus = round(XP_FIRST_TRY_BONUS * daily) if first_attempt_on_task else 0
    return base, bonus
