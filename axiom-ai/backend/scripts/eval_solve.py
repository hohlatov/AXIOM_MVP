"""
Eval «решает ли модель задания базы знаний верно» — общий замер для выбора и
смены LLM-провайдера (docs/architecture/ai-integration.md, раздел 7).

Берёт проверочные задания (assessment_pool) подтем со статусом authored, просит
модель дать итоговый ответ, сверяет с эталоном и считает точность и задержку.

  python -m scripts.eval_solve --selfcheck            # без ключа: целостность эталонов
  python -m scripts.eval_solve --limit 50 --seed 1    # замер на модели из окружения
  python -m scripts.eval_solve --prefix 3. --out report.json

Модель и провайдер задаются так же, как в сервисе (app/llm.py). Это замер
математики, не безопасности: атаки на промпт репетитора — отдельный набор.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import llm  # noqa: E402
from app.exam import check_short_answer  # noqa: E402

SYSTEM = (
    "Ты решаешь задание ОГЭ по математике. Реши внимательно и в последней строке "
    "напиши только «Ответ: <итоговый ответ>» без единиц измерения и пояснений. "
    "Десятичные дроби пиши через запятую или точку, обыкновенные — как 3/4."
)


# Эти типы ответа сверяются автоматически; выражения, текст и доказательства — нет
# (эквивалентные записи не распознать без CAS или LLM-судьи), в замер не берём.
AUTO_TYPES = ("number", "number_set", "interval", "point", "point_set")


def load_items(prefix: str = "", include_legacy: bool = False, types: tuple[str, ...] = AUTO_TYPES) -> list[dict]:
    kb = ROOT / "data" / "kb"
    manifest = json.loads((kb / "manifest.json").read_text(encoding="utf-8"))
    nfc = unicodedata.normalize
    available = {nfc("NFC", p.relative_to(kb).as_posix()): p for p in kb.rglob("*.json")}
    items = []
    for rel in manifest["topic_files"]:
        topic = json.loads(available[nfc("NFC", rel)].read_text(encoding="utf-8"))
        for sub in topic["subtopics"]:
            if prefix and not sub["subtopic_id"].startswith(prefix):
                continue
            if sub.get("content_status") != "authored" and not include_legacy:
                continue
            for task in sub.get("assessment_pool", []):
                if types and task.get("answer_type") not in types:
                    continue
                items.append({**task, "subtopic_id": sub["subtopic_id"], "section": topic["section"]})
    return items


def clean(value: object) -> str:
    """Убирает LaTeX-обёртку эталона/ответа: $2{,}5$ → 2.5, \\dfrac{3}{4} → 3/4."""
    s = str(value)
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    s = s.replace("{,}", ".").replace("\\,", "").replace("\\%", "%").replace("$", "")
    s = s.replace("\\cdot", "*").replace("\\left", "").replace("\\right", "")
    return s.strip().rstrip(".")


def matches(model_answer: str, reference: object) -> bool:
    return check_short_answer(clean(model_answer), clean(reference))


def extract_answer(text: str) -> str:
    found = re.findall(r"(?:Ответ|ОТВЕТ)\s*[:\-–]\s*(.+)", text)
    return found[-1].strip() if found else text.strip().splitlines()[-1] if text.strip() else ""


def selfcheck(items: list[dict]) -> int:
    bad = [i["id"] for i in items if not str(i.get("answer", "")).strip()]
    unstable = [i["id"] for i in items if not matches(clean(i["answer"]), i["answer"])]
    types = defaultdict(int)
    for i in items:
        types[i.get("answer_type", "?")] += 1
    print(f"заданий: {len(items)}; типы ответа: {dict(types)}")
    print(f"без эталонного ответа: {len(bad)} {bad[:5]}")
    print(f"эталон не равен сам себе после нормализации: {len(unstable)} {unstable[:5]}")
    return 1 if bad or unstable else 0


def solve(item: dict, model: str) -> dict:
    started = time.perf_counter()
    try:
        text = llm.complete(system=SYSTEM, user=item["statement"], default_model=model,
                            max_tokens=1500, temperature=0.0, api="chat")
        error = None
    except Exception as exc:  # провайдер упал — считаем неверным, но не роняем замер
        text, error = "", f"{type(exc).__name__}: {exc}"
    given = extract_answer(text)
    return {"id": item["id"], "section": item["section"], "subtopic_id": item["subtopic_id"],
            "ok": error is None and matches(given, item["answer"]), "given": given,
            "expected": clean(item["answer"]), "seconds": round(time.perf_counter() - started, 2),
            "error": error}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="", help="только подтемы с таким началом id, например 3.")
    ap.add_argument("--limit", type=int, default=0, help="случайная подвыборка")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--model", default="gpt-4o-mini", help="модель по умолчанию, если не задана в окружении")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--include-legacy", action="store_true")
    ap.add_argument("--all-types", action="store_true", help="включить выражения/текст/доказательства")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    items = load_items(args.prefix, args.include_legacy, () if args.all_types else AUTO_TYPES)
    if args.limit and args.limit < len(items):
        items = random.Random(args.seed).sample(items, args.limit)
    if args.selfcheck:
        return selfcheck(items)
    if not llm.has_key():
        print("Нет ключа LLM (AXIOM_LLM_API_KEY / OPENAI_API_KEY). Для проверки данных: --selfcheck.")
        return 2

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda i: solve(i, args.model), items))
    times = sorted(r["seconds"] for r in results)
    by_section = defaultdict(list)
    for r in results:
        by_section[r["section"]].append(r["ok"])
    report = {
        "model": llm.resolve_model(args.model), "total": len(results),
        "accuracy": round(sum(r["ok"] for r in results) / max(len(results), 1), 3),
        "errors": sum(1 for r in results if r["error"]),
        "seconds_p50": statistics.median(times) if times else 0,
        "seconds_p95": times[int(len(times) * 0.95) - 1] if times else 0,
        "by_section": {k: round(sum(v) / len(v), 3) for k, v in sorted(by_section.items())},
        "failures": [r for r in results if not r["ok"]][:30],
    }
    print(json.dumps({k: v for k, v in report.items() if k != "failures"}, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
