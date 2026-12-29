"""
Входная диагностика на движке Валентины (её placement.py, с 22.11.2026). Чистые функции без БД.

Её диагностика проверяет номера 6–19 первой части ОГЭ: по номеру задание ОГЭ, затем второе задание (если решено) или
лёгкая карточка-проба (если нет) — 1–2 задания на номер, до 28. Итог по номеру — strong / basic / partial / gap.
Наш «Путь» идёт по темам, поэтому итог номера переводится в отметку темы 0..2 (как у прежней диагностики):
только для тем, у которых есть свой номер ОГЭ (CARD_TOPICS). «Проценты» и «Системы» своего номера в 6–19 не имеют —
отметки у них нет, и это честнее, чем угадывать её по соседнему номеру.

Сид и ответы хранит наш сервер (learning_sessions.plan): ученик не может подменить историю или выбрать задания.
"""
from app.core.lesson_cards import CARD_TOPICS

ENGINE = "oge"
NUMBER_TOPIC: dict[int, str] = {n: t for t, n in CARD_TOPICS.items()}
# strong — оба задания номера; basic — одно из двух; partial — задание ОГЭ не вышло, проба решена; gap — ничего
STATUS_SCORE = {"strong": 2, "basic": 1, "partial": 1, "gap": 0}
MAX_QUESTIONS = 28
GEOMETRY_NUMBERS = 5               # номера 15–19
# её пояснение («завершена до этого номера») неверно для номера, прерванного между двумя заданиями
NOT_CHECKED_NOTE = "Проверка завершена раньше, чем номер проверен до конца."
SECONDS_PER_QUESTION = 50          # у неё «20–25 минут» на 28 заданий


def topic_scores(result: dict) -> dict[str, int]:
    """Отметки тем пути 0..2 по итогу её диагностики. Непроверенные номера (досрочное завершение) не дают отметки."""
    scores = {}
    for item in result.get("numbers") or []:
        topic = NUMBER_TOPIC.get(item.get("number"))
        if topic and item.get("status") in STATUS_SCORE:
            scores[topic] = STATUS_SCORE[item["status"]]
    return scores


def finished_answers(plan: dict) -> list[dict]:
    """Ответы по законченным номерам. Завершили между двумя заданиями номера — его ответ в итог не идёт: движок оценил бы
    номер по одному заданию, а пояснение говорит о двух."""
    answers = plan.get("answers") or []
    question = plan.get("question") or {}
    if answers and question.get("number") == answers[-1].get("number"):
        return answers[:-1]
    return answers


def geometry_risk(result: dict) -> bool:
    """Риск по геометрии – только когда проверены все пять номеров. Движок сравнивает с порогом сумму по проверенным,
    и у завершившего досрочно она мала, даже если решено всё."""
    geometry = result.get("geometry") or {}
    return bool(geometry.get("risk")) and int(geometry.get("checked") or 0) >= GEOMETRY_NUMBERS


def summary(result: dict) -> str:
    """Фраза итога на «ты», как весь сайт. Числа и пороги — движка; его собственная фраза (result["summary"]) — на «вы»."""
    checked = int(result.get("checked_numbers") or 0)
    if not checked:
        return "Диагностика завершена до первого ответа. Пройди её, чтобы получить свой маршрут."
    level = (result.get("level") or {}).get("title") or ""
    text = (f"Предварительный уровень — «{level}». Скорее всего, ты решишь около {float(result.get('expected_points') or 0):.0f} "
            f"из {checked} проверенных заданий первой части (номера 6–19). Это оценка по одному-двум заданиям на номер, "
            "она уточнится, когда начнёшь тренироваться.")
    if geometry_risk(result):
        text += " Обрати внимание на геометрию: для положительной отметки на ОГЭ нужны баллы за геометрические задания."
    return text


def remaining_minutes(answered: int, max_questions: int = MAX_QUESTIONS) -> int:
    left = max(0, max_questions - answered)
    return max(1, round(left * SECONDS_PER_QUESTION / 60)) if left else 0


def answers_for_engine(answers: list[dict]) -> list[dict]:
    """В её движок — только id вопроса и ответ (время ответа остаётся у нас)."""
    return [{"question_id": a["question_id"], "answer": a.get("answer") or ""} for a in answers]
