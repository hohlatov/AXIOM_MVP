"""
Единое правило записи числового ответа (гипотеза E1, docs/qa/answer-notation.md).

Один разбор для всех проверщиков: нашего (app/core/answer_check.py) и движка Валентины (практика №6–15, занятия
«Пути», входная диагностика). Модуль не решает, верен ли ответ: он читает запись и говорит, удалось ли прочитать её
однозначно.

- распознано: значения и запись для проверщика — числа ученика как есть, без «x =» и единиц, через «; »;
- неоднозначно: ответ не оценивается, ученик видит, как запись можно прочитать, и уточняет её;
- не распознано: модуль запись не трогает, решает проверщик (это может быть «не знаю», интервал, выражение).

Правило:
1. Дробная часть — запятая или точка: «2,5» = «2.5».
2. Несколько ответов — через «;», «и», «или», запятую с пробелом (и запятую не между цифрами: «x=-6,x=0»).
3. Пробел между числами — только разделитель разрядов («21 420») или смешанное число («2 1/2»); иначе неоднозначно.
4. «x =», «x1 =», «x₁ =», «x_1 =» и единицы из закрытого списка отбрасываются.
5. В ответе из нескольких чисел «-6,0» — неоднозначно: это и −6,0, и −6 с 0.
6. Форма ответа (несократимая дробь, смешанное число) здесь не проверяется: числа уходят проверщику в записи ученика.
"""
import re
from dataclasses import dataclass, field
from fractions import Fraction

NUMBER, NUMBER_SET = "number", "number_set"
KINDS = (NUMBER, NUMBER_SET)
RECOGNIZED, AMBIGUOUS, UNRECOGNIZED = "recognized", "ambiguous", "unrecognized"

# Единицы, которые можно приписать к числу, не меняя ответа. Список закрытый: «2x» не должно превращаться в «2».
UNITS = ("руб", "р", "г", "кг", "т", "мм", "см", "дм", "км", "м", "л", "мл", "ч", "мин", "сек", "с",
         "дней", "день", "дня", "шт", "км/ч", "м/с", "%", "м2", "м²", "см2", "см²")

_LATEX_SPACES = (r"\left", r"\right", r"\,", r"\;", r"\!", r"\ ", "~")
_FRAC_TEX = re.compile(r"\\[dt]?frac\{\s*([^{}]+?)\s*\}\{\s*([^{}]+?)\s*\}")
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_VAR_PREFIX = re.compile(r"^[a-zа-я](?:_?\{?\d+\}?)?\s*=\s*")
_SPLIT = re.compile(r";|,(?=\s)|,(?!\d)|(?<!\d),|\s+и\s+|\s+или\s+")
_UNIT_TAIL = re.compile(r"\s*(?:" + "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True)) + r")\.?$")

_DEC = r"\d+(?:[.,]\d+)?"
_SIMPLE = re.compile(rf"([+-]?){_DEC}")
_FRACTION = re.compile(rf"([+-]?)({_DEC})/({_DEC})")
_MIXED = re.compile(r"([+-]?)(\d+) (\d+)/(\d+)")
_THOUSANDS = re.compile(r"([+-]?)(\d{1,3}(?: \d{3})+)((?:[.,]\d+)?)")
_ANY_NUMBER = re.compile(rf"[+-]?{_DEC}(?:/{_DEC})?")
_COMMA_DECIMAL = re.compile(r"[+-]?\d+,\d+")


@dataclass(frozen=True)
class Reading:
    status: str
    values: tuple[Fraction, ...] = ()
    text: str = ""                       # запись для проверщика (только для «распознано»)
    message: str | None = None           # что показать ученику (только для «неоднозначно»)
    readings: tuple[str, ...] = field(default=())


def clean(raw: str) -> str:
    s = raw.strip().lower().replace("\u00a0", " ").translate(_SUBSCRIPTS)
    for dash in ("\u2212", "\u2013", "\u2014"):
        s = s.replace(dash, "-")
    s = s.replace("$", "")
    s = re.sub(r"(?<=\d)\s*(?=\\[dt]?frac\{)", " ", s)       # «3\frac{7}{12}» — смешанное число 3 7/12, а не 37/12
    s = _FRAC_TEX.sub(lambda m: f"{m.group(1)}/{m.group(2)}", s)
    s = s.replace("{,}", ",")
    for tex in _LATEX_SPACES:
        s = s.replace(tex, " ")
    s = s.replace("\\%", "%")
    return re.sub(r"\s+", " ", s).strip()


