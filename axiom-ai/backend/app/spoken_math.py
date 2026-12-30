"""Предразбор устной записи математики по-русски в формулы для детерминированной диагностики.

«пять в восьмой делить на пять в четвёртой» → $5^8 / 5^4$; «4 корня из 5 умножить на 2 корня из 5» → $4*sqrt(5) * 2*sqrt(5)$;
«одна четвёртая» → 1/4; «три в минус третьей степени — это минус 27» → $3^(-3) = -27$; «a1 = 5, d = 3» → $a_1 = 5$, $d = 3$.

Только текст вне уже размеченных $…$. Решения о неоднозначностях: «корень из» связывает только следующий операнд
(«корень из 81 минус 2» = √81 − 2); «на» между числами — умножение, если перед ним не стояло «делить».
"""
from __future__ import annotations

import re

CARD = {"ноль": 0, "нулю": 0, "нуля": 0, "один": 1, "одна": 1, "одну": 1, "одной": 1, "одного": 1, "двух": 2, "трёх": 3, "трех": 3, "два": 2, "две": 2,
        "четырёх": 4, "четырех": 4, "пяти": 5, "шести": 6, "семи": 7, "восьми": 8, "девяти": 9, "десяти": 10, "одиннадцати": 11,
        "двенадцати": 12, "пятнадцати": 15, "шестнадцати": 16, "двадцати": 20, "тридцати": 30, "сорока": 40, "пятидесяти": 50, "ста": 100, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7,
        "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13, "четырнадцать": 14,
        "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18, "девятнадцать": 19, "двадцать": 20,
        "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80, "девяносто": 90,
        "сто": 100, "тысяча": 1000, "тысячи": 1000}
# порядковые в женском роде (предложный/родительный падеж): «в восьмой», «одна четвёртая», «трёх четвёртых»
ORD_STEM = {"нулев": 0, "перв": 1, "втор": 2, "трет": 3, "четвёрт": 4, "четверт": 4, "пят": 5, "шест": 6, "седьм": 7, "восьм": 8, "девят": 9,
            "десят": 10, "одиннадцат": 11, "двенадцат": 12, "тринадцат": 13, "четырнадцат": 14, "пятнадцат": 15,
            "шестнадцат": 16, "семнадцат": 17, "восемнадцат": 18, "девятнадцат": 19, "двадцат": 20, "тридцат": 30, "сот": 100}
