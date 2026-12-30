"""Безопасный разбор математики из недоверенного текста (реплики ученика и ответы модели).

`parse_expr` из SymPy выполняет строку через eval: без защиты `__import__("os")…` в сообщении ученика — это код,
а `9^9^9` занимает процессор навсегда. Поэтому строка доходит до него только отсюда и только после трёх проверок:
1) одни разрешённые знаки; слов нет: любая буква — переменная, кроме `sqrt` и `pi`, имена Python и SymPy недостижимы;
2) дерево без вычислений — небольшое, с числами и степенями школьного размера;
3) вычисление — только для дерева, прошедшего пункт 2.
Любой отказ — None: диагностика не судит о том, что не разобрала.

Выполнение кода это исключает, зависание — нет: SymPy может надолго задуматься и над короткой записью. Поэтому
вызывать разбор текста ученика только в отдельном процессе с пределом по времени (dx_worker.py).
"""
from __future__ import annotations

import re
from functools import lru_cache

import sympy as sp
from sympy.parsing.sympy_parser import convert_xor, implicit_multiplication_application, parse_expr, standard_transformations

MAX_LENGTH = 160
MAX_DEPTH = 8            # вложенность скобок
MAX_DIGITS = 12
MAX_NODES = 60
MAX_ROOTS = 6
MAX_EXPONENT = 100
MAX_BITS = 160           # размер числа, которое может получиться: до 48 цифр
MAX_TERMS = 200          # слагаемых после раскрытия скобок
MAX_CORE = 10 ** 9       # из большего числа множитель из-под корня не выносим

_TRANSFORMATIONS = standard_transformations + (implicit_multiplication_application, convert_xor)
_ALLOWED = re.compile(r"[0-9A-Za-zπ+\-*/^().]+")
# «1e9» — число с порядком, «0x10» — шестнадцатеричное, «5j» — мнимое, «E1» — функция SymPy: в школьной записи их нет;
# точка бывает только в дроби
_NOT_SCHOOL = re.compile(r"\d[eEjJ]|[A-Za-z]\d|(?<![\d.])0[xXbBoO]\w|//|\*{3,}|(?<!\d)\.|\.(?!\d)|\d\.\d+\.")
_WORD = re.compile(r"[A-Za-zπ]+")
_NAME = re.compile(r"sqrt|pi|π|[A-Za-z]")


class _Unsafe(ValueError):
    pass


def _prepare(text: str) -> str | None:
    if not text or len(text) > MAX_LENGTH or not _ALLOWED.fullmatch(text) or _NOT_SCHOOL.search(text):
        return None
    if any(len(run.replace(".", "")) > MAX_DIGITS for run in re.findall(r"[\d.]+", text)):
        return None
    depth = 0
    for char in text:
        depth += (char == "(") - (char == ")")
        if depth < 0 or depth > MAX_DEPTH:
            return None
    if depth:
        return None
    return _WORD.sub(lambda m: "*".join(_NAME.findall(m.group(0))), text)     # «ab» → «a*b»


def _names(text: str, euler: bool) -> dict[str, object]:
    names: dict[str, object] = {n: sp.Symbol(n) for n in set(_NAME.findall(text)) - {"sqrt", "pi", "π"}}
    if euler and "e" in names:
        names["e"] = sp.E
    return {**names, "sqrt": sp.sqrt, "pi": sp.pi, "π": sp.pi}


def _exponent(node: sp.Basic) -> float:
    """Показатель: число из цифр и четырёх действий, без степеней и корней внутри; с буквами — тоже без них."""
    if any(isinstance(n, sp.Pow) and n.exp != -1 for n in sp.preorder_traversal(node)) or _size(node)[0] > 60:
        raise _Unsafe
    if node.free_symbols:
        return 1.0
    value = abs(float(node))
    if value > MAX_EXPONENT:
        raise _Unsafe
    return max(value, 1.0)


def _size(node: sp.Basic) -> tuple[float, float]:
    """Верхняя оценка (бит в числе, слагаемых после раскрытия) — считается по дереву, без вычислений."""
    if isinstance(node, sp.Rational):
        return node.p.bit_length() + node.q.bit_length() - 1, 1
    if not node.args:
        return (40, 1) if isinstance(node, sp.Float) else (1, 1)
    if isinstance(node, sp.Pow):
        power = _exponent(node.exp)
        root = isinstance(node.exp, sp.Rational) and node.exp.q > 1
        if root and any(isinstance(n, sp.Pow) and n.exp != -1 and not isinstance(n.exp, sp.Integer) for n in sp.preorder_traversal(node.base)):
            raise _Unsafe                                    # корень из корня: в ОГЭ не встречается, а считается долго
        bits, terms = _size(node.base)
        bits, terms = bits * power, terms ** power if terms > 1 else 1
    elif isinstance(node, (sp.Add, sp.Mul)):
        parts = [_size(a) for a in node.args]
        bits = sum(b for b, _ in parts)
        terms = float(sum(t for _, t in parts)) if isinstance(node, sp.Add) else 1.0
        if isinstance(node, sp.Mul):
            for _, t in parts:
                terms *= t
    else:
        raise _Unsafe
    if bits > MAX_BITS or terms > MAX_TERMS:
        raise _Unsafe
    return bits, terms


def _tree(text: str, euler: bool) -> sp.Expr:
    tree = parse_expr(text, transformations=_TRANSFORMATIONS, local_dict=_names(text, euler), evaluate=False)
    if not isinstance(tree, sp.Expr):
        raise _Unsafe
    nodes = list(sp.preorder_traversal(tree))
    if len(nodes) > MAX_NODES:
        raise _Unsafe
    _size(tree)
    if sum(isinstance(n, sp.Pow) and isinstance(n.exp, sp.Rational) and n.exp.q > 1 for n in nodes) > MAX_ROOTS:
        raise _Unsafe
    return tree


@lru_cache(maxsize=2048)
def parse(text: str, *, evaluate: bool = True, euler: bool = False) -> sp.Expr | None:
    """Строка школьной записи (уже приведённая к знакам SymPy) → выражение; None — не разобрано или небезопасно."""
    prepared = _prepare(text)
    if prepared is None:
        return None
    try:
        tree = _tree(prepared, euler)
        if not evaluate:
            return tree
        value = parse_expr(prepared, transformations=_TRANSFORMATIONS, local_dict=_names(prepared, euler), evaluate=True)
        return value if isinstance(value, sp.Expr) else None
    except Exception:  # noqa: BLE001 — любой сбой разбора: не судим
        return None


_POWER = re.compile(r"\*\*\s*(\((?:[^()]|\([^()]*\))*\)|\w+)")


def catalog_formula_is_small(expr: str, params: dict[str, object]) -> bool:
    """Формула каталога (`a**(m*n)`) доверенная, но значения в неё подставляются из текста ученика.
    Проверяем их размер и каждый показатель, начиная с внутренних: он должен остаться школьным."""
    for name in set(re.findall(r"[A-Za-z_]\w*", expr)) & params.keys():
        value = params[name]
        if isinstance(value, int):
            value = sp.Integer(value)
        if isinstance(value, sp.Basic):
            try:
                _size(value)
            except _Unsafe:
                return False
    for exponent in _POWER.findall(expr):
        if exponent.isdigit():
            continue
        if not catalog_formula_is_small(exponent, params):
            return False
        value = sp.sympify(exponent, locals=params)
        if value.is_number and not (isinstance(value, sp.Rational) and abs(value) <= MAX_EXPONENT and value.q <= 10):
            return False
    return True
