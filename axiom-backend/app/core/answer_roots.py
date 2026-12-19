"""
Ответы с корнями: «3√3», «\\sqrt{27}», «3*sqrt(3)», «6√3/2», «18/√3».

Значение считается приближённо (double): задача — понять, то же ли это число, что в банке, а не упростить выражение.
Запись разбирается своим разбором, без eval: числа, √, + − * / и скобки. Что не разобралось — не наш случай (None).
"""
import math
import re

ROOT = re.compile(r"√|\\?sqrt|корень из|корень", re.I)
MAX_LENGTH = 80
_BRACED = re.compile(r"\{([^{}]*)\}")
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[√+\-*/()]")


def has_root(raw: str) -> bool:
    return bool(ROOT.search(raw))


def canonical(raw: str) -> str:
    """Одна запись для «$2\\sqrt{2}$», «2√2» и «2*sqrt(2)»; значение не меняется и корень не упрощается."""
    s = raw.strip().lower().replace("$", "").replace("{,}", ",")
    for dash in ("\u2212", "\u2013", "\u2014"):
        s = s.replace(dash, "-")
    s = re.sub(r"\\(?:left|right|[,;! ])", "", s)
    s = re.sub(r"\\(?:cdot|times)|[·×]", "*", s).replace(":", "/").replace("÷", "/")
    s = re.sub(r"\\[dt]?frac\s*(\d)\s*(\d)", r"\\frac{\1}{\2}", s)                      # \frac12
    s = re.sub(r"\\[dt]?frac\s*(\d)\s*(?=\\sqrt)", r"\\frac{\1}", s)                    # \dfrac1{\sqrt5}
    s = ROOT.sub("√", s)
    for _ in range(6):                                                                     # вложенные {…} — изнутри наружу
        s, n = re.subn(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"(\1)/(\2)", s)
        s, m = re.subn(r"√\s*\{([^{}]*)\}", r"√(\1)", s)
        if not n and not m:
            break
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"\((\d+(?:\.\d+)?|\d*√\d+|\d*√\(\d+\))\)(?=/|$)", r"\1", s)         # (√5)/5 → √5/5
    s = re.sub(r"√\((\d+(?:\.\d+)?)\)", r"√\1", s)
    s = re.sub(r"/\((\d+)\)", r"/\1", s)
    return re.sub(r"(?<=[\d)])\*(?=√)", "", s)


def value(raw: str) -> float | None:
    """Число, записанное с корнем; None — не разобрали."""
    if len(raw) > MAX_LENGTH:
        return None
    s = re.sub(r"^[a-z]=", "", canonical(raw))
    tokens = _TOKEN.findall(s)
    if not tokens or "".join(tokens) != s:
        return None
    pos = 0

    def peek() -> str:
        return tokens[pos] if pos < len(tokens) else ""

    def take() -> str:
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def atom() -> float:
        t = take() if peek() else ""
        if t == "√":
            return math.sqrt(atom())
        if t == "(":
            v = total()
            if not peek() or take() != ")":
                raise ValueError
            return v
        return float(t)                    # знак вместо числа → ValueError

    def product() -> float:
        v = atom()
        while True:
            t = peek()
            if t == "*":
                take()
                v *= atom()
            elif t == "/":
                take()
                v /= atom()
            elif t in ("√", "("):          # 3√3 — умножение без знака
                v *= atom()
            else:
                return v

    def total() -> float:
        sign = -1 if peek() == "-" else 1
        if peek() in ("+", "-"):
            take()
        v = sign * product()
        while peek() in ("+", "-"):
            v = v + product() if take() == "+" else v - product()
        return v

    try:
        v = total()
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    return v if pos == len(tokens) and math.isfinite(v) else None


def same_root(submitted: str, correct: str) -> bool | None:
    """None — корней нет, решает обычная проверка.

    - эталон «6√3» или «5.196152» (банк ОГЭ): любая запись того же числа — 3√3, √27, 9/√3;
    - эталон в LaTeX («$5\\sqrt{2}$», навыки «упростите», «внесите под корень»): вид ответа и есть задание,
      поэтому сверяется запись, а не значение: √50 вместо 5√2 — ещё не ответ.
    """
    if has_root(correct) and "$" in correct:
        return canonical(submitted) == canonical(correct)
    if has_root(correct):
        expected = value(correct)
        got = value(submitted) if has_root(submitted) else None
        return None if expected is None or got is None else math.isclose(got, expected, rel_tol=1e-9)
    stored = re.fullmatch(r"-?\d+[.,](\d{6,})", correct.strip())
    if not stored or not has_root(submitted):
        return None
    got = value(submitted)
    return None if got is None else abs(got - float(correct.strip().replace(",", "."))) < 10 ** -min(len(stored[1]), 9)