def _dec(text: str) -> Fraction:
    return Fraction(text.replace(",", "."))


def _number(token: str) -> tuple[Fraction, str] | None:
    """Одно число → (значение, запись для проверщика). None — не число."""
    if m := _THOUSANDS.fullmatch(token):
        text = m.group(1) + m.group(2).replace(" ", "") + m.group(3)
        return _dec(text), text
    if _SIMPLE.fullmatch(token):
        return _dec(token), token
    if m := _FRACTION.fullmatch(token):
        den = _dec(m.group(3))
        if den == 0:
            return None
        value = _dec(m.group(2)) / den
        return (-value if m.group(1) == "-" else value), token
    if m := _MIXED.fullmatch(token):
        den = int(m.group(4))
        if den == 0:
            return None
        value = int(m.group(2)) + Fraction(int(m.group(3)), den)
        return (-value if m.group(1) == "-" else value), token
    return None


def _part(raw: str) -> str:
    t = _VAR_PREFIX.sub("", raw.strip())
    t = re.sub(r"^на\s+", "", t)
    return _UNIT_TAIL.sub("", t).strip()


_HOW = {
    "space": "Одно число пиши без пробелов.",
    "comma": "Десятичную дробь в ответе из нескольких чисел пиши через точку: «2.5».",
    "comma_space": "Десятичную дробь пиши без пробела после запятой: «2,5».",
}


def _ambiguous(original: str, readings: list[str], why: str) -> Reading:
    shown = " или ".join(f"«{r}»" for r in readings)
    message = (f"Запись «{original.strip()}» можно понять по-разному: {shown}. Несколько ответов разделяй «;», "
               f"например «-6; 0». {_HOW[why]}")
    return Reading(AMBIGUOUS, message=message, readings=tuple(readings))


def read(raw: str, kind: str, expected_count: int | None = None) -> Reading:
    """Прочитать запись ответа вида kind («number» — одно число, «number_set» — одно или несколько чисел)."""
    if kind not in KINDS or not raw or not raw.strip():
        return Reading(UNRECOGNIZED)
    s = clean(raw)
    parts = [p for p in _SPLIT.split(s) if p.strip()]
    if not parts:
        return Reading(UNRECOGNIZED)
    values, texts = [], []
    for part in parts:
        token = _part(part)
        parsed = _number(token)
        if parsed is None:
            pieces = token.split(" ")
            if len(pieces) > 1 and all(_ANY_NUMBER.fullmatch(p) for p in pieces):
                return _ambiguous(raw, ["; ".join(pieces), "".join(pieces)], "space")
            return Reading(UNRECOGNIZED)
        values.append(parsed[0])
        texts.append(parsed[1])
    if kind == NUMBER_SET and len(parts) == 1 and expected_count != 1 and _COMMA_DECIMAL.fullmatch(texts[0]):
        whole, frac = texts[0].split(",")
        return _ambiguous(raw, [f"{whole}; {frac}", texts[0]], "comma")
    if kind == NUMBER and len(parts) == 2 and re.search(r"\d,\s+\d", s) and ";" not in s:
        return _ambiguous(raw, ["; ".join(texts), ",".join(texts)], "comma_space")
    return Reading(RECOGNIZED, tuple(values), "; ".join(texts))


def reference(correct: str) -> Reading | None:
    """Эталон как числа: None, если эталон — не одно число и не набор чисел (интервал, выражение, текст)."""
    # Эталон пишут авторы банка: «0,69» в нём — десятичная дробь, а несколько ответов всегда разделены «;» или «и».
    r = read(correct, NUMBER_SET, expected_count=1)
    return r if r.status == RECOGNIZED else None


def kind_of(correct: str) -> str | None:
    ref = reference(correct)
    if ref is None:
        return None
    return NUMBER if len(ref.values) == 1 else NUMBER_SET


def _finite(value: Fraction) -> bool:
    """Записывается ли число конечной десятичной дробью (в знаменателе только двойки и пятёрки)."""
    den = value.denominator
    for p in (2, 5):
        while den % p == 0:
            den //= p
    return den == 1


