"""
Замер гипотезы E1 на 300 ответах (docs/qa/answer-notation.md): по 30 на каждый номер 6–15.

Ответы строятся на настоящих карточках её банка (краткий числовой ответ: одно число или несколько) с известной
истиной: верная запись, верная в другой записи («x =», индексы, единицы, «и», порядок, точка), неоднозначная
(«-6 0», «-6,0») и неверная. Каждый ответ проверяют оба проверщика на одном эталоне:

- наш — axiom-backend/app/core/answer_check.py (тренажёр, варианты ОГЭ, навыки, «Пятиминутка»);
- её — полная проверка карточки движка (BankPractice._grade_check: практика №6–15, занятия «Пути», пробы диагностики).

Если в дереве есть axiom-backend/app/core/answer_notation.py — режим «после»: ответ сначала проходит единый разбор
записи, неоднозначный не оценивается («уточнить»), распознанный уходит в её движок без «x =» и единиц. Нет модуля —
режим «до»: оба проверщика получают запись как есть. Форма ответа (дробь, смешанное число) здесь не меняется — это
не запись, а часть задания.

Это замер, а не тест: всегда завершается с кодом 0. Запуск из корня репозитория в образе её сервиса:
    docker run --rm -e PYTHONPATH=/repo/axiom-ai/backend -e AXIOM_SERVICE_TOKEN= -e AXIOM_WARMUP=0 \
        -v "$PWD":/repo -w /repo/axiom-ai/backend --entrypoint python axiom-ai:<тег> /repo/docs/qa/answer_notation_set.py
"""
import importlib.util
import random
import sys
import types
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "axiom-backend" / "app" / "core"
sys.path.insert(0, str(ROOT / "axiom-ai" / "backend"))

SEED = 2711
PER_NUMBER = 30
PLAN = [("plain", True)] * 10 + [("alt", True)] * 10 + [("ambiguous", None)] + [("plain", False)] * 5 + [("alt", False)] * 4


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


from app.bank_practice import BankPractice  # noqa: E402  (её движок; пакет app — её)
from app.skills import SkillsService  # noqa: E402

notation = None
if (BACKEND / "answer_notation.py").exists():
    notation = _load("axiom_answer_notation", BACKEND / "answer_notation.py")
    core = types.ModuleType("app.core")      # наш answer_check импортирует app.core.answer_notation; app здесь — её пакет
    core.answer_notation = notation
    sys.modules["app.core"] = core
    sys.modules["app.core.answer_notation"] = notation
answer_check = _load("axiom_answer_check", BACKEND / "answer_check.py")
MODE = "после" if notation else "до"


# --- запись чисел ---------------------------------------------------------------------------------------------
def values_of(reference: str) -> list[Fraction] | None:
    """Значения эталона. Без модуля — простым разбором (до E1), чтобы оба режима строили одинаковый набор."""
    import re
    s = reference.replace("$", "").replace("{,}", ",").replace("\\,", "").replace("\\ ", " ").replace("−", "-").strip()
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    parts = [p.strip() for p in re.split(r";|\s+и\s+", s) if p.strip()]
    out = []
    for p in parts:
        if not re.fullmatch(r"-?\d+(?:[.,]\d+)?(?:/\d+)?", p):
            return None
        out.append(Fraction(p.replace(",", ".")))
    return out or None


def show(v: Fraction, dot: bool = False, minus: str = "-") -> str:
    if v.denominator == 1:
        text = str(v.numerator)
    else:
        d = v.numerator / v.denominator
        text = str(d) if Fraction(str(d)) == v else f"{v.numerator}/{v.denominator}"
        if not dot and "/" not in text:
            text = text.replace(".", ",")
    return text.replace("-", minus, 1)


def plain(values: list[Fraction]) -> str:
    return "; ".join(show(v) for v in values)


def alternative(values: list[Fraction], rng: random.Random) -> str:
    if len(values) == 1:
        v = values[0]
        options = ["x=" + show(v), "x = " + show(v), show(v) + " см", show(v) + "см"]
        if v.denominator != 1 and "/" not in show(v):
            options.append(show(v, dot=True))
        if v < 0:
            options.append(show(v, minus="−"))
        return rng.choice(options)
    a = [show(v) for v in values]
    options = ["; ".join(reversed(a)), " и ".join(a), ", ".join(a), "; ".join(f"x{i}={t}" for i, t in enumerate(a, 1)),
               "; ".join(f"x{'₀₁₂₃₄₅₆₇₈₉'[i]}={t}" for i, t in enumerate(a, 1)), ", ".join(f"x={t}" for t in a)]
    return rng.choice(options)


def ambiguous(values: list[Fraction]) -> str | None:
    if len(values) > 1:
        a = [show(v) for v in values]
        if all(v.denominator == 1 for v in values) and len(values) == 2:
            return ",".join(a)
        return " ".join(a)
    v = values[0]
    if v.denominator == 1 and 10 <= abs(v) < 1000:
        digits = str(abs(v.numerator))
        return ("-" if v < 0 else "") + digits[0] + " " + digits[1:]
    if v.denominator != 1 and "," in show(v):
        return show(v).replace(",", ", ")
    return None


def wrong(values: list[Fraction], rng: random.Random) -> list[Fraction]:
    if len(values) > 1 and rng.random() < 0.5:
        return values[:-1]
    i = rng.randrange(len(values))
    changed = list(values)
    changed[i] = -changed[i] if changed[i] != 0 and rng.random() < 0.5 else changed[i] + 1
    return changed if sorted(changed) != sorted(values) else [values[0] + 1, *values[1:]]


