"""Поиск типичной ошибки в свободной реплике ученика (misconception_dx.py Валентины, снимок d5cb845; без модели).

`diagnose_text(subtopic_id, text)`: из текста берутся математические выражения и названные числа; выражения
сопоставляются с шаблонами подписей каталога (унификация деревьев sympy), по связанным параметрам вычисляется «что
получилось бы по неверному правилу», и если именно это число ученик и назвал — диагноз. Для квадратных уравнений и
прогрессий параметры связываются из записи уравнения / данных прогрессии в тексте.

Правило отказа: нет совпадения — нет диагноза (`abstain`). Неверная карточка хуже её отсутствия.

Наши правки: текст ученика разбирает safe_math (у Валентины — parse_expr, то есть eval), размер чисел в формулах
каталога ограничен; разбор ответа по дистракторам банка не взят.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from itertools import permutations
from pathlib import Path
from typing import Any

import sympy as sp
from sympy.parsing.sympy_parser import convert_xor, implicit_multiplication_application, parse_expr, standard_transformations

from . import safe_math
from .math_check import _as_set, equal, normalize, parse_math

CATALOG = Path(__file__).resolve().parents[1] / "data" / "misconceptions" / "catalog.json"
_T = standard_transformations + (implicit_multiplication_application, convert_xor)
_ORD = {"первый": 1, "второй": 2, "третий": 3, "четвёртый": 4, "четвертый": 4, "пятый": 5, "шестой": 6, "седьмой": 7,
        "восьмой": 8, "девятый": 9, "десятый": 10, "одиннадцатый": 11, "двенадцатый": 12, "тринадцатый": 13,
        "четырнадцатый": 14, "пятнадцатый": 15, "шестнадцатый": 16, "семнадцатый": 17, "восемнадцатый": 18,
        "девятнадцатый": 19, "двадцатый": 20, "тридцатый": 30}
_WORDS = {"двух": 2, "трёх": 3, "трех": 3, "четырёх": 4, "четырех": 4, "пяти": 5, "шести": 6, "семи": 7, "восьми": 8,
          "девяти": 9, "десяти": 10, "одиннадцати": 11, "двенадцати": 12, "пятнадцати": 15, "двадцати": 20}


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def entries(subtopic_id: str | None = None) -> list[dict[str, Any]]:
    items = catalog()["misconceptions"]
    return [m for m in items if subtopic_id is None or m["subtopic_id"] == subtopic_id]


# ---------------------------------------------------------------- разбор текста

def _pre(s: str) -> str:
    s = s.replace("\\pm", "±")
    s = s.replace("{,}", ",").replace("\\ ", " ").replace("\\,", "").replace("\\;", " ")
    s = re.sub(r"\\d?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", s)  # \frac{9}{16} до \sqrt{…}: вложенные скобки
    s = re.sub(r"\\d?frac(\d)(\d)", r"((\1)/(\2))", s)                 # \dfrac12 → (1)/(2)
    s = re.sub(r"\\d?frac(\d)\{([^{}]*)\}", r"((\1)/(\2))", s)         # \dfrac7{121}
    s = re.sub(r"\\d?frac\{([^{}]*)\}(\d)", r"((\1)/(\2))", s)
    s = re.sub(r"\\sqrt\s*([0-9A-Za-z]+)", r"sqrt(\1)", s)             # \sqrt 2, \sqrt6 → sqrt(2)
    s = re.sub(r"\\dots|\\ldots|…", "", s)
    return s


def parse_struct(s: str) -> sp.Basic | None:
    """Дерево выражения без упрощения (для сопоставления с шаблоном)."""
    try:
        e = safe_math.parse(normalize(_pre(s)), evaluate=False)
        return None if e is None else _canon(e)
    except Exception:  # noqa: BLE001
        return None


def _canon(e: sp.Basic) -> sp.Basic:
    """Убрать множители 1 и одноэлементные Mul/Add, чтобы 1/(…) и (…)^(-1) выглядели одинаково."""
    if isinstance(e, (sp.Mul, sp.Add)):
        args = [_canon(a) for a in e.args]
        if isinstance(e, sp.Mul):
            args = [a for a in args if a != 1] or [sp.Integer(1)]
        if len(args) == 1:
            return args[0]
        return e.func(*args, evaluate=False)
    if e.args:
        return e.func(*[_canon(a) for a in e.args], evaluate=False) if not e.is_Atom else e
    return e


def math_snippets(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"\$([^$]+)\$", text)]


def stated_values(text: str, exclude: set[str] | None = None) -> list[sp.Basic]:
    """Что ученик называет числом: все $…$ как значения, «±a», числа вне формул; цитаты ответа («в ответах 625») не считаются."""
    out: list[sp.Basic] = []
    for m in re.finditer(r"\$([^$]+)\$", text):
        s = m.group(1).strip()
        if (exclude and s in exclude) or _KEY.search(text[max(0, m.start() - 60):m.start()]) or _NOT.search(text[max(0, m.start() - 12):m.start()]):
            continue
        for part in s.split("="):
            if exclude and part.strip() in exclude:
                continue
            st = _as_set(_pre(part))
            if st:
                out.extend(st); continue
            v = parse_math(_pre(part))
            if v is not None:
                out.append(v)
    plain = re.sub(r"\$[^$]+\$", lambda mm: " " * len(mm.group(0)), text)
    for m in re.finditer(r"(?<![\w$^_{])-?\d+(?:[.,]\d+)?(?:/\d+)?(?![\w$}])", plain):
        if _KEY.search(plain[max(0, m.start() - 60):m.start()]):
            continue
        v = parse_math(m.group(0))
        if v is not None:
            out.append(v)
    return out


_CUE = re.compile(r"(получа\w*|получил\w*|ответ\w*|у меня|написал\w*|выходит|итого|равн\w*|значит|то есть|сумм\w*|произведен\w*|корн\w*|знаменател\w*|членов|будет|это|взял\w*|посчитал\w*|считаю|:)\W{0,3}$", re.I)
_KEY = re.compile(r"(в ответ\w*(?:\s+\$?\d+\$?)?(?:\s+(?:просто|было|стоит|написано|почему-то))?|правильн\w*\s+ответ\w*|учител\w*\s+(?:написал\w*|сказал\w*|поставил\w*)|в учебнике\s+ответ\w*|в книге|по ключу|должно быть|а надо)\W{0,12}$", re.I)
_NOT = re.compile(r"\b(а не|но не|вместо)\s*$", re.I)   # «0,28, а не 2,8»: отвергнутое значение — не ответ ученика
_THEN = re.compile(r"(получа\w*|получил\w*|выходит|итого|значит|то есть|будет|ответ\w*)\W{0,3}$", re.I)
_GIVEN = re.compile(r"^\s*[abdqnSp](_\{?\d+\}?)?\s*$")   # «b_1 = 16», «q = 3», «n = 5» — данные задачи, не результат


def result_values(text: str, allow_cont: bool = True) -> list[sp.Basic]:
    """Числа в позиции результата: правые части равенств и значения сразу после слов-маркеров («получаю», «ответ»…).
    allow_cont — считать ли продолжение перечисления («$-2$ и $-3$») результатом: нужно для множеств корней, но для
    одиночных значений даёт ложные совпадения с перебором вариантов."""
    out: list[sp.Basic] = []
    last_end = -100
    for m in re.finditer(r"\$([^$]+)\$", text):
        s = m.group(1).strip(); parts = s.split("=")
        if (len(parts) == 2 and _GIVEN.match(parts[0]) and re.fullmatch(r"\s*-?[\d.,/]+\s*", parts[1])
                and not _THEN.search(text[max(0, m.start() - 40):m.start()])):
            continue                                                  # данные задачи: «b_1 = 16», «q = 3»
        if len(parts) > 1 and "x" in parts[0] and parts[0].strip() != "x" and parts[-1].strip() == "0":
            continue                                                  # само уравнение «… = 0»
        before = text[max(0, m.start() - 40):m.start()]
        if _KEY.search(text[max(0, m.start() - 60):m.start()]):
            continue                                                  # цитата правильного ответа
        cont = allow_cont and m.start() - last_end <= 6 and re.search(r"(\bи\b|,|;)\s*$", before)
        cand = parts[1:] if len(parts) > 1 else ([s] if (_CUE.search(before) or cont) else [])
        if cand:
            last_end = m.end()
        for part in cand:
            st = _as_set(_pre(part))
            if st:
                out.extend(st); continue
            v = parse_math(_pre(part))
            if v is not None:
                out.append(v)
    plain = re.sub(r"\$[^$]+\$", " ", text)
    for m in re.finditer(r"(?<![\w$^_{])-?\d+(?:[.,]\d+)?(?:/\d+)?(?![\w$}])", plain):
        if _KEY.search(plain[max(0, m.start() - 60):m.start()]):
            continue
        if _CUE.search(plain[max(0, m.start() - 40):m.start()]):
            v = parse_math(m.group(0))
            if v is not None:
                out.append(v)
    return out


def key_values(text: str) -> list[sp.Basic]:
    """Числа, которые ученик цитирует из ответа/учебника («в ответах 625», «учитель написал 25») — не его результат."""
    out: list[sp.Basic] = []
    for m in re.finditer(r"\$([^$]+)\$", text):
        if _KEY.search(text[max(0, m.start() - 60):m.start()]):
            for part in m.group(1).split("="):
                st = _as_set(_pre(part)); v = parse_math(_pre(part))
                if st: out.extend(st)
                elif v is not None: out.append(v)
    plain = re.sub(r"\$[^$]+\$", " ", text)
    for m in re.finditer(r"(?<![\w$^_{])-?\d+(?:[.,]\d+)?(?:/\d+)?(?![\w$}])", plain):
        if _KEY.search(plain[max(0, m.start() - 60):m.start()]):
            v = parse_math(m.group(0))
            if v is not None: out.append(v)
    return out


def _minus(vals: list[sp.Basic], drop: list[sp.Basic]) -> list[sp.Basic]:
    return [v for v in vals if not any(equal(v, d) for d in drop)]


# ---------------------------------------------------------------- унификация шаблонов

def _is_param(p: sp.Basic) -> bool:
    return isinstance(p, sp.Symbol)


def unify(pat: sp.Basic, expr: sp.Basic, binds: dict[str, sp.Basic]) -> dict[str, sp.Basic] | None:
    if _is_param(pat):
        if not (expr.is_number or isinstance(expr, sp.Symbol)):
            return None
        if isinstance(expr, sp.Mul) and all(a.is_Number for a in expr.args) and sum(bool(a.is_negative) for a in expr.args) >= 2:
            return None                                    # «−(−5)» — отдельная запись (вычитание отрицательного), не просто число
        if pat.name in binds:
            return binds if equal(binds[pat.name], expr) else None
        return {**binds, pat.name: expr}
    if isinstance(pat, sp.Mul) and len(pat.args) == 2 and pat.args[0] == -1 and _is_param(pat.args[1]) and expr.is_Number:
        return unify(pat.args[1], -expr, binds)                    # «-n» в шаблоне против числа −2
    if pat.is_Number:
        return binds if expr.is_Number and pat == expr else None
    if isinstance(pat, sp.Mul) and not isinstance(expr, sp.Mul) and len(pat.args) == 2 and (isinstance(expr, sp.Pow) or not expr.is_number):
        return unify(pat, sp.Mul(sp.Integer(1), expr, evaluate=False), binds)   # a/b против 1/2 → a = 1
    if (isinstance(pat, sp.Mul) and len(pat.args) == 2 and isinstance(expr, sp.Mul) and len(expr.args) == 2 and expr.args[0] == -1
            and isinstance(expr.args[1], sp.Mul) and len(expr.args[1].args) == 2 and all(a.is_Number for a in expr.args[1].args)):
        u, v = expr.args[1].args                           # «− 3·(−4)» → (−3)·(−4): минус относится к положительному множителю
        u, v = (-u, v) if u.is_positive else (u, -v)
        return unify(pat, sp.Mul(u, v, evaluate=False), binds)
    if type(pat) is not type(expr) or len(pat.args) != len(expr.args):
        return None
    if (isinstance(pat, sp.Mul) and all(_is_param(a) for a in pat.args) and all(a.is_number for a in expr.args)
            and any(isinstance(a, sp.Pow) and a.exp == -1 for a in expr.args)):
        return None                                        # «3,6 : 0,4» — деление чисел, а не произведение a·b
    if isinstance(pat, (sp.Add, sp.Mul)):
        for perm in permutations(expr.args):
            b: dict[str, sp.Basic] | None = binds
            for p, e in zip(pat.args, perm):
                b = unify(p, e, b)
                if b is None:
                    break
            if b is not None:
                return b
        return None
    b = binds
    for p, e in zip(pat.args, expr.args):
        b = unify(p, e, b)
        if b is None:
            return None
    return b


@lru_cache(maxsize=256)
def template(task: str) -> sp.Basic | None:
    """Шаблон подписи как дерево с параметрами-символами; None, если `task` — не выражение (уравнение, S_n…)."""
    if re.search(r"[A-Za-zА-Яа-я]{3,}|_", re.sub(r"sqrt|Abs", "", task)):
        return None
    try:
        t = _canon(parse_expr(task.replace(":", "/"), transformations=_T, local_dict={"sqrt": sp.sqrt}, evaluate=False))
        return None if isinstance(t, sp.Symbol) else t
    except Exception:  # noqa: BLE001
        return None


def _core(n: Any) -> sp.Basic:
    """Бесквадратная часть числа: core(48) = 3 (48 = 16·3)."""
    from sympy.ntheory.factor_ import core
    if abs(n) > safe_math.MAX_CORE:
        raise ValueError("слишком большое число под корнем")
    return sp.Integer(core(int(n), 2))


def eval_sig(expr: str, params: dict[str, Any]) -> sp.Basic | frozenset | None:
    loc = {k: (sp.nsimplify(v) if isinstance(v, (int, float)) else v) for k, v in params.items()}
    loc.update({"sqrt": sp.sqrt, "Abs": sp.Abs, "core": _core})
    try:
        e = expr.strip()
        if not safe_math.catalog_formula_is_small(e, loc):
            return None
        if e.startswith("{") and e.endswith("}"):
            return frozenset(sp.sympify(p, locals=loc) for p in e[1:-1].split(","))
        return sp.sympify(e, locals=loc)
    except Exception:  # noqa: BLE001
        return None


def _needed(expr: str) -> set[str]:
    return set(re.findall(r"[A-Za-z_]\w*", expr)) - {"sqrt", "Abs", "lcm", "core", "And", "Ne", "Eq"}


# ---------------------------------------------------------------- связывание параметров из задач

def bind_equation(task: str, snippets: list[str], fixed: dict[str, sp.Basic]) -> list[tuple[dict[str, Any], str]]:
    """Подпись вида «a*x + b = c»: обе части уравнения из реплики сопоставляются с частями шаблона."""
    sides = [template(t.strip()) if t.strip() not in ("c", "d") else sp.Symbol(t.strip()) for t in task.split("=")]
    if len(sides) != 2 or any(t is None for t in sides):
        return []
    out: list[tuple[dict[str, Any], str]] = []
    for s in snippets:
        parts = s.split("=")
        if len(parts) != 2:
            continue
        exprs = [parse_struct(t) for t in parts]
        if any(e is None for e in exprs) or not any(e.free_symbols for e in exprs):
            continue
        if any(isinstance(e, sp.Symbol) for e in exprs):
            continue                                                  # «x = 8» — это ответ, а не уравнение задания
        binds = unify(sides[0], exprs[0], dict(fixed))
        binds = unify(sides[1], exprs[1], binds) if binds is not None else None
        if binds is not None:
            out.append((binds, s))
    return out


def variable_bindings(literal: list[str], snippets: list[str]) -> list[dict[str, sp.Basic]]:
    """«x» в подписи — это переменная задания; у ученика она может называться иначе: (a + 6)², 5y − 8."""
    if not literal:
        return [{}]
    if literal != ["x"]:
        return [{v: sp.Symbol(v) for v in literal}]
    letters = {c for s in snippets for c in re.findall(r"(?<![A-Za-z\\])[abcmnptyz](?![A-Za-z_])", s)}
    return [{"x": sp.Symbol(v)} for v in ["x", *sorted(letters)]]


def bind_quadratic(text: str) -> dict[str, Any] | None:
    x = sp.Symbol("x")
    for s in math_snippets(text):
        if "x" not in s:
            continue
        if "=" not in s:
            if not re.search(r"уравнен|виет|корн|дискриминант", text, re.I):
                continue
            s = s + " = 0"                                            # «x^2 - 11x + 24 по Виету»: уравнение подразумевается
        lhs, rhs = s.split("=", 1)
        L, R = parse_math(_pre(lhs), ["x"]), parse_math(_pre(rhs), ["x"])
        if L is None or R is None:
            continue
        try:
            poly = sp.Poly(sp.expand(L - R), x)
        except Exception:  # noqa: BLE001
            continue
        if poly.degree() != 2:
            continue
        a, b, c = [sp.nsimplify(v) for v in poly.all_coeffs()]
        p = {"a": a, "b": b, "c": c, "D": b**2 - 4*a*c, "p": b/a, "q": c/a}
        if c == 0:
            p["k"] = -b/a
        return p
    return None


def _seq_terms(snippet: str) -> tuple[list[sp.Basic], bool, sp.Basic | None]:
    """«3, 6, 12, …», «1 + 3 + 9 + 27», «7, 11, …, 43» → (первые члены, есть ли многоточие, последний член)."""
    has_dots = bool(re.search(r"\\dots|\\ldots|…|\.\.\.", snippet))
    body = re.sub(r"\\dots|\\ldots|…|\.\.\.", "~", snippet)
    parts = [t.strip() for t in re.split(r"\s*[,+]\s*", body) if t.strip()]
    vals = [parse_math(_pre(t)) if t != "~" else None for t in parts]
    if len(parts) < 3 or any(v is None for t, v in zip(parts, vals) if t != "~"):
        return [], False, None
    first = [v for t, v in zip(parts, vals) if t != "~"]
    last = first[-1] if has_dots and parts[-1] != "~" else None
    head = [v for t, v in zip(parts, vals) if t != "~"][: (len(first) - 1 if last is not None else len(first))]
    return head, has_dots, last


def bind_progression(text: str, subtopic_id: str) -> dict[str, Any] | None:
    p: dict[str, Any] = {}
    geo = subtopic_id.startswith("6.3"); seq_done = False
    for sm in re.finditer(r"\$([^$]+)\$", text):
        sn = sm.group(1).strip()
        parts = [t.strip() for t in sn.split("=")]
        if len(parts) == 2 and parts[0] in ("d", "q") and _THEN.search(text[max(0, sm.start() - 40):sm.start()]):
            continue                                       # «значит d = 5» — результат ученика, а не данные задачи
        if len(parts) == 2 and (v := parse_math(_pre(parts[1]))) is not None:
            m = re.fullmatch(r"([ab])_\{?(\d+)\}?", _pre(parts[0]))
            if m:
                idx = int(m.group(2))
                if idx == 1: p["b1" if m.group(1) == "b" else "a1"] = v
                else: p["bn" if m.group(1) == "b" else "an"] = v; p.setdefault("n", idx)
            elif parts[0] in ("d", "q", "n"):
                p[parts[0]] = int(v) if parts[0] == "n" else v
        elif len(parts) == 1 and not seq_done:
            head, dots, last = _seq_terms(parts[0])
            if head:
                seq_done = True
                if geo:
                    p.setdefault("b1", head[0]); p.setdefault("b2", head[1]); p.setdefault("b3", head[2])
                    if head[0] != 0: p.setdefault("q", head[1] / head[0])
                else:
                    p.setdefault("a1", head[0]); p.setdefault("d", head[1] - head[0])
                if last is not None:
                    p.setdefault("bn" if geo else "an", last)
                elif not dots:
                    p.setdefault("n", len(head)); p.setdefault("bn" if geo else "an", head[-1])
    from .spoken_math import ORD_STEM, _TENS
    ord_re = r"(?:(" + "|".join(_TENS) + r")\s+)?(" + "|".join(sorted(ORD_STEM, key=len, reverse=True)) + r")(?:ый|ой|ий)"
    ord_pat = ord_re + (r"\s+(?:член\w*\s*)?(?:—|-|–|:|=|равен|равно)?\s*\$?(-?\d+(?:[.,]\d+)?)\$?" if re.search(r"член", text, re.I) else r"\s+член\w*\s*(?:—|-|–|:|=)?\s*\$?(-?\d+(?:[.,]\d+)?)\$?")
    for m in re.finditer(ord_pat, text, re.I):
        k = _TENS.get((m.group(1) or "").lower(), 0) + ORD_STEM[m.group(2).lower()]; v = parse_math(m.group(3))
        if v is None or k < 1: continue
        if k == 1: p.setdefault("b1" if geo else "a1", v)
        else: p.setdefault("bn" if geo else "an", v); p.setdefault("n", k)
    word, key = ("знаменатель", "q") if geo else ("разность", "d")   # «разность 3» — так данные пишут в условии
    m = re.search(rf"\b{word}\s+\$?(-?\d+(?:[.,]\d+)?(?:/\d+)?)\$?", text, re.I)
    if m and (v := parse_math(m.group(1))) is not None:
        p.setdefault(key, v)
    m = re.search(r"(?:первых\s+)?(\w+|\$\d+\$|\d+)\s+член", text)
    if m:
        w = m.group(1).strip("$").lower()
        if w.isdigit(): p.setdefault("n", int(w))
        elif w in _WORDS: p.setdefault("n", _WORDS[w])
    for w, k in _ORD.items():
        if re.search(rf"\b{w}\b", text, re.I) and k > 1:
            p.setdefault("n", k); break
    m = re.search(r"S_\{?(\d+)\}?", text)
    if m: p.setdefault("n", int(m.group(1)))
    for m in re.finditer(r"(?:[ab])_\{?(\d+)\}?", text):
        if int(m.group(1)) > 1: p.setdefault("n", int(m.group(1)))
    if geo:
        if "n" not in p and {"b1", "q", "bn"} <= p.keys() and p["q"] not in (0, 1) and p["b1"] != 0:
            k = sp.log(p["bn"] / p["b1"], p["q"]); k = sp.nsimplify(k)
            if k.is_integer: p["n"] = int(k) + 1
    else:
        if "an" not in p and {"a1", "d", "n"} <= p.keys(): p["an"] = p["a1"] + p["d"] * (p["n"] - 1)
        if "d" not in p and {"a1", "an", "n"} <= p.keys() and p["n"] != 1: p["d"] = (p["an"] - p["a1"]) / (p["n"] - 1)
        if "n" not in p and {"a1", "d", "an"} <= p.keys() and p["d"] != 0:
            k = sp.nsimplify((p["an"] - p["a1"]) / p["d"])
            if k.is_integer: p["n"] = int(k) + 1
    pct = re.search(r"(\d+)\$?\s*(?:руб|₽).*?(\d+)\$?\s*%.*?(\d+)\$?\s*(?:год|лет)", text, re.S)
    if pct: p.update({"S": sp.Integer(pct.group(1)), "p": sp.Integer(pct.group(2)), "k": sp.Integer(pct.group(3))})
    roots = re.search(r"корн\w*\s+\$?(-?\d+)\$?\s+и\s+\$?(-?\d+)", text)
    if roots: p["r1"], p["r2"] = sp.Integer(roots.group(1)), sp.Integer(roots.group(2))
    return p or None


# ---------------------------------------------------------------- неравенства



_SIDE = r"(?:\\d?frac\{[^{}]*\}\{[^{}]*\}|(?<=\d)[.,](?=\d)|[\dx()+\-−*/\s])"
_INEQ = re.compile(rf"([-−]?\s*[\dx(\\]{_SIDE}*?)\s*(\\leqslant|\\geqslant|\\leq|\\geq|\\le|\\ge|≤|≥|<|>)\s*((?:[-−]\s*)?[\dx(\\]{_SIDE}*)")


def sign_flip(text: str, mode: str = "flip") -> str | None:
    """Линейное неравенство с отрицательным коэффициентом при x, а в ответе знак тот же, что в записи:
    «-5x > -180 … x > 36». Возвращает ошибочный ответ или None. Ответы промежутком не разбираются."""
    x = sp.Symbol("x")
    tasks: list[tuple[bool, sp.Basic]] = []
    answers: list[tuple[bool, sp.Basic, str]] = []
    plain = text.replace("$", "")                          # ученик пишет «-4x < 20» без формульной разметки
    plain = re.sub(r"\bx\s+больше(?:\s+чем)?\s+(?=[-−]?\s*\d)", "x > ", plain)
    plain = re.sub(r"\bx\s+меньше(?:\s+чем)?\s+(?=[-−]?\s*\d)", "x < ", plain)
    for m in _INEQ.finditer(plain):
        parts = [m.group(1).strip(), m.group(2), m.group(3).strip().rstrip(".")]
        if _KEY.search(plain[max(0, m.start() - 60):m.start()]):
            continue
        left, right = parse_math(_pre(parts[0]), ["x"]), parse_math(_pre(parts[2]), ["x"])
        if left is None or right is None:
            continue
        greater = parts[1] in (">", "≥") or parts[1].startswith("\\ge")
        if left == x and right.is_number:
            answers.append((greater, right, m.group(0).strip()))
        elif right == x and left.is_number:
            answers.append((not greater, left, m.group(0).strip()))
        else:
            try:
                poly = sp.Poly(sp.expand(left - right), x)
            except Exception:  # noqa: BLE001
                continue
            if poly.degree() == 1 and poly.all_coeffs()[0].is_negative:
                a, b = poly.all_coeffs()
                tasks.append((greater, -b / a))
    for greater, bound in tasks:
        for answer_greater, value, written in answers:
            if mode == "bound":                            # «−7x < 35 … x > 5»: потерян минус у границы
                if bound != 0 and equal(value, -bound) and not any(equal(v, bound) for _, v, _ in answers):
                    return written
                continue
            if answer_greater == greater and equal(value, bound):
                if any(g != greater and equal(v, bound) for g, v, _ in answers):
                    continue                              # «x < −7… ой, нет, x > −7»: ученик сам исправился
                return written
    return None


# ---------------------------------------------------------------- диагностика

def _matches_stated(value: sp.Basic | frozenset, stated: list[sp.Basic]) -> bool:
    if isinstance(value, frozenset):
        return all(any(equal(v, s) for s in stated) for v in value)
    return any(equal(value, s) for s in stated)


def _reversed(src: str, wrong: sp.Basic | frozenset, snippets: list[str]) -> bool:
    """Запись-источник стоит в цепочке равенств только после «неверного» значения: правило применено в обратную сторону."""
    if isinstance(wrong, frozenset):
        return False
    seen = False
    for s in snippets:
        parts = [t.strip() for t in s.split("=")]
        if src.strip() not in parts:
            continue
        i = parts.index(src.strip())
        vals = [parse_math(_pre(t), ["x"]) for t in parts]
        if any(v is not None and equal(v, wrong) for v in vals[i + 1:]):
            return False
        if any(v is not None and equal(v, wrong) for v in vals[:i]):
            seen = True
    return seen


def _correct_written(src: str, correct: sp.Basic, text: str) -> bool:
    """Среди записей ученика есть выражение, равное верному результату и не являющееся самим заданием
    (цитаты ответа — «в ответах x^4» — не считаются)."""
    task = parse_struct(src)
    for m in re.finditer(r"\$([^$]+)\$", text):
        if _KEY.search(text[max(0, m.start() - 60):m.start()]):
            continue
        for part in m.group(1).split("="):
            e = parse_struct(part)
            if e is None or (task is not None and sp.srepr(e) == sp.srepr(task)):
                continue
            v = parse_math(_pre(part), [str(x) for x in correct.free_symbols])
            if v is not None and v.free_symbols and equal(v, correct):
                return True
    return False


def _computed_correctly(src: str, wrong: sp.Basic | frozenset, correct: sp.Basic, snippets: list[str]) -> bool:
    """В цепочке равенств сразу за записью-источником стоит верное значение, а «неверного» в ней нет."""
    if isinstance(wrong, frozenset):
        return False
    found = False
    for s in snippets:
        parts = [t.strip() for t in s.split("=")]
        if src.strip() not in parts[:-1]:
            continue
        vals = [parse_math(_pre(t), ["x"]) for t in parts[parts.index(src.strip()) + 1:]]
        if any(v is not None and equal(v, wrong) for v in vals):
            return False                                   # «7^0 = 1 … я написал 7^0 = 0»: неверное равенство тоже есть
        if any(v is not None and equal(v, correct) for v in vals):
            found = True
    return found


def _only_before(src: str, wrong: sp.Basic | frozenset, text: str) -> bool:
    """«Неверное» значение встречается только до записи-источника: «из √27 выношу 9, получается 9√3»."""
    if isinstance(wrong, frozenset) or f"${src}$" not in text:
        return False
    i = text.rindex(f"${src}$")
    after = stated_values(text[i + len(src) + 2:])
    before = stated_values(text[:i])
    return _matches_stated(wrong, before) and not _matches_stated(wrong, after)


_FIN = re.compile(r"(получа\w*|получил\w*|выходит|итого|значит|то есть|будет|так что|ответ\w*\s*:)\W{0,3}$", re.I)


def final_value(text: str, skip: set[str] | None = None) -> sp.Basic | None:
    """Итог ученика: последняя формула, если она стоит после слова-итога («получается», «значит») или сама является
    равенством; цитаты ответа и само задание не считаются. None — итог не определён."""
    for m in reversed(list(re.finditer(r"\$([^$]+)\$", text))):
        s = m.group(1).strip()
        if _KEY.search(text[max(0, m.start() - 60):m.start()]) or (skip and s in skip):
            continue
        tail = re.split(r"[.!?]", text[m.end():], maxsplit=1)
        own = _FIN.search(text[max(0, m.start() - 40):m.start()]) or ("=" in s and not (len(tail) > 1 and text[m.end() + len(tail[0])] == "?"))
        if not own:
            return None                                    # «калькулятор показывает 16», «откуда 28?» — не итог ученика
        part = s.split("=")[-1]
        if re.fullmatch(r"\s*[\^_]?\(?-?\d+\)?\s*", part) and part.strip()[:1] in "^_":
            continue                                       # обрывок устной записи: «в степени 0»
        return parse_math(_pre(part), sorted(set(re.findall(r"(?<![A-Za-z\\])[a-z](?![A-Za-z])", part))))
    return None


_NUMTOK = r"\(\((?:\d+)\)/\((?:\d+)\)\)|\(-?\d+(?:\.\d+)?\)|\d+/\d+(?![\d/])|\d+(?:\.\d+)?"


def left_to_right(snippets: list[str]) -> tuple[str, sp.Basic, sp.Basic] | None:
    """Числовое выражение без скобок-группировок, где сложение стоит раньше умножения: (запись, значение при счёте
    подряд слева направо, верное значение). «5 − 3·(−4)» → −8 вместо 17."""
    for s in snippets:
        for part in s.split("="):
            t = re.sub(r"\s+", "", normalize(_pre(part)).replace(":", "/"))
            m = re.fullmatch(rf"(-?(?:{_NUMTOK}))((?:[+\-*/](?:{_NUMTOK}))+)", t)
            if not m:
                continue
            ops = re.findall(rf"([+\-*/])({_NUMTOK})", m.group(2))
            kinds = [o for o, _ in ops]
            if len(ops) < 2 or kinds[0] not in "+-" or not any(o in "*/" for o in kinds[1:]):
                continue
            acc = parse_math(m.group(1)); correct = parse_math(t)
            for o, operand in ops:
                v = parse_math(operand)
                if acc is None or v is None or (o == "/" and v == 0):
                    acc = None; break
                acc = {"+": acc + v, "-": acc - v, "*": acc * v, "/": acc / v}[o]
            if acc is not None and correct is not None and not equal(acc, correct):
                return part.strip(), sp.nsimplify(acc), sp.nsimplify(correct)
    return None


def negative_square(snippets: list[str]) -> tuple[str, sp.Basic, sp.Basic] | None:
    """Выражение с x² и отрицательное значение буквы («3 + 2x² при x = −4»): (запись, значение при (−4)² = −16, верное)."""
    value = None
    for s in snippets:
        m = re.fullmatch(r"\s*([a-z])\s*=\s*(-\s*\d+(?:[.,]\d+)?)\s*", normalize(_pre(s)))
        if m:
            value = (m.group(1), parse_math(m.group(2).replace(" ", "")))
    if not value or value[1] is None:
        return None
    var = sp.Symbol(value[0])
    for s in snippets:
        if "=" in s or value[0] not in s:
            continue
        e = parse_math(_pre(s), [value[0]])
        if e is None or not e.has(var**2) or e.free_symbols != {var}:
            continue
        t = sp.Symbol("t_")
        wrong = e.subs(var**2, t).subs(var, value[1]).subs(t, -value[1]**2)
        correct = e.subs(var, value[1])
        if not equal(wrong, correct):
            return s, wrong, correct
    return None


_GAP = r"(?:(?!найд|вычисл|определ)[^?!\d])*?"
_NUM = r"[-−]?\d+(?:[.,]\d+)?(?![.,]?\d)(?!\s*(?:√|\\sqrt|sqrt|\*|корн))"   # «4√3» — не число 4


def word_task(sig: dict[str, Any], text: str) -> tuple[str, sp.Basic, sp.Basic, dict[str, sp.Basic]] | None:
    """Словесная задача (геометрия): данные берутся из условия по шаблону `data` («катеты {a} и {b}»), вид вопроса —
    по `ask` («гипотенуз»). Ответ ученика ищется после условия: значения в позиции результата и последнее названное число.
    Возвращает (условие, неверное значение, верное значение, параметры) или None."""
    clean = re.sub(r"\^\{?\\circ\}?|°|\\angle|\\vec|\\overrightarrow|\\triangle|\\,", lambda m: " " * len(m.group(0)), text)
    clean = re.sub(r"\$1\$(?=\s+(?:из|катет|угол|угла|сторон|основани|острый|друг))", "   ", clean)   # «один из углов», «один катет» — не число 1
    clean = re.sub(r"\$\d\$(?=\s+(?:треугольник|прямы|угл|сторон|катет|диагонал|точк|отрезк|основани|окружност|вектор|параллельн|подобн))",
                   "   ", clean)                           # «двух треугольников», «два угла» — количество, а не данные
    plain = clean.replace("$", " ")
    pat = sig["data"].replace("{gap}", _GAP)
    pat = re.sub(r"\{([a-z]\w*)\}", lambda m: f"(?P<{m.group(1)}>{_NUM})", pat)
    m = re.search(pat, plain, re.I | re.S)
    if not m:
        return None
    q = re.search(r"(?:найд|чему|как[ао]|вычисл|определ)[^.?!]*[.?!]", plain[m.end():], re.I)
    scope = plain[:m.end() + (q.end() if q else len(re.match(r"[^.?!]*", plain[m.end():]).group(0)))]
    if sig.get("ask") and not re.search(sig["ask"], scope, re.I | re.S):
        return None                                        # вид вопроса ищется в условии, а не в словах ученика
    binds = {k: parse_math(v) for k, v in m.groupdict().items()}
    if any(v is None for v in binds.values()):
        return None
    if sig.get("condition"):
        cond = eval_sig(sig["condition"], binds)
        if not (cond is sp.true or cond is True):
            return None
    w, c = eval_sig(sig["wrong_expr"], binds), eval_sig(sig["correct_expr"], binds)
    if w is None or c is None or equal(w, c):
        return None
    end = m.end()
    if clean[:end].count("$") % 2:
        end = clean.index("$", end) + 1                   # условие кончилось внутри формулы
    rest = clean[end:]
    rest = re.sub(r"\\pi\b|π|\bпи\b", "pi", rest)
    rest = re.sub(r"\$([^$]*\d)\$\s*pi\b", r"$\1*pi$", rest)                  # «100 пи» → 100π
    rest = re.sub(r"(?<![\w$])(\d+(?:[.,]\d+)?)(?![\w$,.]*\d)(?=\s*(?:(?:см|мм|дм|км|м)\s*(?:²|\^2|2|кв\w*)?|градус\w*)?\s*[.!]?\s*$)", r"$\1$", rest)
    stated = result_values(rest, allow_cont=False)
    fin = None
    for sm in reversed(list(re.finditer(r"\$([^$]+)\$", rest))):
        if _KEY.search(rest[max(0, sm.start() - 60):sm.start()]) or _NOT.search(rest[max(0, sm.start() - 12):sm.start()]):
            continue
        fin = parse_math(_pre(re.split(r",\s+", sm.group(1).split("=")[-1])[-1]))   # «6 + 8, 14» — итог после запятой
        break
    if fin is None or equal(fin, c):
        return None                                        # ответа нет или итог ученика верен
    if equal(fin, w) or (_matches_stated(w, stated) and not _matches_stated(c, stated)):
        return m.group(0).strip(), w, c, binds
    return None


_VIETA = re.compile(r"виет|подбира|подбор|сумм\w*\s+корн|произведени\w*\s+корн", re.I)


def diagnose_text(subtopic_id: str, text: str, spoken: bool = True) -> dict[str, Any]:
    """Диагноз по свободной реплике. Возвращает {'status': 'diagnosed'|'ambiguous'|'abstain', 'candidates': [...]}.
    spoken — сначала переписать устную запись («пять в восьмой») в формулы (backend/app/spoken_math.py).
    Если в своей подтеме совпадений нет, проверяются соседние подтемы той же темы (2.2.4 для задания из 2.2.5):
    ошибка ученика часто относится к правилу из соседней подтемы. Диагноз выдаётся, только если он там единственный."""
    if spoken:
        from .spoken_math import to_math
        text = to_math(text)
    prefix = subtopic_id.rsplit(".", 1)[0] + "."
    siblings = sorted({m["subtopic_id"] for m in entries() if m["subtopic_id"].startswith(prefix)} - {subtopic_id})
    if subtopic_id == "3.2.2" and _VIETA.search(text) and not re.search(r"дискриминант|\bD\b", text):
        r = _diagnose("3.2.3", text)                       # решал подбором по Виету, а не по формуле корней
        if r["status"] == "diagnosed":
            return {**r, "subtopic_id": subtopic_id, "via": "3.2.3"}
    r = _diagnose(subtopic_id, text)
    if r["status"] != "abstain":
        return r
    if subtopic_id.startswith("6."):
        return r                                           # в прогрессиях подпись зависит от того, что спрошено в задании
    found = [(s, c) for s in siblings for c in _diagnose(s, text)["candidates"]]
    if len({c["id"] for _, c in found}) == 1:
        return {"status": "diagnosed", "candidates": [found[0][1]], "subtopic_id": subtopic_id, "via": found[0][0]}
    return r


def states(value: sp.Basic | frozenset, text: str) -> bool:
    """Назвал ли ученик это значение своим (цитаты «в ответах 64» не считаются)."""
    from .spoken_math import to_math
    return _matches_stated(value, stated_values(to_math(text)))


def _diagnose(subtopic_id: str, text: str) -> dict[str, Any]:
    snippets = math_snippets(text)
    cands: list[dict[str, Any]] = []
    quad = bind_quadratic(text) if subtopic_id.startswith("3.") else None
    prog = bind_progression(text, subtopic_id) if subtopic_id.startswith("6.") else None
    if quad and re.search(r"корн\w*\s+\$?-?\d+\$?\s+и\s+\$?-?\d+", text) and re.search(r"состав\w+", text, re.I):
        quad = None                                                  # «составить уравнение с корнями 4 и 5»: уравнение в тексте написал ученик
    if subtopic_id.startswith("3.") and re.search(r"корн\w*\s+\$?-?\d+\$?\s+и\s+\$?-?\d+", text) and re.search(r"состав\w+", text, re.I):
        prog = bind_progression(text, subtopic_id)                  # даёт r1, r2 для подписи «составить уравнение»
    for m in entries(subtopic_id):
      for sig in [m["signature"], *[{**m["signature"], **v} for v in m["signature"].get("variants", [])]]:
        if sig.get("detector") in ("sign_flip", "bound_sign") and (wrong := sign_flip(text, "bound" if sig["detector"] == "bound_sign" else "flip")):
            cands.append({"id": m["id"], "title": m["title"], "confidence": "high", "matched": wrong, "params": {},
                          "wrong_value": "0", "correct_value": "0", "_binds": {}})
            continue
        if sig.get("data"):
            hit = word_task(sig, text)
            if hit:
                cands.append({"id": m["id"], "title": m["title"], "confidence": "high", "matched": hit[0],
                              "params": {k: str(v) for k, v in hit[3].items()}, "wrong_value": str(hit[1]), "correct_value": str(hit[2]),
                              "correct": hit[2], "_binds": {k: str(v) for k, v in hit[3].items()}})
                break
            continue
        if sig.get("detector") in ("ltr", "neg_square"):
            hit = left_to_right(snippets) if sig["detector"] == "ltr" else negative_square(snippets)
            if hit and _matches_stated(hit[1], stated_values(text, exclude={hit[0]})) and not (
                    (fin := final_value(text, {hit[0]})) is not None and equal(fin, hit[2])):
                cands.append({"id": m["id"], "title": m["title"], "confidence": "high", "matched": hit[0], "params": {},
                              "wrong_value": str(hit[1]), "correct_value": str(hit[2]), "correct": hit[2], "_binds": {}})
                break
        if sig["kind"] not in ("value", "set"):
            continue
        need = _needed(sig["wrong_expr"]) | _needed(sig["correct_expr"])
        tmpl = template(sig["task"])
        bindings: list[tuple[dict[str, Any], str | None]] = []
        equations: list[str] = []
        for fixed in variable_bindings(sig.get("literal", []), snippets):   # «x» в 3x не параметр
            if "=" in sig["task"]:
                for b, src in bind_equation(sig["task"], snippets, fixed):
                    if need <= set(b):
                        bindings.append((b, None))
                        equations.append(src)
            if tmpl is not None:
                for s in snippets:
                    for part in s.split("="):
                        e = parse_struct(part)
                        if e is None:
                            continue
                        b = unify(tmpl, e, dict(fixed))
                        if b is not None and need <= set(b):
                            bindings.append((b, part))
        for bound in (quad, prog):
            if bound and need <= set(bound):
                bindings.append((bound, None))
        for b, src in bindings:
            if sig.get("condition"):
                cond = eval_sig(sig["condition"], b)
                if cond is None or cond is sp.false or cond is False or (hasattr(cond, "is_Relational") and cond.is_Relational):
                    if not (cond is sp.true or cond is True):
                        continue
            w, c = eval_sig(sig["wrong_expr"], b), eval_sig(sig["correct_expr"], b)
            if w is None or c is None or w == c:
                continue
            first = next((s for s in snippets if re.search(r"[+\-*/^:]|sqrt|\\cdot|frac\{[^{}]*[a-z]", s)), None)
            first_part = first.split("=")[0].strip() if first else None
            rest = text
            # правые части самих уравнений («… + 3 = 7») — данные, не ответ; «x = 8» остаётся
            written = [q for q in snippets if re.search(r"[a-z].*=|=.*[a-z]", q) and not re.match(r"\s*[a-z]\s*=", q)]
            given = written if equations else []
            if b is quad:                                  # «x^2 = 81» — условие: 81 из него не ответ ученика
                given = [q for q in snippets if re.search(r"x(?:\^\(?2\)?|²)[^=]*=\s*-?[\d.,/]+\s*$", q)]
            for eq in given:
                rest = rest.replace(f"${eq}$", " ")
            stated = stated_values(text, exclude={src, first_part} - {None}) if src else result_values(rest, allow_cont=isinstance(w, frozenset))
            if not _matches_stated(w, stated):
                continue
            if not isinstance(c, frozenset) and not isinstance(w, frozenset):
                fin = final_value(text, {src, first_part} - {None})
                if fin is not None and equal(fin, c):
                    continue                               # итоговый ответ ученика верен: «4^2 = 16, минус перед ним, −16»
            if src and not isinstance(c, frozenset) and _computed_correctly(src, w, c, snippets):
                continue                                   # «2√3 + 3√3 = 5√3»: это выражение ученик сам посчитал верно
            if src and (_reversed(src, w, snippets) or _only_before(src, w, text)):
                continue                                   # «√8 = 4√2»: ученик шёл к этой записи, а не от неё
            if src and not isinstance(w, frozenset):
                whole = parse_struct(src)
                if isinstance(whole, sp.Add) and any(equal(w, a) for a in whole.args if a.is_number):
                    continue                               # «неверное» значение совпало с числом из самого задания (1/4 в 5/6 + 1/4)
                if not isinstance(c, frozenset) and c.free_symbols and _correct_written(src, c, text):
                    continue                               # верное раскрытие тоже выписано: ошибка в другом месте
            if isinstance(w, frozenset) and isinstance(c, frozenset) and w < c and _matches_stated(c, stated):
                continue                                   # потерянный корень: если названы все верные корни, ошибки нет
            cands.append({"id": m["id"], "title": m["title"], "confidence": "high", "matched": src or "параметры задачи",
                          "params": {k: str(v) for k, v in b.items() if k in need}, "wrong_value": str(w), "correct_value": str(c), "correct": c,
                          "_binds": {k: str(v) for k, v in b.items() if k in need}})
            break
    corrects = [eval_sig(next(m for m in entries(subtopic_id) if m["id"] == c["id"])["signature"].get("correct_expr", "0"),
                         {k: sp.sympify(v) for k, v in c["_binds"].items()}) for c in cands]
    keep = []; res = result_values(text) if len(cands) > 1 else []
    for c in cands:
        w = sp.sympify(c["wrong_value"]) if not c["wrong_value"].startswith("frozenset") else None
        others = [cv for cc, cv in zip(cands, corrects) if cc is not c and cv is not None and not isinstance(cv, frozenset)]
        if w is not None and any(equal(w, cv) for cv in others) and not _matches_stated(w, res):
            continue      # «ошибка» совпала с верным ответом соседа и не стоит в позиции результата — это не ошибка ученика
        c.pop("_binds", None)
        if all(k["id"] != c["id"] or k["wrong_value"] != c["wrong_value"] for k in keep):   # основная подпись и её вариант дали одно и то же
            keep.append(c)
    if len({c["id"] for c in keep}) > 1:
        fin = final_value(text)
        last = [c for c in keep if fin is not None and not c["wrong_value"].startswith("frozenset") and equal(sp.sympify(c["wrong_value"]), fin)]
        direct = [c for c in keep if not c["wrong_value"].startswith("frozenset") and any(
            c["matched"].strip() in parts[:-1] and (v := parse_math(_pre(parts[parts.index(c["matched"].strip()) + 1]), ["x"])) is not None
            and equal(v, sp.sympify(c["wrong_value"])) for parts in ([t.strip() for t in sn.split("=")] for sn in snippets))]
        if len({c["id"] for c in last}) == 1:
            keep = last                                    # «4/9 и минус, будет −4/9»: диагноз по итоговому значению
        elif len({c["id"] for c in direct}) == 1:
            keep = direct                                  # «9^0 = 9 … 0 раз»: значение записано сразу после задания
    ids = {c["id"] for c in keep}
    status = "abstain" if not ids else "diagnosed" if len(ids) == 1 else "ambiguous"
    return {"status": status, "candidates": keep, "subtopic_id": subtopic_id}