def exact_of_rounded(value: Fraction, correct: str) -> bool:
    """Эталон в банке — округление («1.071»), а ученик дал точную дробь (15/14): это тот же ответ. Только для
    бесконечных дробей и эталонов от трёх знаков: 1/8 ≠ 0,126, а в «округлите до десятых» эталон 0,7 — не 70/99."""
    m = re.fullmatch(r"[+-]?\d+[.,](\d{3,})", clean(correct))
    return bool(m) and not _finite(value) and abs(value - _dec(clean(correct))) < Fraction(1, 10 ** min(len(m.group(1)), 9))


def rounds_to(value: Fraction, correct: str) -> bool:
    """Эталон с шестью и более знаками — приближение (5.196152 вместо 3√3, 0.333333 вместо 1/3): принимаем верное
    округление до сотых и точнее — 5,2 и 5,20, 5,196, 0,33. До десятых (0,3) и обрезанное неверно (5,19) — нет."""
    text = clean(correct).replace(",", ".")
    if not re.fullmatch(r"[+-]?\d+\.\d{6,}", text):
        return False
    stored = Fraction(text)
    return any(abs(value - stored) <= Fraction(1, 2 * 10 ** d) and (value * 10 ** d).denominator == 1 for d in range(2, 7))


def same_value(submitted: str, correct: str) -> bool | None:
    """Совпадает ли ответ с эталоном по значению. None — правило не применимо (эталон не числовой или запись ученика
    не распознана): решает прежняя проверка. Неоднозначная запись — не совпадение: её уточняют до проверки."""
    ref = reference(correct)
    if ref is None:
        return None
    kind = NUMBER if len(ref.values) == 1 else NUMBER_SET
    got = read(submitted, kind, len(ref.values))
    if got.status == AMBIGUOUS:
        return False
    if got.status == UNRECOGNIZED:
        return None
    return sorted(got.values) == sorted(ref.values) or (
        len(got.values) == 1 and (exact_of_rounded(got.values[0], correct) or rounds_to(got.values[0], correct)))


def engine_kind(task: dict | None) -> str | None:
    """Вид ответа карточки её движка по публичным полям: только краткий числовой ответ."""
    if not isinstance(task, dict) or task.get("workspace_type", "short") != "short":
        return None
    kind = task.get("answer_type")
    return kind if kind in KINDS else None


def ambiguity(answer: str, kind: str | None, expected_count: int | None = None) -> str | None:
    """Текст для ученика, если запись неоднозначна; иначе None."""
    if kind is None:
        return None
    r = read(answer, kind, expected_count)
    return r.message if r.status == AMBIGUOUS else None


def for_engine(answer: str, kind: str | None, order: Reading | None = None) -> str:
    """Запись, которая уходит проверщику её движка. Распознанная — числа ученика без «x =» и единиц через «; »;
    иначе — как написал ученик. order — эталон: если значения совпадают, числа идут в его порядке (её проверка
    заданий ОГЭ сравнивает набор строкой, а порядок корней на ОГЭ не важен)."""
    if kind is None:
        return answer
    r = read(answer, kind, len(order.values) if order else None)
    if r.status != RECOGNIZED:
        return answer
    if order is not None and len(r.values) > 1 and sorted(r.values) == sorted(order.values):
        texts = dict(zip(r.values, r.text.split("; ")))
        return "; ".join(texts[v] for v in order.values)
    return r.text


AMBIGUOUS_CODE = "answer_ambiguous"


def raise_if_ambiguous(message: str | None) -> None:
    """Неоднозначная запись — 422 с кодом answer_ambiguous: ответ не записан, ученик видит, как запись можно прочитать,
    и отправляет уточнённую (axiom-frontend/lib/api.ts → isAmbiguousAnswer). Сообщение о записи, а не о решении —
    одинаково для обеих групп эксперимента."""
    if message:
        from fastapi import HTTPException, status   # здесь: остальной модуль — чистые функции без веб-слоя
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"code": AMBIGUOUS_CODE, "message": message})


__all__ = ["Reading", "read", "reference", "kind_of", "same_value", "engine_kind", "ambiguity", "for_engine",
           "raise_if_ambiguous", "AMBIGUOUS_CODE", "NUMBER", "NUMBER_SET", "RECOGNIZED", "AMBIGUOUS", "UNRECOGNIZED", "UNITS", "clean"]
