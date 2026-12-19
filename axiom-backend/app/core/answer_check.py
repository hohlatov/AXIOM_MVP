"""
Сравнение ответа ученика с эталоном.

Приводит обе записи к канонической форме и сравнивает строки. Понимает то, что ученики
реально пишут и что лежит в базе знаний (LaTeX): `2,5` = `2.5` = `5/2` = `$2{,}5$`,
`$\\dfrac{5}{3}$` = `5/3`, `21 420 руб.` = `21420`, `на 15%` = `15`, множества без учёта порядка
(`3; 4` = `4, 3`), интервалы и точки с учётом порядка и скобок (`(-3; 4]` ≠ `(-3; 4)`),
`(-∞; 2]` = `(-inf, 2]`, объединения (`∪`, латинская `U`, «и»), «беск» = ∞, запись неравенствами
(`x < -4 или x > 8` = `(-∞; -4) ∪ (8; +∞)`, `-4 ≤ x < 8` = `[-4; 8)`).

Числовые ответы (одно число или набор чисел) сверяются по значению по единому правилу записи
(app/core/answer_notation.py, гипотеза E1): `x1=-6; x2=0` = `-6; 0`, `2 1/2` = `2,5`, а `-6 0` неоднозначно и не
засчитывается — его уточняют до проверки (ambiguity_for_task).

Осознанные ограничения: выражения (`2x+1`), текст и доказательства сравниваются как строки
без пробелов и регистра; `2,3` — это десятичная дробь 2.3, а не два числа (как и раньше).
"""
import re
from fractions import Fraction

from app.core import answer_notation as notation
from app.core.answer_roots import same_root

# Единицы, которые можно приписать к числу, не меняя ответа. Список закрытый: `2x` не должно
# превращаться в `2`.
_UNITS = notation.UNITS   # один закрытый список единиц на оба разбора
_UNIT_TAIL = re.compile(r"([-+]?\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?)(?:" + "|".join(
    re.escape(u) for u in sorted(_UNITS, key=len, reverse=True)) + r")\.?")
_NUMBER = re.compile(r"([-+]?\d+(?:\.\d+)?)(?:/(\d+(?:\.\d+)?))?")
_FRAC_TEX = re.compile(r"\\[dt]?frac\{\s*([^{}]+?)\s*\}\{\s*([^{}]+?)\s*\}")
_GROUP = re.compile(r"[(\[][^()\[\]]*[)\]]")
_VAR_PREFIX = re.compile(r"^[a-zа-я]\s*=\s*")
_SET_SPLIT = re.compile(r";|,\s|\s+и\s+|\s+или\s+")

_LATEX_SPACES = (r"\left", r"\right", r"\,", r"\;", r"\!", r"\ ", "~")


def _clean(raw: str) -> str:
    s = raw.strip().lower()
    for dash in ("\u2212", "\u2013", "\u2014"):
        s = s.replace(dash, "-")
    s = s.replace("$", "")
    s = _FRAC_TEX.sub(lambda m: f"{m.group(1)}/{m.group(2)}", s)
    s = s.replace("{,}", ".")
    for tex in _LATEX_SPACES:
        s = s.replace(tex, " ")
    s = (s.replace("\\%", "%").replace("\\cdot", "*").replace("\\infty", "inf")
         .replace("\u221e", "inf").replace("\\cup", "\u222a"))
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)  # «21 420» → «21420»


def _fraction(token: str) -> Fraction | None:
    m = _NUMBER.fullmatch(token)
    if not m:
        return None
    value = Fraction(m.group(1))
    if m.group(2) is not None:
        denominator = Fraction(m.group(2))
        if denominator == 0:
            return None
        value /= denominator
    return value


def _token(raw: str) -> tuple[int, Fraction | str]:
    """Одно значение → (0, число) или (1, текст); ключ для сортировки множеств."""
    t = _VAR_PREFIX.sub("", raw.strip())
    t = re.sub(r"^на\s+", "", t)
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)  # десятичная запятая
    compact = t.replace(" ", "")
    if compact in ("inf", "+inf"):
        return 1, "inf"
    if compact == "-inf":
        return 1, "-inf"
    unit = _UNIT_TAIL.fullmatch(compact)
    number = _fraction(unit.group(1) if unit else compact)
    if number is not None:
        return 0, number
    return 1, compact


def _show(token: tuple[int, Fraction | str]) -> str:
    return str(token[1])


def _group(text: str) -> str | None:
    """«(-3; 4]» → «(-3;4]». Разделитель внутри — «;»; без него — запятая («(2,3)» — точка)."""
    opening, inner, closing = text[0], text[1:-1], text[-1]
    parts = re.split(r";", inner) if ";" in inner else re.split(r",\s*", inner)
    return opening + ";".join(_show(_token(p)) for p in parts) + closing


