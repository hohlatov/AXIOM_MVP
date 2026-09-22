"""
Занятие по теме — правила без БД.

Путь ученика, шаги 07–10: чек темы → развилка → тренировка блоками по 5 →
контроль → один из четырёх выходов. Все пороги — стартовые гипотезы.
"""
from dataclasses import dataclass

CHECK_DIFFICULTIES = (1, 1, 2, 3)
BLOCKS = 3
BLOCK_SIZE = 5
CONTROL_DIFFICULTIES = (2, 2, 3)
CONTROL_PASS = 2                       # из 3
REVIEW_DIFFICULTIES = (1, 2, 2, 3, 3)
REVIEW_PASS = 4                        # из 5
STUCK_STREAK = 3                       # ошибок подряд в тренировке
SUGGEST_FINISH_SECONDS = 30 * 60

ZERO, GAP, STRONG = "zero", "gap", "strong"


def branch_for(check_correct: int, check_total: int) -> str:
    """0–1 верно — с нуля, 2–3 — есть пробел, всё верно — почти знаешь."""
    if check_correct >= check_total:
        return STRONG
    if check_correct >= 2:
        return GAP
    return ZERO


def training_start_difficulty(branch: str) -> int:
    return 1 if branch == ZERO else 2


@dataclass(frozen=True)
class Adapt:
    difficulty: int
    streak_ok: int
    streak_bad: int


def adapt(difficulty: int, streak_ok: int, streak_bad: int, is_correct: bool) -> Adapt:
    """Три верных подряд — сложнее, две ошибки подряд — проще. Шаг — один уровень."""
    if is_correct:
        streak_ok, streak_bad = streak_ok + 1, 0
        if streak_ok >= 3 and difficulty < 3:
            return Adapt(difficulty + 1, 0, 0)
    else:
        streak_ok, streak_bad = 0, streak_bad + 1
        if streak_bad % 2 == 0 and difficulty > 1:
            difficulty -= 1
    return Adapt(difficulty, streak_ok, streak_bad)


def is_stuck(streak_bad: int) -> bool:
    return streak_bad >= STUCK_STREAK


def control_passed(correct: int) -> bool:
    return correct >= CONTROL_PASS


def review_passed(correct: int) -> bool:
    return correct >= REVIEW_PASS


def check_comment(topic: str, correct: int, total: int, branch: str) -> str:
    """Реплика после чека: конкретика вместо «3 из 5». Шаблон, а не ИИ."""
    if branch == STRONG:
        return f"Всё верно. Похоже, тему «{topic}» ты знаешь — можно подтвердить за 3 задания."
    if branch == GAP:
        return (f"{correct} из {total}: основа есть, но в одном месте сыпется. "
                f"Сначала разберём задание, где не сошлось, — и тренируемся.")
    return (f"{correct} из {total} — значит, начинаем с основ. "
            f"Сначала один пример с разбором, потом задания от простого к сложному.")
