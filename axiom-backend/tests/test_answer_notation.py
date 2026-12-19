"""Единое правило записи числового ответа (app/core/answer_notation.py, гипотеза E1, docs/qa/answer-notation.md).

Здесь — сам разбор и его подключение: наш проверщик (тренажёр через record_answer) и передача ответа в её движок
(практика №6–15). Сквозной замер по банку обоих проверщиков — docs/qa/answer_notation_set.py."""
from fractions import Fraction

import pytest
from sqlalchemy import func, select

import app.db.session as db_session
from app.core import answer_notation as n
from app.core.answer_check import ambiguity_for_task, answers_match
from app.models.trainer import TaskAttempt


@pytest.mark.parametrize("answer, correct", [
    ("-6; 0", "-6; 0"), ("0; -6", "-6; 0"), ("-6, 0", "-6; 0"), ("-6 и 0", "-6; 0"), ("x=-6; x=0", "-6; 0"),
    ("x1=-6; x2=0", "-6; 0"), ("x₁=-6; x₂=0", "-6; 0"), ("x_1 = -6; x_2 = 0", "-6; 0"), ("x=-6,x=0", "-6; 0"),
    ("−6; 0", "-6; 0"), ("2,5", "2.5"), ("2.5", "2.5"), ("5/2", "2.5"), ("2,50", "2.5"), ("2 1/2", "2.5"),
    ("x=2,5", "2.5"), ("2,5 см", "2.5"), ("21 420 руб.", "21420"), ("15", "на $15\\%$"), ("0,69", "$0{,}69$"),
    ("-0,7; -3", "$-3$ и $-0{,}7$"), ("-1/3; 2", "$-\\dfrac{1}{3}$; $2$"),
    ("3 7/12", "$3\\frac{7}{12}$"), ("43/12", "$3\\frac{7}{12}$"),   # смешанное число в LaTeX
])
def test_same_value_in_any_notation(answer, correct):
    assert n.same_value(answer, correct) is True
    assert answers_match(answer, correct) is True
    assert ambiguity_for_task(answer, correct) is None


@pytest.mark.parametrize("answer, correct", [
    ("-6,0", "-6; 0"),      # −6,0 или −6 и 0
    ("-6 0", "-6; 0"),      # пробел между числами — не разделитель ответов
    ("-6 0", "-60"),        # раньше сервер склеивал в −60 и засчитывал
    ("1 5", "15"),
    ("-1/3 2", "-1/3; 2"),  # реальный ответ ученика на проде (вариант ОГЭ)
    ("2, 5", "2,5"),        # одно число с пробелом после запятой
])
def test_ambiguous_is_never_counted_and_asks_to_clarify(answer, correct):
    assert answers_match(answer, correct) is False
    message = ambiguity_for_task(answer, correct)
    assert message and f"«{answer}»" in message and "«;»" in message


@pytest.mark.parametrize("answer, correct", [
    ("-6; 1", "-6; 0"), ("-6", "-6; 0"), ("6; 0", "-6; 0"), ("2,4", "2.5"), ("0,15", "на $15\\%$"),
    ("x=2,6", "2.5"), ("2 1/3", "2.5"),
    ("37/12", "$3\\frac{7}{12}$"),   # раньше засчитывалось: эталон склеивался в 37/12
])
def test_wrong_value_is_wrong_whatever_the_notation(answer, correct):
    assert answers_match(answer, correct) is False
    assert ambiguity_for_task(answer, correct) is None


@pytest.mark.parametrize("answer", ["не знаю", "(-2;+∞)", "1/0", "2x", "0,33(3) 2", "√4"])
def test_unrecognized_is_left_to_the_checker(answer):
    """Не число — модуль запись не трогает: «не знаю» или интервал вместо числа — честная ошибка, а не повод
    переспрашивать (иначе переспрос подсказывал бы форму ответа)."""
    assert n.read(answer, n.NUMBER).status == n.UNRECOGNIZED
    assert n.for_engine(answer, n.NUMBER) == answer
    assert ambiguity_for_task(answer, "4") is None


