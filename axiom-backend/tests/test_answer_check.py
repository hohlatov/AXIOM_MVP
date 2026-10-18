"""Сравнение ответов: форматы учеников и базы знаний (LaTeX), docs/architecture/ai-integration.md, фаза 2."""
import json
import re
from pathlib import Path

import pytest

from app.core.answer_check import answers_match, normalize_answer

KB = json.loads((Path(__file__).resolve().parents[1] / "app" / "content" / "kb_tasks.json").read_text(encoding="utf-8"))
TASKS = [i for i in KB["items"] if i["kind"] == "task"]


@pytest.mark.parametrize("a, b", [
    # прежнее поведение
    ("7", "7"), ("2.50", "2.5"), ("2,5", "2.5"), ("1/2", "0,5"), ("  -5 ", "-5"), ("ДА", "да"),
    # LaTeX из базы знаний
    ("$2{,}5$", "2,5"), ("$-0{,}6$", "-0.6"), (r"$\dfrac{5}{3}$", "5/3"), (r"$-\dfrac{5}{3}$", "-5/3"),
    (r"$-\dfrac{5}{3}$", "−5/3"), ("$21\\,420$ руб.", "21420"), ("$750$ руб.", "750 руб"), ("$20$ г", "20"),
    (r"на $15\%$", "15"), (r"$35\%$", "35%"), ("35%", "35"), ("21 420", "21420"),
    # множества: порядок и разделители неважны
    (r"$-6;\ 0$", "0; -6"), (r"$3;\ 4$", "4, 3"), ("3; 4", "3 и 4"), (r"$-4;\ \dfrac{2}{3}$", "2/3; -4"),
    (r"$36$; $\dfrac{1}{36}$", "1/36, 36"), ("x = 3", "3"),
    # точки и интервалы
    (r"$(9;\ 3)$", "(9;3)"), (r"$(2;\ 0{,}5)$", "(2; 0,5)"), (r"$(2;\ 0{,}5)$", "(2;0.5)"), ("(2,3)", "(2; 3)"),
    (r"$(-\infty;\ -4]$", "(-∞; -4]"), (r"$(-\infty;\ -4]$", "(-inf, -4]"), (r"$[4;\ +\infty)$", "[4; inf)"),
    (r"$(-\infty;\ -3) \cup (3;\ +\infty)$", "(3; +∞) ∪ (-∞; -3)"),
    (r"$(4;\ 0)$ и $(0;\ 6)$", "(0; 6) и (4; 0)"),
])
def test_equivalent_answers(a, b):
    assert answers_match(a, b) and answers_match(b, a), (normalize_answer(a), normalize_answer(b))


@pytest.mark.parametrize("a, b", [
    ("7", "8"), ("2.5", "2.6"), ("1/3", "0.33"), ("2x", "2"), ("2x+1", "2x+2"),
    ("-3", "3"), ("1/0", "0"), ("", "0"),
    (r"$-4;\ 0$", "-4"), ("3; 4", "3; 5"), ("3; 4", "3; 4; 5"),
    ("(2; 3)", "(3; 2)"),                       # точка: порядок координат важен
    ("(-3; 4]", "(-3; 4)"), ("[0; 1)", "(0; 1)"),  # интервал: скобки важны
    ("(-inf; 2]", "[-inf; 2]"), ("(1; 2)", "[1; 2]"),
    ("корней нет", "0"),
])
def test_different_answers(a, b):
    assert not answers_match(a, b), (normalize_answer(a), normalize_answer(b))


def test_canonical_form_is_stable():
    """Повторная нормализация не меняет результат — иначе сравнение зависело бы от числа проходов."""
    for t in TASKS:
        for text in [t["correct_answer"]] + [h["answer"] for h in t["error_hints"]]:
            once = normalize_answer(text)
            assert once and normalize_answer(once) == once, (t["external_id"], text, once)


def _typed(answer: str) -> str:
    """Как ученик набрал бы эталон с клавиатуры: без $, с запятой, без LaTeX-пробелов."""
    s = answer.replace("$", "").replace("{,}", ",").replace("\\ ", " ").replace("\\,", " ")
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    return s.replace("\\infty", "∞").replace("\\cup", "∪").replace("\\%", "%")


def test_every_kb_reference_accepts_its_typed_form():
    for t in TASKS:
        assert answers_match(_typed(t["correct_answer"]), t["correct_answer"]), (
            t["external_id"], t["correct_answer"], normalize_answer(t["correct_answer"]))


def test_no_distractor_equals_the_reference_answer():
    """Критично для классификации ошибок: неверный ответ не должен засчитываться верным."""
    for t in TASKS:
        for h in t["error_hints"]:
            assert not answers_match(h["answer"], t["correct_answer"]), (
                t["external_id"], t["correct_answer"], h["answer"])


def test_distractors_of_one_task_are_distinguishable():
    """Иначе по ответу нельзя однозначно назвать ошибку."""
    for t in TASKS:
        forms = [normalize_answer(h["answer"]) for h in t["error_hints"]]
        assert len(forms) == len(set(forms)), (t["external_id"], forms)


def test_interval_answers_the_way_students_write_them():
    """№13 и неравенства: дети пишут «U» вместо «∪», «беск» вместо «∞» и неравенствами вместо промежутков."""
    correct = "(-∞; -4) ∪ (8; +∞)"
    for ok in ("(-∞; -4) U (8; +∞)", "(-inf;-4)u(8;inf)", "(-беск; -4) ∪ (8; +бесконечность)",
               "x < -4 или x > 8", "x>8; x<-4", "-4 > x или 8 < x", "(8; +∞), (-∞; -4)"):
        assert answers_match(ok, correct), ok
    for wrong in ("(-∞; -4] ∪ (8; +∞)", "x < -4", "x < -4 или x >= 8", "(-4; 8)"):
        assert not answers_match(wrong, correct), wrong
    assert answers_match("-4 ≤ x < 8", "[-4; 8)") and answers_match("x ≥ 2,5", "[2,5; +∞)")
    # условия на разные величины — не объединение промежутков
    assert answers_match("k>0, b>0", "k>0, b>0") and not answers_match("k>0, b>0", "k>0, b<0")
    assert not answers_match("x>0 или y>0", "(0; +∞)")
