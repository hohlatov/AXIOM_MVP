"""
Генераторы заданий по математике: шаблон + случайные числа + вычисленный ответ.

Зачем: занятию нужно около 20 заданий на тему (чек, три блока тренировки,
контроль), а в банке их 5–7. Генератор строит задание так, чтобы ответ был
заведомо верным: сначала выбирается решение (например, корень уравнения), потом
по нему собирается условие. Проверка ответа — обычная (app/core/answer_check.py).

Каждый генератор — чистая функция от random.Random: при одинаковом зерне даёт
одинаковое задание. Так пул в БД воспроизводим, а сид идемпотентен.

Сложность: 1 — базовое действие, 2 — два шага или ловушка со знаком,
3 — уровень «на подумать» внутри части 1.

Содержание не прошло ревью методиста — перед показом ученикам стоит, чтобы
кто-то с педагогическим бэкграундом посмотрел формулировки (как и для банка).
"""
import re
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from random import Random
from typing import Callable


@dataclass(frozen=True)
class GeneratedTask:
    topic: str
    difficulty: int
    question: str
    correct_answer: str
    explanation: str


def num(value: Fraction | int | float) -> str:
    """Точное десятичное представление: 7, -2.5, 0.375. Только для конечных дробей."""
    f = Fraction(value).limit_denominator(10**6)
    if f.denominator == 1:
        return str(f.numerator)
    text = f"{float(f):.6f}".rstrip("0").rstrip(".")
    return text


def signed(value: int) -> str:
    """Слагаемое с видимым знаком: «+ 7», «- 3»."""
    return f"+ {value}" if value >= 0 else f"- {abs(value)}"


def linear(a: int, b: int, var: str = "x") -> str:
    """ax + b в школьной записи: «3x - 7», «-x + 2», «x»."""
    if a == 1:
        head = var
    elif a == -1:
        head = f"-{var}"
    else:
        head = f"{a}{var}"
    return head if b == 0 else f"{head} {signed(b)}"


def _nonzero(rng: Random, lo: int, hi: int) -> int:
    while True:
        v = rng.randint(lo, hi)
        if v != 0:
            return v


# --- Уравнения ------------------------------------------------------------------


