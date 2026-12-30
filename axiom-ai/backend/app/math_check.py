"""Разбор школьной записи по-русски и сравнение значений (часть math_check.py Валентины, снимок d5cb845).

Десятичная запятая, «·», «×», «:», «√», степени ²³, проценты, смешанные числа, время «4 ч 10 мин». Взято только то,
что нужно диагностике ошибок (misconception_dx.py). Разбор идёт через safe_math: текст ученика не попадает в eval.
"""
from __future__ import annotations

import re

import sympy as sp

from . import safe_math

_SUP = {'²': '**2', '³': '**3', '⁴': '**4'}
_VULGAR = {'½': '1/2', '⅓': '1/3', '⅔': '2/3', '¼': '1/4', '¾': '3/4', '⅛': '1/8'}


def normalize(s: str) -> str:
    """Запись школьной математики → строка для sympy."""
    t = s.strip()
    t = re.sub(r'(?<=\d)\s*ч\s*(\d+)\s*мин\b', lambda m: f'+{m.group(1)}/60', t)  # «4 ч 10 мин» → 4+10/60
    t = re.sub(r'\bч(ас\w*)?\b|\bмин\w*\b|\bкм/ч\b|\bкм\b|\bкг\b|\bсм\b|\bм\b|°', '', t)
    t = re.sub(r'(?<=\d),(?=\d)', '.', t)                       # десятичная запятая
    for k, v in _VULGAR.items():
        t = re.sub(r'(?<=\d)' + re.escape(k), '+' + v, t)        # 21⅓ → 21+1/3
        t = t.replace(k, v)
    for k, v in _SUP.items():
        t = t.replace(k, v)
    t = t.replace('−', '-').replace('–', '-').replace('—', '-')
    t = t.replace('·', '*').replace('×', '*').replace('∙', '*').replace('⋅', '*').replace('÷', '/')
    t = re.sub(r'(?<=[\d)])\s*:\s*(?=[\d(])', '/', t)            # 120 : 30 → 120/30
    t = re.sub(r'√\s*\(', 'sqrt(', t)
    t = re.sub(r'√\s*([0-9A-Za-z.]+)', r'sqrt(\1)', t)
    t = re.sub(r'\\sqrt\{([^{}]*)\}', r'sqrt(\1)', t)
    t = re.sub(r'\\d?frac\{([^{}]*)\}\{([^{}]*)\}', r'((\1)/(\2))', t)
    t = t.replace('\\cdot', '*').replace('\\times', '*').replace('\\left', '').replace('\\right', '').replace('\\,', '').replace('$', '')
    t = re.sub(r'\\\(|\\\)', '', t)
    t = re.sub(r'(\d+(?:\.\d+)?)\s*%', r'(\1/100)', t)
    t = t.replace('{', '(').replace('}', ')')
    t = re.sub(r'\s+', '', t)
    return t


def parse_math(s: str, symbols: list[str] | None = None) -> sp.Expr | None:
    """symbols — буквы, которые в этой записи переменные (иначе «e» — число Эйлера)."""
    return safe_math.parse(normalize(s), euler="e" not in (symbols or []))


def _as_set(e: sp.Expr | str) -> set | None:
    """«±3», «3 и −3», «{3; −3}» → множество; иначе None."""
    if isinstance(e, str):
        m = re.fullmatch(r'\s*[±]\s*(.+)', e.strip())
        if m:
            v = parse_math(m.group(1)); return None if v is None else {v, -v}
        parts = [p for p in re.split(r'\s*(?:;|,(?!\d)|\bи\b|\bили\b)\s*', e.strip().strip('{}')) if p]
        if len(parts) > 1:
            vals = [parse_math(p) for p in parts]
            return None if any(v is None for v in vals) else set(vals)
    return None


def equal(a: sp.Expr, b: sp.Expr, tol: float = 1e-9) -> bool:
    try:
        if sp.simplify(a - b) == 0:
            return True
        fa, fb = complex(sp.N(a, 30)), complex(sp.N(b, 30))
        return abs(fa - fb) <= tol * max(1.0, abs(fa), abs(fb))
    except Exception:  # noqa: BLE001
        return False
