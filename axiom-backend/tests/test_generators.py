"""
Независимая проверка генераторов заданий (app/content/generators.py).

Тест не доверяет генератору: он разбирает текст условия и сам решает задачу,
а потом сравнивает с ответом. Ошибка в шаблоне задания для ученика хуже, чем
отсутствие задания, поэтому каждая сложность каждой темы прогоняется на сотнях
зёрен.
"""
import re
from fractions import Fraction
from itertools import product
from math import comb
from random import Random

import pytest

from app.content.generators import GENERATORS, generate_pool
from app.core.answer_check import answers_match

SEEDS = range(300)


def _lin(expr: str, var: str = "x") -> tuple[int, int]:
    """«3x - 7» → (3, -7); «-x + 2» → (-1, 2); «x» → (1, 0)."""
    m = re.fullmatch(rf"\s*(-?\d*){var}\s*(?:([+-])\s*(\d+))?\s*", expr)
    assert m, f"не разобрано: {expr!r}"
    coef = m.group(1)
    a = -1 if coef == "-" else 1 if coef == "" else int(coef)
    b = 0 if m.group(2) is None else int(m.group(3)) * (1 if m.group(2) == "+" else -1)
    return a, b


def _signed(text: str) -> int:
    """«+ 7» / «- 3» → 7 / -3."""
    sign, value = text.split()
    return int(value) * (1 if sign == "+" else -1)


def _check(topic: str, difficulty: int, q: str, answer: str) -> None:
    ans = Fraction(answer)

    if topic == "Уравнения" and difficulty == 1:
        left, c = q.removeprefix("Решите уравнение: ").split(" = ")
        a, b = _lin(left)
        assert a * ans + b == int(c)
    elif topic == "Уравнения" and difficulty == 2:
        left, right = q.removeprefix("Решите уравнение: ").split(" = ")
        (a, b), (c, d) = _lin(left), _lin(right)
        assert a != c and a * ans + b == c * ans + d
    elif topic == "Уравнения" and difficulty == 3:
        m = re.search(r"x² ([+-] \d+)x ([+-] \d+) = 0", q)
        p, qq = _signed(m.group(1)), _signed(m.group(2))
        roots = [r for r in range(-50, 51) if r * r + p * r + qq == 0]
        assert roots and ans == max(roots)

    elif topic == "Неравенства" and difficulty in (1, 2):
        m = re.search(r": (.+) (>|≥|<) (-?\d+)$", q)
        a, b = _lin(m.group(1))
        sign, c = m.group(2), int(m.group(3))
        ok = {">": lambda v: a * v + b > c, "≥": lambda v: a * v + b >= c, "<": lambda v: a * v + b < c}[sign]
        assert ok(ans) and not ok(ans - 1), "ответ должен быть наименьшим целым решением"
    elif topic == "Неравенства" and difficulty == 3:
        m = re.search(r"\(x ([+-] \d+)\)\(x ([+-] \d+)\) < 0", q)
        r1, r2 = -_signed(m.group(1)), -_signed(m.group(2))
        assert ans == sum(1 for v in range(-100, 101) if (v - r1) * (v - r2) < 0)

    elif topic == "Системы" and difficulty == 1:
        s, d = map(int, re.search(r"x \+ y = (-?\d+) \\\\ x - y = (-?\d+)", q).groups())
        assert 2 * ans == s + d
    elif topic == "Системы" and difficulty == 2:
        eqs = re.findall(r"(-?\d*x) ([+-] \d+)y = (-?\d+)", q)
        (x1, y1, c1), (x2, y2, c2) = [(_lin(x)[0], _signed(y), int(c)) for x, y, c in eqs]
        det = x1 * y2 - x2 * y1
        assert det != 0 and ans == Fraction(x1 * c2 - x2 * c1, det)
    elif topic == "Системы" and difficulty == 3:
        s, p = map(int, re.search(r"x \+ y = (-?\d+) и xy = (-?\d+)", q).groups())
        assert ans == s * s - 2 * p

    elif topic == "Проценты" and difficulty == 1:
        p, n = map(int, re.search(r"Найдите (\d+)% от числа (\d+)", q).groups())
        assert ans == Fraction(p * n, 100)
    elif topic == "Проценты" and difficulty == 2:
        price, word, p = re.search(r"стоил (\d+) рублей и (\w+) на (\d+)%", q).groups()
        factor = 100 + int(p) if word == "подорожал" else 100 - int(p)
        assert ans == Fraction(int(price) * factor, 100)
    elif topic == "Проценты" and difficulty == 3:
        old, new = map(int, re.search(r"была (\d+) рублей, а стала (\d+)", q).groups())
        assert ans == Fraction(new - old, old) * 100

    elif topic == "Прогрессии" and difficulty == 1:
        a1, d, n = map(int, re.search(r"a₁ = (-?\d+), d = (-?\d+)\. Найдите a(\d+)", q).groups())
        assert ans == a1 + (n - 1) * d
    elif topic == "Прогрессии" and difficulty == 2:
        a1, d, n = map(int, re.search(r"a₁ = (-?\d+), d = (-?\d+)\. Найдите сумму первых (\d+)", q).groups())
        assert ans == sum(a1 + i * d for i in range(n))
    elif topic == "Прогрессии" and difficulty == 3:
        b1, qq, n = map(int, re.search(r"b₁ = (-?\d+), q = (-?\d+)\. Найдите b(\d+)", q).groups())
        assert ans == b1 * qq ** (n - 1)

    elif topic == "Функции" and difficulty == 1:
        expr, x0 = re.search(r"y = (.+)\. Найдите y при x = (-?\d+)", q).groups()
        k, b = _lin(expr)
        assert ans == k * int(x0) + b
    elif topic == "Функции" and difficulty == 2:
        expr, v = re.search(r"функция y = (.+) принимает значение (-?\d+)\?", q).groups()
        k, b = _lin(expr)
        assert k * ans + b == int(v)
    elif topic == "Функции" and difficulty == 3:
        p = _signed(re.search(r"y = x² ([+-] \d+)x", q).group(1))
        assert ans == Fraction(-p, 2)

    elif topic == "Вероятность" and difficulty == 1:
        red, blue = map(int, re.search(r"(\d+) красных и (\d+) синих", q).groups())
        assert ans == Fraction(red, red + blue)
    elif topic == "Вероятность" and difficulty == 2:
        total, bad = map(int, re.search(r"(\d+) билетов, ученик не выучил (\d+)", q).groups())
        assert ans == Fraction(total - bad, total)
    elif topic == "Вероятность" and difficulty == 3:
        n = 2 if "дважды" in q else 3
        m = int(re.search(r"ровно (\d+) раз", q).group(1))
        outcomes = list(product("ОР", repeat=n))
        assert ans == Fraction(sum(1 for o in outcomes if o.count("О") == m), len(outcomes))
        assert ans == Fraction(comb(n, m), 2 ** n)
    else:
        pytest.fail(f"нет проверки для {topic}/{difficulty}")