def test_one_number_with_comma_is_a_decimal_when_one_answer_is_expected():
    assert n.read("-6,5", n.NUMBER).values == (Fraction(-13, 2),)
    assert n.read("-6,5", n.NUMBER_SET, expected_count=1).status == n.RECOGNIZED
    assert n.read("-6,5", n.NUMBER_SET).status == n.AMBIGUOUS        # её карточка: сколько корней — неизвестно


def test_non_numeric_references_keep_the_old_check():
    for correct in ("(-3; 4]", "x<-4 или x>8", "2x+1", "правильная", "(2; 3)"):
        assert n.kind_of(correct) is None and n.same_value("1", correct) is None
    assert ambiguity_for_task("3 1", "31", options=["a", "b", "c"]) is None    # с вариантами — не трогаем


def test_engine_gets_the_students_numbers_without_prefix_and_units():
    assert n.for_engine("x₁=-6; x₂=0", n.NUMBER_SET) == "-6; 0"
    assert n.for_engine("2,5 см", n.NUMBER) == "2,5"
    assert n.for_engine("6/8", n.NUMBER) == "6/8"                  # форму дроби проверяет её движок
    assert n.for_engine("2 1/2", n.NUMBER) == "2 1/2"
    ref = n.reference("$-3$ и $-0{,}7$")
    assert n.for_engine("x1=-0,7; x2=-3", n.NUMBER_SET, ref) == "-3; -0,7"   # порядок эталона: её ОГЭ сверяет строкой


def test_engine_kind_only_for_short_numeric_cards():
    assert n.engine_kind({"answer_type": "number", "workspace_type": "short"}) == n.NUMBER
    assert n.engine_kind({"answer_type": "number_set", "workspace_type": "short"}) == n.NUMBER_SET
    for task in ({"answer_type": "interval", "workspace_type": "short"}, {"answer_type": "number", "workspace_type": "solution"},
                 {"answer_type": "text"}, None):
        assert n.engine_kind(task) is None


async def test_trainer_asks_to_clarify_and_records_nothing(client, auth_headers):
    headers, _ = auth_headers
    task = (await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=headers)).json()
    r = await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": task["id"], "answer": "4 6"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "answer_ambiguous" and "«4 6»" in r.json()["detail"]["message"]
    async with db_session.AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(TaskAttempt)) == 0

    right = "4" if "2 + 2" in task["question"] else "6"
    ok = await client.post("/api/v1/trainer/submit", headers=headers, json={"task_id": task["id"], "answer": f"x = {right} шт."})
    assert ok.status_code == 200 and ok.json()["is_correct"] is True


@pytest.mark.parametrize("answer, correct, ok", [
    ("15/14", "1.071", True), (r"\frac{15}{14}", "1.071", True), ("1 1/14", "1.071", True), ("1,071", "1.071", True),
    ("72/7", "10.285", True), ("7/3", "2.3333333333333335", True), ("2/6", "0.333333", True), ("-4/3", "-1.333333", True),
    ("16/14", "1.071", False), ("-15/14", "1.071", False), ("1,072", "1.071", False),
    ("126/1000", "0.125", False), ("70/99", "0.7", False), ("1/3", "0.33", False),
])
def test_exact_fraction_matches_rounded_reference(answer, correct, ok):
    """Банк хранит часть ответов округлёнными: точная дробь — тот же ответ, соседние числа — нет."""
    assert answers_match(answer, correct) is ok


def test_every_rounded_answer_of_the_bank_accepts_the_exact_fraction():
    import re
    from fractions import Fraction
    from app.content.oge_import import load_bank
    checked = 0
    for t in load_bank()["tasks"]:
        if t["oge_number"] not in (6, 10) or not re.fullmatch(r"\d+\.\d{3,}", t["answer"]):
            continue
        for p, q in re.findall(r"\\frac\{(\d+)\}\{(\d+)\}", t["solution"]):
            if Fraction(int(p), int(q)) != Fraction(t["answer"]) and abs(int(p) / int(q) - float(t["answer"])) < 1e-3:
                assert answers_match(f"{p}/{q}", t["answer"]), t["external_id"]
                checked += 1
    assert checked >= 17