_NUM = r"[-+]?\d+(?:[.,]\d+)?(?:/\d+)?|[-+]?inf"
_CMP = r"<=|>=|<|>"
_INEQ_ONE = re.compile(rf"^([a-z])({_CMP})({_NUM})$|^({_NUM})({_CMP})([a-z])$")
_INEQ_TWO = re.compile(rf"^({_NUM})(<=|<)([a-z])(<=|<)({_NUM})$")


def _inequalities(s: str) -> str:
    """«x<-4 или x>8» → «(-inf;-4)∪(8;+inf)». Только одна переменная и части через «или»/«;» (это объединение);
    «k>0, b>0» — условия на разные величины, их не трогаем."""
    if not re.search(r"[<>]", s):
        return s
    parts = [p.replace(" ", "") for p in re.split(r"\s*(?:или|;)\s*", s) if p.strip()]
    groups, var = [], None
    for part in parts:
        two = _INEQ_TWO.fullmatch(part)
        if two:
            lo, op1, v, op2, hi = two.groups()
            groups.append(("[" if op1 == "<=" else "(") + f"{lo};{hi}" + ("]" if op2 == "<=" else ")"))
        else:
            one = _INEQ_ONE.fullmatch(part)
            if not one:
                return s
            if one.group(1):
                v, op, num = one.group(1), one.group(2), one.group(3)
            else:  # «8 < x» → «x > 8»
                num, op, v = one.group(4), {"<": ">", ">": "<", "<=": ">=", ">=": "<="}[one.group(5)], one.group(6)
            groups.append({"<": f"(-inf;{num})", "<=": f"(-inf;{num}]",
                           ">": f"({num};+inf)", ">=": f"[{num};+inf)"}[op])
        if var not in (None, v):
            return s
        var = v
    return "∪".join(groups)


def normalize_answer(raw: str) -> str:
    """Каноническая форма ответа — то, что сравнивается в answers_match."""
    s = _clean(raw)
    s = re.sub(r"беск\w*", "inf", s)                       # «(-беск; 2)», «бесконечность»
    s = re.sub(r"([)\]])\s*u\s*([(\[])", r"\1∪\2", s)    # «(..)U(..)» латинской буквой
    s = s.replace("≤", "<=").replace("≥", ">=").replace("⩽", "<=").replace("⩾", ">=")
    s = _inequalities(s)
    if s[:1] in ("(", "["):
        groups = _GROUP.findall(s)
        rest = _GROUP.sub("", s)
        if groups and not re.sub(r"[\s;,\u222a]|и|или", "", rest):
            return "\u222a".join(sorted(_group(g) for g in groups))
    parts = [p for p in _SET_SPLIT.split(s) if p.strip()]
    if len(parts) > 1:
        return ";".join(_show(t) for t in sorted(_token(p) for p in parts))
    return _show(_token(s)) if parts else ""


def answers_match(submitted: str, correct: str) -> bool:
    """Числовой эталон (одно число или набор) — по единому правилу записи (app/core/answer_notation.py), как у
    проверщика её движка; остальное (интервалы, неравенства, выражения, текст) и нераспознанная запись — по
    канонической форме."""
    if same_root(submitted, correct):              # «3√3», «√27» (app/core/answer_roots.py)
        return True
    by_value = notation.same_value(submitted, correct)
    if by_value is not None:
        return by_value
    return normalize_answer(submitted) == normalize_answer(correct)


def _option(options: list[str], raw: str) -> str | None:
    raw = raw.strip()
    if raw.isdigit() and 1 <= int(raw) <= len(options):
        return options[int(raw) - 1]
    return None


def task_answer_matches(answer: str, correct: str, options: list[str] | None = None) -> bool:
    """Ответ на задание с вариантами (ОГЭ №7, №11, №13): в банке эталоном бывает и номер варианта («3»), и его текст
    («k>0, b>0»). Засчитываем любую из записей: номер варианта, его текст или сам ответ."""
    if answers_match(answer, correct):
        return True
    if not options:
        return False
    chosen = _option(options, answer)            # ученик указал номер варианта
    if chosen is not None and answers_match(chosen, correct):
        return True
    expected = _option(options, correct)         # эталон — номер варианта, ученик написал его текст
    return expected is not None and answers_match(answer, expected)


def ambiguity_for_task(answer: str | None, correct: str, options: list[str] | None = None) -> str | None:
    """Текст «уточни запись», если ответ на числовое задание записан неоднозначно; иначе None. Задания с вариантами
    не трогаем: там ответ — номер варианта или его текст."""
    if not answer or options:
        return None
    ref = notation.reference(correct)
    if ref is None:
        return None
    kind = notation.NUMBER if len(ref.values) == 1 else notation.NUMBER_SET
    return notation.ambiguity(answer, kind, len(ref.values))