@pytest.mark.parametrize("topic", sorted(GENERATORS))
@pytest.mark.parametrize("difficulty", [1, 2, 3])
def test_generated_answers_are_correct(topic, difficulty):
    for seed in SEEDS:
        task = GENERATORS[topic](Random(seed), difficulty)
        assert task.topic == topic and task.difficulty == difficulty
        assert task.explanation and task.correct_answer in task.explanation, task
        # ответ в той форме, в какой его вводит ученик, проходит обычную проверку
        assert answers_match(task.correct_answer, task.correct_answer)
        _check(topic, difficulty, task.question, task.correct_answer)


@pytest.mark.parametrize("topic", sorted(GENERATORS))
def test_pool_is_deterministic_and_unique(topic):
    first, second = generate_pool(topic, 12), generate_pool(topic, 12)
    assert [t.question for t in first] == [t.question for t in second]
    assert len({t.question for t in first}) == len(first)
    # у части шаблонов мало различных условий (монета 2–3 раза — 7 вариантов),
    # поэтому требуем не ровно 12, а хотя бы 5 уникальных на каждый уровень
    for difficulty in (1, 2, 3):
        assert sum(1 for t in first if t.difficulty == difficulty) >= 5, (topic, difficulty)


def test_answers_are_finite_decimals_not_float_noise():
    for topic, gen in GENERATORS.items():
        for difficulty in (1, 2, 3):
            for seed in range(100):
                answer = gen(Random(seed), difficulty).correct_answer
                assert re.fullmatch(r"-?\d+(\.\d{1,6})?", answer), (topic, answer)


def test_inline_systems_become_textbook_systems():
    """Старая запись в строку (seed_tasks, генератор до 21.11.2026) → фигурная скобка, уравнения друг под другом."""
    from app.content.generators import textbook_system
    assert textbook_system("Решите систему: x + y = 10, x - y = 2 (в ответе укажите x)") == (
        "Решите систему уравнений $$\\begin{cases} x + y = 10 \\\\ x - y = 2 \\end{cases}$$ В ответе укажите x.")
    assert textbook_system("Решите систему уравнений: 3x + 2y = -4, x - 5y = 7. В ответе укажите y") == (
        "Решите систему уравнений $$\\begin{cases} 3x + 2y = -4 \\\\ x - 5y = 7 \\end{cases}$$ В ответе укажите y.")
    assert textbook_system("Известно, что x + y = 3 и xy = 2. Найдите x² + y²") is None
    assert textbook_system("Решите систему $\\begin{cases} x = 3y, \\\\ x + 2y = 15. \\end{cases}$") is None