_TENS = {"двадцать": 20, "двадцати": 20, "тридцать": 30, "тридцати": 30, "сорок": 40, "сорока": 40, "пятьдесят": 50, "пятидесяти": 50,
         "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80, "девяносто": 90}
_HUND = {"сто": 100, "двести": 200, "триста": 300, "четыреста": 400, "пятьсот": 500, "шестьсот": 600, "семьсот": 700,
         "восемьсот": 800, "девятьсот": 900}
_ORD = r"(?:(" + "|".join(_TENS) + r")\s+)?(" + "|".join(sorted(ORD_STEM, key=len, reverse=True)) + r")(?:ьей|ьих|ьи|ья|ью|ой|ей|ая|ых|ые|ую|ь|и|я|ю)\b"
_CARD = r"\b(" + "|".join(sorted(CARD, key=len, reverse=True)) + r")\b"
_NUM = r"(?:\d+(?:[.,]\d+)?(?:/\d+)?)"


def _ord_value(m: re.Match) -> int:
    tens = _TENS.get((m.group(1) or "").lower(), 0)
    return tens + ORD_STEM[m.group(2).lower()]


def _operand(s: str, i: int) -> int:
    """Конец операнда, начинающегося в позиции i (число, переменная, степень, скобки)."""
    if i < len(s) and s[i] == "(":
        depth = 0
        for j in range(i, len(s)):
            depth += s[j] == "(" ; depth -= s[j] == ")"
            if depth == 0:
                return j + 1
        return len(s)
    m = re.match(r"-\s*" + _NUM + r"|" + _NUM + r"|[xy]", s[i:])
    if not m:
        return i
    j = i + m.end()
    m2 = re.match(r"\^\(?-?\d+\)?", s[j:])
    return j + m2.end() if m2 else j


def to_math(text: str) -> str:
    """Переписать устную запись в формулы; уже размеченные $…$ не трогаются."""
    parts = re.split(r"(\$[^$]*\$)", text)
    return "".join(p if p.startswith("$") else _convert(p) for p in parts)


def _convert(t: str) -> str:
    t = re.sub(r"плюс[\s-]минус", "±", t, flags=re.I)
    t = re.sub(r"(?<![А-Яа-яЁё])[хХ](?![А-Яа-яЁё])", "x", t)                # кириллическая «х» как переменная
    t = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^" + "".join(str("⁰¹²³⁴⁵⁶⁷⁸⁹".index(c)) for c in m.group(0)), t)
    t = re.sub(r"(?<=\d)\s*√", "*√", t)                                    # 5√2 → 5*sqrt(2)
    t = re.sub(r"√\s*\(", "sqrt(", t)
    t = re.sub(r"√\s*(\d+(?:[.,]\d+)?|[a-z])", r"sqrt(\1)", t)
    t = re.sub(r"(?<=\d),?\s*\.\.\.(?!\.)", ", …", t)                      # «2, 5, 8, ...» — многоточие последовательности
    t = re.sub(r"(?<![\d/^])(\d+/\d+)(?=\s+:\s+[\d(])|(?<=\s:\s)(\d+/\d+)(?![\d/^])", r"(\g<0>)", t)  # дробь : дробь
    t = re.sub(r"(?<=[\d)x])\s+:\s+(?=[\d(])", " / ", t)            # «81 : 2» — деление; «ответ: 5» не трогается
    t = re.sub(r"\bикс\b", "x", t, flags=re.I)
    t = re.sub(r",?\s*и\s+так\s+далее\s+до\s+", ", …, ", t, flags=re.I)
    t = re.sub(r",?\s*и\s+так\s+далее\b", ", …", t, flags=re.I)
    t = re.sub(r"\bполовин[аыу]\b", "1/2", t, flags=re.I)
    t = re.sub(r"\bтреть\b|\bтрети\b", "1/3", t, flags=re.I)
    t = re.sub(r"\bчетверть\b|\bчетверти\b", "1/4", t, flags=re.I)
    # дроби словами: «одна четвёртая», «три четвёртых», «одна двадцать седьмая»
    def frac(m: re.Match) -> str:
        words = m.group(1).lower().split()
        num = int(words[0]) if words[0].isdigit() else sum(_TENS.get(w, CARD.get(w, 0)) for w in words)
        return f"{num}/{_ord_value(re.match(_ORD, m.group(2), re.I))}"
    num_w = r"(?:(?:" + "|".join(_TENS) + r")\s+)?(?:одна|одну|одной|две|двух|три|трёх|трех|четыре|четырёх|пять|пяти|шесть|шести|семь|семи|восемь|восьми|девять|девяти)|\d+"
    t = re.sub(r"\b(" + num_w + r")\s+(" + _ORD + r")(?!\s+(?:степен|член))", frac, t, flags=re.I)
    # степени: «в квадрате», «в кубе», «в минус третьей (степени)», «в степени минус 3»
    t = re.sub(r"\bравн(?:о|а|ы|яется|яются)\b|\bравен\b|\bравняется\b", "=", t, flags=re.I)
    t = re.sub(r"\s+во?\s+квадрат[еа]?\b", "^2", t, flags=re.I)
    t = re.sub(r"\s+во?\s+куб[е]?\b", "^3", t, flags=re.I)
    def power(m: re.Match) -> str:
        neg = "-" if m.group(1) else ""
        w = m.group(2)
        n = int(w) if w.isdigit() else CARD.get(w.lower())
        if n is None:
            n = _ord_value(re.match(_ORD, w, re.I))
        return f"^({neg}{n})" if neg else f"^{n}"
    t = re.sub(r"\s+во?\s+степени\s+(минус\s+)?(\d+|" + _CARD[2:-2] + r")\b", power, t, flags=re.I)
    t = re.sub(r"\s+во?\s+(минус\s+)?(" + _ORD + r")(?:\s+степен[иь])?", power, t, flags=re.I)
    t = re.sub(r"(?<![\d)])(\d+/\d+)(\^)", r"(\1)\2", t)
    t = re.sub(r"(?<![\w)])(\d+\^\(?-?\d+\)?)(\^)", r"(\1)\2", t)        # 3^4^2 → (3^4)^2
    # операции словами
    t = re.sub(r"\b(?:умнож\w+|помнож\w+)\s+на\b", "*", t, flags=re.I)
    t = re.sub(r"\b(?:раз|по)?дел\w+\s+на\b", "/", t, flags=re.I)
    t = re.sub(r"\bпополам\b", "/2", t, flags=re.I)
    t = re.sub(r"\bплюс\b", "+", t, flags=re.I)
    t = re.sub(r"\bминус\b", "-", t, flags=re.I)
    t = re.sub(r"(\d)\s*процент\w*", r"\1 %", t, flags=re.I)
    # числительные → цифры (после дробей и степеней): сначала составные «двадцать пять»
    tens_re = "|".join(_TENS)
    # сотни: «сто двадцать шесть», «двести двадцать пять», «триста шестьдесят»
    units_re = "|".join(w for w, v in CARD.items() if 0 < v < 20)
    t = re.sub(r"\b(" + "|".join(_HUND) + r")(?:\s+(" + tens_re + r"))?(?:\s+(" + units_re + r"))?\b",
               lambda m: str(_HUND[m.group(1).lower()] + _TENS.get((m.group(2) or "").lower(), 0) + CARD.get((m.group(3) or "").lower(), 0)), t, flags=re.I)
    t = re.sub(r"\b(" + tens_re + r")\s+(" + "|".join(w for w, v in CARD.items() if 0 < v < 10) + r")\b",
               lambda m: str(_TENS[m.group(1).lower()] + CARD[m.group(2).lower()]), t, flags=re.I)
    t = re.sub(r"\b(" + tens_re + r")\b", lambda m: str(_TENS[m.group(1).lower()]), t, flags=re.I)
    # «один из углов», «один катет» — местоимение, а не число 1 (но «одна целая», «один корень» — число)
    t = re.sub(r"\b(один|одна|одно|одну|одного|одной)\b(?=\s+(?!цел|кор|раз\b)[а-яё]{2,})", lambda m: m.group(1)[0] + "\u200b" + m.group(1)[1:], t, flags=re.I)
    t = re.sub(_CARD, lambda m: str(CARD[m.group(1).lower()]), t, flags=re.I)
    t = t.replace("\u200b", "")
    t = re.sub(r"\b(\d+)\s+цел(?:ая|ых|ые|ую)\s+(?:и\s+)?(\d+/\d+)", r"(\1+\2)", t, flags=re.I)   # «1 целая и 3/8» — смешанное число
    t = re.sub(r"(?<![\d)])(\d+/\d+)(\^)", r"(\1)\2", t)                     # после перевода слов в цифры
    t = re.sub(r"(?<![\w)])(\d+\^\(?-?\d+\)?)(\^)", r"(\1)\2", t)
    # корни: «корень из 36», «4 корня из 5», «корень из (x + 2)»
    out, i = [], 0
    for m in re.finditer(r"(?:(\d+)\s+)?кор(?:ень|ня|ней|ни)\s+из\s+", t, flags=re.I):
        out.append(t[i:m.start()])
        j = _operand(t, m.end())
        coef = (m.group(1) + "*") if m.group(1) else ""
        inner = t[m.end():j]
        inner = re.sub(r"^(-\s*\d+(?:[.,]\d+)?)(\^)", r"(\1)\2", inner)
        out.append(f"{coef}sqrt({inner})" if j > m.end() else t[m.start():m.end()])
        i = j
    out.append(t[i:]); t = "".join(out)
    # «на» между операндами — умножение
    t = re.sub(r"(?<![\w)])x\s+на\s+(?=\d)", "x / ", t, flags=re.I)        # «икс на три равно шести» — деление: x/3 = 6
    t = re.sub(r"(?<=[\d)x])\s+на\s+(?=[\d(x-]|sqrt)", " * ", t, flags=re.I)
    # переменные прогрессии: a1, b1, S6, an → a_1, b_1, S_6
    t = re.sub(r"\b([abS])(\d+)\b", r"\1_\2", t)
    t = re.sub(r"(?<![\d)xy])(?<![\d)xy]\s)([-−])\s+(?=\d)", r"\1", t)   # унарный минус: «— - 3» → «— -3», но «41 − 5» не трогать
    t = _wrap(t)
    # результат через тире / слово: «$8/4$ — $2$» → «$8/4 = 2$»
    val = r"\$(-?\d+(?:[.,]\d+)?(?:/\d+)?|-?\d*\*?sqrt\(\d+\)|±\d+)\$"
    t = re.sub(r"\$([^$]*(?:[+\-*/^(]|sqrt)[^$]*)\$\s*,?\s*(?:—|–|-|это|будет|равно|равен|получается|получаю|получилось|выходит|выйдет|то есть|значит|,)\s*" + val,
               lambda m: f"${m.group(1)} = {m.group(2)}$", t)
    return t


_TOKEN = re.compile(r"sqrt\([^()]*(?:\([^()]*\)[^()]*)*\)|\d+(?:[.,]\d+)?|(?<![A-Za-z])[xyabdqnSDpmctzk](?:_\d+)?(?![А-Яа-яёA-Za-z])|\^\(?-?\d+\)?|[()+\-*/=±²³−–·×,…]|\\dots|\s+")


def _split_commas(span: str) -> str:
    """«5, 9, …, 41» — одна последовательность; «5^2, 25» — два отдельных выражения."""
    if "," not in span:
        return f"${span}$"
    parts = [p.strip() for p in re.split(r",", span)]
    num = r"[−-]?\d+(?:[.,]\d+)?"
    if all(re.fullmatch(num + r"|…|\\dots|" + num + r"(?:\s*\+\s*" + num + r")+", p) for p in parts if p):
        return f"${span}$"                                           # «5, 9, …, 41» и «1 + 2 + 4, …, 64» — одна последовательность
    parts = [p.strip() for p in re.split(r",(?!\d)|(?<!\d),", span)]   # «x = 7,4» — десятичная запятая, не разделитель
    return ", ".join(f"${p}$" for p in parts if p)


def _wrap(t: str) -> str:
    """Склеить соседние математические токены в $…$."""
    res, i = [], 0
    while i < len(t):
        m = _TOKEN.match(t, i)
        if not m or not re.match(r"[\d(xyabdqnSDpmctzk]|sqrt|[-−–]", m.group(0)):
            res.append(t[i]); i += 1; continue
        j, buf = i, []
        while True:
            m = _TOKEN.match(t, j)
            if not m:
                break
            buf.append(m.group(0)); j = m.end()
        span = "".join(buf).rstrip()
        while span and (span[-1] in "+-*/=(−–·×," or span.endswith("…") and not re.search(r"\d\s*,\s*\d", span)):          # не заканчивать выражение операцией
            span = span[:-1].rstrip()
        if not span:                                   # одинокий знак — оставить как есть и идти дальше
            res.append(t[i]); i += 1; continue
        if re.search(r"\d|[xymctzk]", span) and span.strip("()"):
            res.append(_split_commas(span))
        else:
            res.append(span)
        i = i + len(span)
    return "".join(res)
