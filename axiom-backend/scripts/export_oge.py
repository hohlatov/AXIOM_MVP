"""
Собирает банк заданий ОГЭ части 1 (№1–19) из сервиса Валентины в один файл для backend:
app/content/oge_bank.json (docs/architecture/valentina-ui-migration.md, фаза 1). Картинки к блокам 1–5
копируются во фронтенд (axiom-frontend/public/oge/). Backend не читает файлы соседнего сервиса — только этот
артефакт, который коммитится вместе с кодом; bank_version (хеш итогового содержимого) показывает, что банк изменился.

Что берём:
  - блоки заданий 1–5 с общим условием (текст, картинка, таблица) — все, полные и неполные;
  - отдельные задания 6–19: условие, варианты ответа, ответ, решение и данные для рисунка;
  - часть 2 (20–25): условие и критерии — публично; эталонный график (№22), эталонное построение (№23–25), образец
    решения и ответ — в закрытом поле grading, оно уходит только в проверку ИИ-сервиса и ученику не отдаётся.
    Поле visualization у №22 у Валентины публичное, но содержит упрощённое выражение и выколотые точки —
    фактически половину решения; у нас оно закрытое.

Запуск (из axiom-backend):  python -m scripts.export_oge [--bank ../axiom-ai/backend/data/tasks_1-25.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "content" / "oge_bank.json"
DEFAULT_BANK = ROOT.parent / "axiom-ai" / "backend" / "data" / "tasks_1-25.json"
FRONT_ASSETS = ROOT.parent / "axiom-frontend" / "public" / "oge"
ASSET_URL = "/oge/"

# Поля, нужные только чтобы нарисовать условие. Решение и «график-ответ» сюда не входят: их нельзя показывать до ответа.
VISUAL_KEYS = ("visualization", "diagram", "graph", "points", "range", "axis_marks", "visual_options")
# Часть 2: всё, что нужно проверке (структурной и ИИ), но не ученику до ответа. Критерии (grading_focus) API отдаёт отдельно.
GRADING_KEYS = ("grading_focus", "reference_solution", "solution_graph", "solution_diagram", "visualization", "answer", "context")
DIFFICULTY = {"базовый": 1, "сложный": 3}


def _difficulty(raw) -> int:
    return DIFFICULTY.get(str(raw or "").strip().lower(), 2)


def _external_id(number: int, condition: str, salt: str) -> str:
    digest = hashlib.sha256(f"{number}|{condition}|{salt}".encode("utf-8")).hexdigest()[:16]
    return f"oge-{number}-{digest}"


def answer_text(raw) -> str:
    """Ответ так, как его пишет ученик: список корней у Валентины («[-2, 5]» в JSON) → «-2; 5». Раньше сюда попадал
    str(list) («['1/3', 3]»): его не понимали ни ученик, ни проверка, и верный ответ не засчитывался."""
    if isinstance(raw, list):
        return "; ".join(answer_text(x) for x in raw)
    return str(raw if raw is not None else "")


_DELIM = re.compile(r"(\$\$.*?\$\$|\\\(.*?\\\)|\\\[.*?\\\]|\$[^$]*\$)", re.S)
_TEX_PLAIN = ((re.compile(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}"), r"\1/\2"), (re.compile(r"\\sqrt\{([^{}]+)\}"), r"√\1"),
              (re.compile(r"\\le\b"), "≤"), (re.compile(r"\\ge\b"), "≥"), (re.compile(r"\\infty\b"), "∞"),
              (re.compile(r"\\cdot\b"), "·"), (re.compile(r"\\pm\b"), "±"), (re.compile(r"\\cup\b"), "∪"),
              (re.compile(r"\\times\b"), "×"))


def plain_tex(text: str) -> str:
    r"""Формулы без разметки в тексте решения («Ответ: \frac{1}{3}, 3.») ученик видит как код. Вне $…$ и \(…\)
    переводим их в обычные символы: «1/3», «≤», «∞». Размеченные формулы не трогаем: их рисует KaTeX."""
    out = []
    for i, part in enumerate(_DELIM.split(text or "")):
        if i % 2 == 0:
            for rx, repl in _TEX_PLAIN:
                part = rx.sub(repl, part)
        out.append(part)
    return "".join(out)


_BRANCH = re.compile(r"(?<![\w^)])(-?x)([+-]\d+)([+-]\d+)(?=,&)")
_SIGNS = (
    (re.compile(r"(?<=[\w)}])--(?=\d)"), "+"), (re.compile(r"--(?=\d)"), ""),                   # x--1 → x+1, {--2 → {2
    (re.compile(r"\+\((-\d+)\)(?!\^)"), r"\1"), (re.compile(r"(?<![\w)}])\((\d+)\)(?=x)"), r"\1"),   # +(-4)x → -4x, (3)x → 3x
    (re.compile(r"\+-(?=[\dx])"), "-"),                                                     # +-2 → -2
    (re.compile(r"\bD=(-\d+)\^2"), r"D=(\1)^2"),                                            # D=-2^2 → D=(-2)^2
    (re.compile(r"(?<![\w.,])(?<!\{,\})1(?=x)"), ""),                                                 # -1x → -x
    (_BRANCH, lambda m: f"{m[1]}{int(m[2]) + int(m[3]):+d}"),                               # ветвь x+1+3 → x+4
    (re.compile(r"(?:(?<=x)|(?<=\^2)|(?<=\}))[+-]0(?!\d|[.,]\d|\{,\}|[x(]|\\cdot)"), ""),                      # x-0 → x, (x+2)^2+0 → (x+2)^2
    (re.compile(r"\(x\)\^(?=\d)"), "x^"),
    (re.compile(r"\\left\((\(x[+-]\d+\)\^2)\\right\)(?!\^)"), r"\1"),                              # лишние скобки вокруг квадрата
)


def clean_signs(text: str) -> str:
    r"""Условия и решения в банке собраны подстановкой чисел в шаблон: «x--1+3», «x^2+(-4)x+(-5)», «-1x». Приводим
    запись внутри формул к школьной, значение выражений не меняется. Вне формул убираем только сдвоенный плюс."""
    parts = _DELIM.split(text or "")
    for i, part in enumerate(parts):
        if i % 2 == 0:
            parts[i] = re.sub(r"\+ \+ (?=\d)", "+ ", part)
            continue
        for rx, repl in _SIGNS:
            part = rx.sub(repl, part)
        parts[i] = part
    # «1x=3, поэтому x=3» после чистки повторяет одно и то же дважды
    return re.sub(r"(\\\(.+?\\\)), поэтому \1", r"\1", "".join(parts))


def _grading(t: dict) -> dict:
    """Закрытые данные части 2. Образец решения ученик видит после проверки, поэтому его запись тоже чистим."""
    out = {k: t.get(k) for k in GRADING_KEYS if t.get(k) not in (None, [], {}, "")}
    if isinstance(out.get("reference_solution"), str):
        out["reference_solution"] = clean_signs(out["reference_solution"])
    return out


def broken_reason(number: int, condition: str, solution: str = "") -> str | None:
    """Задание, которое ученику не показываем; импорт снимает такие с выдачи.
    №13: условие без самого неравенства («Решите неравенство и укажите номер рисунка…»), по тексту его не решить.
    №6: ответ — бесконечная дробь, округлённая без просьбы в условии (72/7 → 10,285); на ОГЭ таких не бывает."""
    if number == 13 and condition.strip().startswith("Решите неравенство") and not re.search(r"\d", condition):
        return "В условии нет самого неравенства: ждёт правки в банке"
    if number == 6 and r"\approx" in solution:
        return "Ответ округлён, а в условии об этом не сказано: ждёт правки в банке"
    return None


def _images(images: list[dict] | None) -> list[dict]:
    return [{"id": i.get("id"), "url": ASSET_URL + Path(str(i.get("url", ""))).name, "caption": i.get("caption", "")}
            for i in images or []]


def _copy_asset(src: Path, dst: Path) -> None:
    """В копии сервиса картинки могут лежать указателями Git LFS (131 байт текста). Такой указатель не копируем:
    оставляем уже скачанный файл, если его хеш совпадает с указателем, иначе просим скачать оригинал."""
    head = src.read_bytes()[:200]
    if not head.startswith(b"version https://git-lfs"):
        shutil.copyfile(src, dst)
        return
    oid = head.decode().split("sha256:")[1].split()[0]
    if dst.exists() and hashlib.sha256(dst.read_bytes()).hexdigest() == oid:
        return
    raise SystemExit(f"{src.name} — указатель Git LFS. Скачайте оригинал в {dst} "
                     f"(huggingface.co/spaces/valentinashumakova/axiom-ai-agent/resolve/<коммит>/backend/assets/{src.name})")


def _fix_escapes(value):
    """В банке встречается испорченное экранирование: начало команды frac (обратная косая + f) JSON прочитал как символ
    перевода страницы U+000C. Возвращаем обратную косую черту, иначе KaTeX не разберёт формулу. Рекурсивно — для
    таблиц и рисунков."""
    if isinstance(value, str):
        return value.replace(chr(12), r"\f").replace(chr(8), r"\b")
    if isinstance(value, list):
        return [_fix_escapes(v) for v in value]
    if isinstance(value, dict):
        return {k: _fix_escapes(v) for k, v in value.items()}
    return value


def split_markdown_table(text: str) -> tuple[str, dict | None]:
    """Таблица в условии записана Markdown-строками «| a | b |». Выносим её в данные задания (visual.table), чтобы
    фронтенд нарисовал настоящую таблицу, а не строки с вертикальными чертами. Строки-подзаголовки («| **…** ||»)
    становятся строкой с пустой второй ячейкой; жирное выделение «**» снимается."""
    lines = text.split("\n")
    start = next((i for i, line in enumerate(lines) if re.fullmatch(r"\s*\|.*\|\s*", line)), None)
    if start is None:
        return text, None
    end = start
    while end < len(lines) and re.fullmatch(r"\s*\|.*\|\s*", lines[end]):
        end += 1
    cells = [[c.replace("**", "").strip() for c in line.strip().strip("|").split("|")] for line in lines[start:end]]
    if len(cells) < 2 or not all(re.fullmatch(r":?-{3,}:?", c) for c in cells[1]):
        return text, None
    width = len(cells[0])
    rows = [(row + [""] * width)[:width] for row in cells[2:]]
    rest = "\n".join(lines[:start] + lines[end:]).strip()
    return rest, {"headers": cells[0], "rows": rows}


def build(raw: list[dict], bank_version: str) -> dict:
    contexts, tasks = [], []
    for block in (b for b in raw if isinstance(b.get("tasks"), list)):
        ctx = block.get("context") or {}
        key = "ctx-" + hashlib.sha256(str(ctx.get("text", "")).encode("utf-8")).hexdigest()[:12]
        numbers = {int(t["task_number"]) for t in block["tasks"]}
        contexts.append({
            "key": key, "topic": block.get("topic"), "subtopic": block.get("subtopic"),
            "text": ctx.get("text", ""), "images": _images(ctx.get("images")), "table": ctx.get("table"),
            "complete": all(n in numbers for n in range(1, 6)),
        })
        for t in block["tasks"]:
            n = int(t["task_number"])
            question, md_table = split_markdown_table(t.get("condition", ""))
            table = t.get("table") or md_table
            tasks.append({
                "external_id": _external_id(n, t.get("condition", ""), f"{block.get('subtopic')}|{t.get('task_number_in_subtopic')}"),
                "oge_number": n, "topic": block.get("topic") or "Прикладные задачи", "subtopic": block.get("subtopic"),
                "difficulty": _difficulty(block.get("difficulty")), "question": question,
                "options": None, "answer": answer_text(t.get("answer")), "solution": plain_tex(t.get("solution", "")),
                "visual": {"table": table} if table else None, "context_key": key, "grading": None,
            })
    for t in raw:
        if "tasks" in t:
            continue
        n = int(t.get("task_number") or 0)
        if not 6 <= n <= 25:
            continue
        part2 = n >= 20
        visual = None if part2 else {k: t[k] for k in VISUAL_KEYS if t.get(k) not in (None, [], {}, "")}
        tasks.append({
            # Одно условие («На рисунке изображено множество решений…») бывает у разных заданий с разным рисунком и
            # ответом, поэтому в id входят подтема и ответ (у Валентины id из номера, условия и порядкового номера совпадают).
            # id считается по исходному условию, без clean_signs: иначе у ученика пропадёт связь с решёнными заданиями.
            "external_id": _external_id(n, t.get("condition", ""),
                                        f"{t.get('task_number_in_subtopic', '')}|{t.get('subtopic', '')}|{t.get('answer', '')}"),
            "oge_number": n, "topic": t.get("topic"), "subtopic": t.get("subtopic"),
            "difficulty": _difficulty(t.get("difficulty")), "question": clean_signs(t.get("condition", "")),
            "options": [str(o) for o in t["options"]] if t.get("options") else None,
            "answer": answer_text(t.get("answer")), "solution": clean_signs(plain_tex(t.get("solution", ""))),
            "visual": visual or None, "context_key": None,
            "grading": _grading(t) if part2 else None,
            **({"hidden": reason} if (reason := broken_reason(n, t.get("condition", ""), t.get("solution") or "")) else {}),
        })
    ids = [t["external_id"] for t in tasks]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise SystemExit(f"Совпадающие external_id: {sorted(duplicates)[:5]} — задания-дубликаты в банке")
    return {"bank_version": bank_version, "contexts": contexts, "tasks": tasks}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bank", type=Path, default=DEFAULT_BANK)
    args = ap.parse_args()
    source = args.bank.read_bytes()
    data = build(_fix_escapes(json.loads(source.decode("utf-8"))), "")
    # Версия — хеш итогового содержимого, а не исходного файла: правка экспорта (разбор таблиц, починка формул)
    # тоже должна дойти до уже загруженных заданий при импорте.
    content = json.dumps({"contexts": data["contexts"], "tasks": data["tasks"]}, ensure_ascii=False, sort_keys=True)
    data["bank_version"] = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    assets = args.bank.parent.parent / "assets"
    FRONT_ASSETS.mkdir(parents=True, exist_ok=True)
    needed = {Path(i["url"]).name for c in data["contexts"] for i in c["images"]}
    for name in sorted(needed):
        _copy_asset(assets / name, FRONT_ASSETS / name)
    print(f"{OUT.name}: {len(data['contexts'])} блоков 1–5, {len(data['tasks'])} заданий, версия {data['bank_version']}; "
          f"картинок скопировано: {len(needed)}")


if __name__ == "__main__":
    main()
