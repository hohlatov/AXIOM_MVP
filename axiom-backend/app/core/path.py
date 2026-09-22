"""
«Путь» — ступени-темы с пререквизитами и их статусы. Чистые функции без БД.

Источник: страница «Путь ученика: экран за экраном» (шаг 03) и
docs/product/core-loop.md. Порядок ступеней и пререквизиты — статическая
конфигурация: полноценного графа навыков в БД нет, а для 7 тем математики
таблица была бы лишней сложностью.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

# Сроки ОГЭ задаются расписанием Рособрнадзора; точную дату не придумываем.
EXAM_HINT = "ОГЭ-2027: основной период — май–июнь 2027"


@dataclass(frozen=True)
class Step:
    topic: str
    minutes: int
    blurb: str
    prereqs: tuple[str, ...] = ()


MATH_PATH: tuple[Step, ...] = (
    Step("Проценты", 20, "Доли, скидки, наценки, «на сколько процентов изменилось»"),
    Step("Уравнения", 25, "Линейные и квадратные уравнения — основа почти всей алгебры"),
    Step("Неравенства", 20, "Линейные и квадратные неравенства, целые решения", ("Уравнения",)),
    Step("Системы", 20, "Системы из двух уравнений: сложение и подстановка", ("Уравнения",)),
    Step("Функции", 20, "Значение функции, обратная задача, вершина параболы", ("Уравнения",)),
    Step("Прогрессии", 20, "Арифметическая и геометрическая прогрессии: n-й член и сумма"),
    Step("Вероятность", 20, "Классическая вероятность: шары, билеты, монеты", ("Проценты",)),
)
PATHS = {"math": MATH_PATH}

LOCKED, AVAILABLE, IN_PROGRESS, MASTERED, REVIEW_DUE = "locked", "available", "in_progress", "mastered", "review_due"

FIRST_REVIEW_AFTER = timedelta(days=7)
NEXT_REVIEW_AFTER = timedelta(days=21)


@dataclass(frozen=True)
class TopicFacts:
    active_lesson: bool = False
    resumable: bool = False                # последнее занятие прервано — продолжим с того же этапа
    confirmations: int = 0                 # успешные занятия + успешные повторения
    last_confirmed_at: datetime | None = None
    placement_score: int | None = None     # 0..2 по входной диагностике


@dataclass(frozen=True)
class StepState:
    topic: str
    status: str
    reason: str
    missing_prereqs: tuple[str, ...]
    placement: str | None                  # "strong" | "medium" | "weak" | None


def _placement_label(score: int | None) -> str | None:
    return None if score is None else ("strong", "medium", "weak")[2 - score]


def _passed(f: TopicFacts) -> bool:
    return f.confirmations > 0


def _review_due(f: TopicFacts, now: datetime) -> bool:
    if not _passed(f) or f.last_confirmed_at is None:
        return False
    interval = FIRST_REVIEW_AFTER if f.confirmations == 1 else NEXT_REVIEW_AFTER
    return now - f.last_confirmed_at >= interval


def step_states(path: tuple[Step, ...], facts: dict[str, TopicFacts], now: datetime) -> list[StepState]:
    result = []
    for step in path:
        f = facts.get(step.topic, TopicFacts())
        missing = tuple(p for p in step.prereqs if not _passed(facts.get(p, TopicFacts())))
        placement = _placement_label(f.placement_score)
        if f.active_lesson or f.resumable:
            status, reason = IN_PROGRESS, "Занятие начато — продолжишь с того же места"
        elif _review_due(f, now):
            status, reason = REVIEW_DUE, "Пора проверить, что тема держится: 5 минут"
        elif _passed(f):
            status, reason = MASTERED, "Тренировка и контроль пройдены"
        elif missing:
            status, reason = LOCKED, "Сначала: " + ", ".join(missing)
        else:
            status = AVAILABLE
            reason = {
                "strong": "По диагностике — сильная сторона. Можно подтвердить быстро",
                "medium": "По диагностике — есть пробел",
                "weak": "По диагностике — стоит начать с основ",
                None: "Можно начинать",
            }[placement]
        result.append(StepState(step.topic, status, reason, missing, placement))
    return result


def recommended_topic(states: list[StepState]) -> str | None:
    """«Начать здесь»: незаконченное занятие → пора повторить → первая доступная
    ступень, где по диагностике есть пробел → первая доступная → None (всё освоено)."""
    for wanted in (IN_PROGRESS, REVIEW_DUE):
        for s in states:
            if s.status == wanted:
                return s.topic
    available = [s for s in states if s.status == AVAILABLE]
    for s in available:
        if s.placement in ("weak", "medium"):
            return s.topic
    return available[0].topic if available else None


# --- Входная диагностика ----------------------------------------------------------

PLACEMENT_DIFFICULTIES = (1, 2)  # по два задания на ступень: базовое и посложнее
SECONDS_PER_TASK = 40


def placement_running_comment(correct: int, answered: int) -> str:
    """Короткая реплика каждые 5 ответов. Шаблон, а не ИИ: сервиса пока нет."""
    share = correct / answered if answered else 0
    if share >= 0.7:
        return "Пока держишь уверенно. Дальше будет поинтереснее"
    if share >= 0.4:
        return "Где-то уверенно, где-то нет — это нормально, как раз это и ищем"
    return "Сложные попались — не страшно. Карта покажет, откуда начать"


def placement_summary(scores: dict[str, int], path: tuple[Step, ...]) -> tuple[list[str], list[str], str]:
    """Возвращает (сильные темы, точки роста, итоговую реплику)."""
    ordered = [s.topic for s in path if s.topic in scores]
    strong = [t for t in ordered if scores[t] == 2][:3]
    growth = sorted((t for t in ordered if scores[t] < 2), key=lambda t: (scores[t], ordered.index(t)))[:3]
    if growth and strong:
        comment = (f"Лучше всего получается: {', '.join(strong)}. "
                   f"Начнём с темы «{growth[0]}» — там быстрее всего появятся баллы.")
    elif growth:
        comment = f"Начнём с темы «{growth[0]}» — с неё путь пойдёт быстрее всего. Это нормальная точка старта."
    else:
        comment = "Все темы этой части пути ты решил уверенно. Подтверди их на занятиях — это быстро."
    return strong, growth, comment