# --- проверщики -----------------------------------------------------------------------------------------------
CLARIFY = "уточнить"


def ours(answer: str, reference: str) -> str:
    if notation and answer_check.ambiguity_for_task(answer, reference):
        return CLARIFY
    return "верно" if answer_check.answers_match(answer, reference) else "неверно"


def hers(bank: BankPractice, card: dict, answer: str) -> str:
    sent = answer
    if notation:
        kind = notation.engine_kind(card)
        if notation.ambiguity(answer, kind):
            return CLARIFY
        sent = notation.for_engine(answer, kind)
    result = bank._grade_check(card["id"], sent, "")
    return "верно" if result.get("assessment") == "correct" else "неверно"


def cards_for(bank: BankPractice, number: int) -> list[dict]:
    out = []
    for card in bank.cards.values():
        if number not in card.get("oge_task_numbers", []) or card.get("workspace_type") != "short":
            continue
        if card.get("answer_type") not in ("number", "number_set") or card.get("requires_solution"):
            continue
        if values_of(str(card.get("answer") or "")):
            out.append(card)
    return sorted(out, key=lambda c: c["id"])


def build(bank: BankPractice):
    rng = random.Random(SEED)
    items = []
    for number in range(6, 16):
        pool = cards_for(bank, number)
        rng.shuffle(pool)
        plan = list(PLAN)
        while plan and pool:
            card = pool.pop()
            values = values_of(card["answer"])
            try:     # карточка, которую её движок без модели не проверит (или не примет эталон), в замер не идёт;
                     # отбор — без нашего разбора, чтобы набор в режимах «до» и «после» был один и тот же
                if bank._grade_check(card["id"], plain(values), "").get("assessment") != "correct":
                    continue
            except Exception:
                continue
            style, truth = plan[0]
            if style == "ambiguous":
                answer = ambiguous(values)
                if answer is None:
                    continue
            else:
                shown = values if truth else wrong(values, rng)
                answer = plain(shown) if style == "plain" else alternative(shown, rng)
            plan.pop(0)
            items.append((number, card, answer, truth, style))
    return items


def main():
    bank = BankPractice(SkillsService(ROOT / "axiom-ai" / "backend" / "data" / "kb"))
    items = build(bank)
    per = defaultdict(Counter)
    total = Counter()
    examples = defaultdict(list)
    for number, card, answer, truth, style in items:
        o = ours(answer, card["answer"])
        try:
            h = hers(bank, card, answer)
        except Exception as e:      # её проверка упала на записи — для ученика это «неверно»
            h = "неверно"
            examples["её проверка упала"].append((number, answer, card["answer"], type(e).__name__))
        for who, verdict in (("наш", o), ("её", h)):
            c = per[(number, who)]
            c["всего"] += 1
            if truth is True:
                c["верных"] += 1
                if verdict == "неверно":
                    c["отклонено верных"] += 1
                    examples[f"{who}: отклонён верный"].append((number, answer, card["answer"]))
            if truth is False and verdict == "верно":
                c["ложных «верно»"] += 1
                examples[f"{who}: засчитан неверный"].append((number, answer, card["answer"]))
            if truth is None:
                c["неоднозначных"] += 1
                if verdict == "верно":
                    c["неоднозначная засчитана"] += 1
                    examples[f"{who}: засчитана неоднозначная"].append((number, answer, card["answer"]))
            if verdict == CLARIFY:
                c["на уточнение"] += 1
                if truth is not None:
                    examples[f"{who}: лишнее уточнение"].append((number, answer, card["answer"]))
        if o == h:
            total["одинаковый вердикт"] += 1
        else:
            examples["вердикты расходятся"].append((number, answer, card["answer"], f"наш: {o}", f"её: {h}"))
        total["ответов"] += 1

    print(f"## Набор из {total['ответов']} ответов, режим «{MODE}»\n")
    print("| № | Проверщик | Ответов | Отклонено верных | Ложных «верно» | Неоднозначная засчитана | На уточнение |")
    print("|---|---|---|---|---|---|---|")
    sums = defaultdict(Counter)
    for number in range(6, 16):
        for who in ("наш", "её"):
            c = per[(number, who)]
            sums[who].update(c)
            print(f"| {number} | {who} | {c['всего']} | {c['отклонено верных']} из {c['верных']} | {c['ложных «верно»']} | "
                  f"{c['неоднозначная засчитана']} из {c['неоднозначных']} | {c['на уточнение']} |")
    print()
    for who in ("наш", "её"):
        c = sums[who]
        print(f"- **{who}:** отклонено верных {c['отклонено верных']} из {c['верных']} "
              f"({100 * c['отклонено верных'] / max(1, c['верных']):.1f} %); ложных «верно» {c['ложных «верно»']}; "
              f"неоднозначная засчитана {c['неоднозначная засчитана']} из {c['неоднозначных']}; "
              f"на уточнение {c['на уточнение']} из {c['всего']} ({100 * c['на уточнение'] / max(1, c['всего']):.1f} %)")
    print(f"- **Одинаковый вердикт:** {total['одинаковый вердикт']} из {total['ответов']} "
          f"({100 * total['одинаковый вердикт'] / max(1, total['ответов']):.1f} %)")
    for title, rows in examples.items():
        print(f"\n### {title} ({len(rows)})\n")
        for row in rows[:12]:
            print("- " + " | ".join(f"`{x}`" if i in (1, 2) else str(x) for i, x in enumerate(row)))


if __name__ == "__main__":
    main()