def equations(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        x, a, b = _nonzero(rng, -9, 9), rng.randint(2, 9), _nonzero(rng, -15, 15)
        c = a * x + b
        return GeneratedTask(
            "Уравнения", 1, f"Решите уравнение: {linear(a, b)} = {c}", str(x),
            f"Перенесите {b} в правую часть с обратным знаком: {a}x = {c} {signed(-b)} = {c - b}. "
            f"Разделите обе части на {a}: x = {x}.",
        )
    if difficulty == 2:
        x = _nonzero(rng, -9, 9)
        a, c = rng.sample(range(2, 10), 2)
        b = _nonzero(rng, -12, 12)
        d = a * x + b - c * x
        return GeneratedTask(
            "Уравнения", 2, f"Решите уравнение: {linear(a, b)} = {linear(c, d)}", str(x),
            f"Соберите x слева, числа справа: {a}x - {c}x = {d} {signed(-b)}, то есть {a - c}x = {d - b}. "
            f"Разделите на {a - c}: x = {x}.",
        )
    r1, r2 = sorted(rng.sample([v for v in range(-9, 10) if v != 0], 2))
    p, q = -(r1 + r2), r1 * r2
    disc = p * p - 4 * q
    return GeneratedTask(
        "Уравнения", 3,
        f"Решите уравнение: x² {signed(p)}x {signed(q)} = 0. Если корней несколько, в ответ запишите больший",
        str(r2),
        f"D = ({p})² - 4·({q}) = {disc}, √D = {int(disc ** 0.5)}. "
        f"x = ({-p} ± {int(disc ** 0.5)}) / 2, корни {r1} и {r2}. Больший: {r2}.",
    )


# --- Неравенства -----------------------------------------------------------------


def inequalities(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        a, k, b = rng.randint(2, 9), rng.randint(-8, 8), _nonzero(rng, -12, 12)
        strict = rng.random() < 0.5
        c = a * k + b
        sign, answer = (">", k + 1) if strict else ("≥", k)
        return GeneratedTask(
            "Неравенства", 1,
            f"Найдите наименьшее целое решение неравенства: {linear(a, b)} {sign} {c}", str(answer),
            f"{a}x {sign} {c - b}, значит x {sign} {k}. "
            + (f"Строгое неравенство: {k} не подходит, наименьшее целое: {answer}."
               if strict else f"Нестрогое: {k} подходит, это и есть наименьшее целое решение."),
        )
    if difficulty == 2:
        a, k, b = -rng.randint(2, 9), rng.randint(-8, 8), _nonzero(rng, -12, 12)
        c = a * k + b
        return GeneratedTask(
            "Неравенства", 2,
            f"Найдите наименьшее целое решение неравенства: {linear(a, b)} < {c}", str(k + 1),
            f"{a}x < {c - b}. Делим на отрицательное число {a}, знак неравенства меняется: x > {k}. "
            f"Наименьшее целое решение: {k + 1}.",
        )
    r1 = rng.randint(-9, 5)
    r2 = r1 + rng.randint(2, 9)
    count = r2 - r1 - 1
    return GeneratedTask(
        "Неравенства", 3,
        f"Сколько целых решений имеет неравенство (x {signed(-r1)})(x {signed(-r2)}) < 0?", str(count),
        f"Произведение отрицательно между корнями: {r1} < x < {r2}. "
        f"Целые числа строго между ними: от {r1 + 1} до {r2 - 1}, всего {count}.",
    )


# --- Системы уравнений ------------------------------------------------------------


def system_tex(*equations: str) -> str:
    """Система как в учебнике: фигурная скобка слева, уравнения друг под другом (отдельной строкой формулы)."""
    return "$$\\begin{cases} " + " \\\\ ".join(equations) + " \\end{cases}$$"


# Старая запись в строку через запятую (генератор и seed_tasks до 21.11.2026) — для миграции уже выданных заданий
_INLINE_SYSTEMS = (
    re.compile(r"^Решите систему уравнений: (?P<a>[^,$]+=[^,$]+), (?P<b>[^,$]+=[^,$.]+)\. В ответе укажите (?P<v>[xy])$"),
    re.compile(r"^Решите систему: (?P<a>[^,$]+=[^,$]+), (?P<b>[^,$(]+=[^,$(]+?) \(в ответе укажите (?P<v>[xy])\)$"),
)


def textbook_system(question: str) -> str | None:
    """«Решите систему: x + y = 10, x - y = 2 (в ответе укажите x)» → запись с фигурной скобкой; не система — None."""
    for pattern in _INLINE_SYSTEMS:
        m = pattern.match(question.strip())
        if m:
            return (f"Решите систему уравнений {system_tex(m['a'].strip(), m['b'].strip())} "
                    f"В ответе укажите {m['v']}.")
    return None


def systems(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        x, y = rng.randint(-9, 9), rng.randint(-9, 9)
        s, d = x + y, x - y
        return GeneratedTask(
            "Системы", 1,
            f"Решите систему уравнений {system_tex(f'x + y = {s}', f'x - y = {d}')} В ответе укажите x.", str(x),
            f"Сложите уравнения: 2x = {s} {signed(d)} = {2 * x}, x = {x}.",
        )
    if difficulty == 2:
        while True:
            x, y = rng.randint(-6, 6), rng.randint(-6, 6)
            a1, b1, a2, b2 = rng.randint(1, 5), rng.randint(1, 5), rng.randint(1, 5), -rng.randint(1, 5)
            if a1 * b2 - a2 * b1 != 0:
                break
        c1, c2 = a1 * x + b1 * y, a2 * x + b2 * y
        return GeneratedTask(
            "Системы", 2,
            f"Решите систему уравнений "
            f"{system_tex(f'{linear(a1, 0)} {signed(b1)}y = {c1}', f'{linear(a2, 0)} {signed(b2)}y = {c2}')} "
            f"В ответе укажите y.",
            str(y),
            f"Решение системы: x = {x}, y = {y}. Проверка: {a1}·({x}) {signed(b1)}·({y}) = {c1} и "
            f"{a2}·({x}) {signed(b2)}·({y}) = {c2}. Найти его удобно сложением: умножьте уравнения так, "
            f"чтобы коэффициенты при x стали противоположными, и сложите.",
        )
    x, y = rng.sample([v for v in range(-7, 8) if v != 0], 2)
    s, p = x + y, x * y
    return GeneratedTask(
        "Системы", 3,
        f"Известно, что x + y = {s} и xy = {p}. Найдите x² + y²", str(s * s - 2 * p),
        f"x² + y² = (x + y)² - 2xy = {s}² - 2·({p}) = {s * s} {signed(-2 * p)} = {s * s - 2 * p}.",
    )


# --- Проценты ----------------------------------------------------------------------


def percents(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        p = rng.choice([5, 10, 15, 20, 25, 30, 40, 50, 60, 75])
        n = rng.choice([40, 60, 80, 120, 160, 200, 240, 300, 360, 400, 480, 600])
        ans = Fraction(n * p, 100)
        return GeneratedTask(
            "Проценты", 1, f"Найдите {p}% от числа {n}", num(ans),
            f"{p}% это {num(Fraction(p, 100))} от числа. {n} · {num(Fraction(p, 100))} = {num(ans)}.",
        )
    if difficulty == 2:
        p = rng.choice([10, 15, 20, 25, 30, 40])
        price = rng.choice([200, 400, 600, 800, 1000, 1200, 1500, 2000, 2400])
        up = rng.random() < 0.5
        new = Fraction(price * (100 + p if up else 100 - p), 100)
        word = "подорожал" if up else "подешевел"
        return GeneratedTask(
            "Проценты", 2, f"Товар стоил {price} рублей и {word} на {p}%. Сколько рублей он стоит теперь?",
            num(new),
            f"Новая цена составляет {100 + p if up else 100 - p}% от старой: "
            f"{price} · {num(Fraction(100 + p if up else 100 - p, 100))} = {num(new)} рублей.",
        )
    p = rng.choice([5, 10, 12, 15, 20, 25, 30, 40, 50])
    old = rng.choice([200, 400, 500, 800, 1000, 1200, 2000])
    new = old * (100 + p) // 100
    return GeneratedTask(
        "Проценты", 3, f"Зарплата была {old} рублей, а стала {new} рублей. На сколько процентов она выросла?",
        str(p),
        f"Рост: {new} - {old} = {new - old} рублей. Доля от старой суммы: {new - old} / {old} = "
        f"{num(Fraction(new - old, old))}, то есть {p}%.",
    )


# --- Прогрессии ----------------------------------------------------------------------


def progressions(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        a1, d, n = rng.randint(-10, 15), _nonzero(rng, -6, 7), rng.randint(6, 20)
        an = a1 + (n - 1) * d
        return GeneratedTask(
            "Прогрессии", 1,
            f"Арифметическая прогрессия: a₁ = {a1}, d = {d}. Найдите a{n}", str(an),
            f"aₙ = a₁ + (n - 1)d = {a1} + {n - 1}·({d}) = {an}.",
        )
    if difficulty == 2:
        a1, d, n = rng.randint(-5, 12), _nonzero(rng, -4, 6), rng.randint(5, 15)
        s = n * (2 * a1 + (n - 1) * d) // 2
        return GeneratedTask(
            "Прогрессии", 2,
            f"Арифметическая прогрессия: a₁ = {a1}, d = {d}. Найдите сумму первых {n} членов", str(s),
            f"Sₙ = (2a₁ + (n - 1)d) · n / 2 = (2·{a1} + {n - 1}·({d})) · {n} / 2 = {s}.",
        )
    b1, q, n = rng.choice([1, 2, 3, -1, -2, 5]), rng.choice([2, 3, -2]), rng.randint(4, 7)
    bn = b1 * q ** (n - 1)
    return GeneratedTask(
        "Прогрессии", 3,
        f"Геометрическая прогрессия: b₁ = {b1}, q = {q}. Найдите b{n}", str(bn),
        f"bₙ = b₁ · qⁿ⁻¹ = {b1} · ({q})^{n - 1} = {bn}.",
    )


# --- Функции ---------------------------------------------------------------------------


def functions(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        k, b, x0 = _nonzero(rng, -6, 6), rng.randint(-10, 10), rng.randint(-6, 6)
        y = k * x0 + b
        return GeneratedTask(
            "Функции", 1, f"Функция задана формулой y = {linear(k, b)}. Найдите y при x = {x0}", str(y),
            f"Подставьте x = {x0}: y = {k}·({x0}) {signed(b)} = {y}.",
        )
    if difficulty == 2:
        k, x0, b = _nonzero(rng, -6, 6), rng.randint(-8, 8), rng.randint(-10, 10)
        v = k * x0 + b
        return GeneratedTask(
            "Функции", 2, f"При каком значении x функция y = {linear(k, b)} принимает значение {v}?", str(x0),
            f"Решите уравнение {linear(k, b)} = {v}: {k}x = {v - b}, x = {x0}.",
        )
    p, q = 2 * _nonzero(rng, -6, 6), rng.randint(-10, 10)
    return GeneratedTask(
        "Функции", 3, f"Найдите абсциссу вершины параболы y = x² {signed(p)}x {signed(q)}", str(-p // 2),
        f"Абсцисса вершины x₀ = -b / (2a) = -({p}) / 2 = {-p // 2}.",
    )


# --- Вероятность -----------------------------------------------------------------------


def probability(rng: Random, difficulty: int) -> GeneratedTask:
    if difficulty == 1:
        total = rng.choice([4, 5, 8, 10, 20, 25])
        red = rng.randint(1, total - 1)
        ans = Fraction(red, total)
        return GeneratedTask(
            "Вероятность", 1,
            f"В коробке {red} красных и {total - red} синих шаров. Наугад достают один. "
            f"Найдите вероятность того, что он красный",
            num(ans),
            f"Благоприятных исходов {red}, всего {total}. P = {red} / {total} = {num(ans)}.",
        )
    if difficulty == 2:
        total = rng.choice([20, 25, 40, 50])
        bad = rng.randint(1, total // 2)
        ans = Fraction(total - bad, total)
        return GeneratedTask(
            "Вероятность", 2,
            f"На экзамене {total} билетов, ученик не выучил {bad} из них. "
            f"Найдите вероятность того, что ему попадётся выученный билет",
            num(ans),
            f"Выученных билетов {total} - {bad} = {total - bad}. P = {total - bad} / {total} = {num(ans)}.",
        )
    n = rng.choice([2, 3])
    m = rng.randint(0, n)
    ans = Fraction(comb(n, m), 2 ** n)
    word = "дважды" if n == 2 else "трижды"
    return GeneratedTask(
        "Вероятность", 3,
        f"Монету бросают {word}. Найдите вероятность того, что орёл выпадет ровно {m} раз(а)",
        num(ans),
        f"Всего исходов 2^{n} = {2 ** n}. Исходов, где орёл ровно {m} раз(а): C({n}, {m}) = {comb(n, m)}. "
        f"P = {comb(n, m)} / {2 ** n} = {num(ans)}.",
    )


GENERATORS: dict[str, Callable[[Random, int], GeneratedTask]] = {
    "Уравнения": equations,
    "Неравенства": inequalities,
    "Системы": systems,
    "Проценты": percents,
    "Прогрессии": progressions,
    "Функции": functions,
    "Вероятность": probability,
}


def generate_pool(topic: str, per_difficulty: int) -> list[GeneratedTask]:
    """Детерминированный пул уникальных заданий темы: одинаков при каждом запуске."""
    gen = GENERATORS[topic]
    pool: list[GeneratedTask] = []
    for difficulty in (1, 2, 3):
        seen: set[str] = set()
        attempt = 0
        while len(seen) < per_difficulty and attempt < per_difficulty * 50:
            task = gen(Random(f"{topic}:{difficulty}:{attempt}"), difficulty)
            attempt += 1
            if task.question not in seen:
                seen.add(task.question)
                pool.append(task)
    return pool
