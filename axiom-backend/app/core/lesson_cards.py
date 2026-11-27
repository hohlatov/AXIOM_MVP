"""
Занятие «Пути» на карточках движка Валентины — правила без БД и сети.

Ход занятия тот же, что на нашем банке (app/core/lesson.py): чек → развилка → тренировка блоками → контроль, или
повторение. Меняется источник заданий: цель урока (навык) выбирает её движок по истории ученика, карточки нужного
навыка и уровня — тоже её движок (axiom-ai, app/lesson_api.py). Здесь — какой навык и уровень просить на каждом шаге.

Правила подстройки (схема урока Валентины, 11.2026):
- справился сам — растёт серия, после трёх подряд сложнее (как на нашем банке);
- справился со второй попытки после разбора — засчитано «с помощью», уровень не растёт, следующая карточка того же
  уровня без помощи (повтор не идёт в серию — app/api/v1/lessons.py);
- ошибка повторилась (две подряд) — следующая карточка проверяет предпосылку навыка; верный ответ на неё возвращает
  к цели.

Docs: docs/product/lesson-design-discussion.md.
"""

from pydantic import ValidationError

from app.schemas.learning import TopicLessonOut

# ступень «Пути» → номер ОГЭ в её банке. «Проценты» и «Системы» у неё не покрыты — остаются на нашем банке.
CARD_TOPICS: dict[str, int] = {"Уравнения": 9, "Неравенства": 13, "Функции": 11, "Прогрессии": 14, "Вероятность": 10}

CARRY = ("source", "number", "card_branch", "skill_id", "skill", "prereq_skill", "prereq_title", "check_plan",
         "explain", "receipts", "review_skills", "topic_lesson")
MAX_RECEIPTS = 100        # больше её API не принимает
MAX_SEEN = 200
UNAVAILABLE = "Занятие сейчас недоступно. Ответы сохранены, попробуй через пару минут."

CONTROL_PLAN = ((2, "none"), (2, "transfer"), (3, "transfer"))
REVIEW_LEVELS = (1, 2, 2, 3, 3)


def number_for(topic: str) -> int | None:
    return CARD_TOPICS.get(topic)


def card_plan(number: int, goal: dict) -> dict:
    """Поля плана занятия по карточкам из ответа её /lesson/target."""
    target = goal["skill_id"]
    prereq = (goal.get("prerequisite") or {}).get("skill_id")
    first = [(prereq, 1)] if prereq else [(target, 1)]
    return {
        "source": "cards", "number": number, "card_branch": goal.get("branch") or "", "skill_id": target,
        "skill": goal.get("skill") or "", "prereq_skill": prereq,
        "prereq_title": (goal.get("prerequisite") or {}).get("skill") or None,
        # чек: основа (или цель), затем цель на трёх уровнях — как её диагностика «предпосылка + цель»
        "check_plan": [list(x) for x in (*first, (target, 1), (target, 2), (target, 3))],
        "explain": None, "receipts": [],
        # урок каталога Валентины с навыком цели: вступление, теория, типичная ошибка, итог (schemas TopicLessonOut)
        "topic_lesson": topic_lesson(goal.get("topic_lesson")),
    }


def topic_lesson(raw) -> dict | None:
    """Урок каталога из ответа её /lesson/target в виде для плана; не тот формат — без урока, занятие идёт как прежде."""
    if not isinstance(raw, dict):
        return None
    try:
        return TopicLessonOut.model_validate(raw).model_dump()
    except ValidationError:
        return None


def pick(plan: dict, stage: str, difficulty: int, index: int) -> tuple[str, int, str]:
    """(навык, уровень, related) для следующей карточки этапа. related — как в её choose_card: none/base/transfer."""
    target = plan["skill_id"]
    if stage == "check":
        skill, level = plan["check_plan"][index]
        return skill, level, "none"
    if stage == "control":
        level, related = CONTROL_PLAN[index]
        return target, level, related
    if stage == "review":
        skills = plan.get("review_skills") or [target]
        return skills[index % len(skills)], REVIEW_LEVELS[index], "none"
    focus = (plan.get("training") or {}).get("focus") or target
    if focus != target:
        return focus, 1, "none"                    # проверяем предпосылку на простом
    related = "base" if difficulty == 1 else "transfer" if difficulty == 3 else "none"
    return target, difficulty, related


def after_training_answer(training: dict, correct: bool, prereq: str | None, target: str) -> dict:
    """Предпосылка после повторной ошибки и возврат к цели. Серии и уровень уже обновил lesson.adapt."""
    tr = dict(training)
    focus = tr.get("focus")
    if focus and focus != target:
        if correct:
            tr["focus"] = None                     # основа держится — обратно к цели
    elif not correct and prereq and tr.get("bad", 0) == 2:
        tr["focus"] = prereq
    return tr


def check_skill_of(plan: dict, card_id: str) -> str:
    """Навык карточки чека — для разбора «где не сошлось»."""
    for cid, (skill, _level) in zip(plan.get("check", {}).get("tasks", []), plan.get("check_plan", [])):
        if cid == card_id:
            return skill
    return plan["skill_id"]
