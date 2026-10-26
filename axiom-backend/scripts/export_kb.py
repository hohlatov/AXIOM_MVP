"""
Собирает из базы знаний Валентины (axiom-ai/backend/data/kb) один файл заданий для backend:
app/content/kb_tasks.json. Backend не читает файлы соседнего сервиса — только этот артефакт,
который коммитится вместе с кодом; kb_version (хеш содержимого) позволяет понять, что контент изменился.

Берём только то, что можно проверить автоматически и показать как текст:
  - подтемы со статусом authored (legacy_ok ждут ревью);
  - ответ — число, множество, интервал, точка(и); текст, выражения и доказательства не сверить;
  - без графика (requires_graph) — рисовать условие пока нечем;
  - проверочное задание — только с типовыми ошибками (diagnostic.distractors): занятие пути опирается на них в разборе.
    Новые задания без них (например, 9.3.x от 10.10) доступны в «Навыках» (scripts/export_skills.py).

Запуск (из axiom-backend):  python -m scripts.export_kb [--kb ../axiom-ai/backend/data/kb]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.content.kb_map import SUBTOPIC_TO_TOPIC  # noqa: E402

AUTO_TYPES = ("number", "number_set", "interval", "point", "point_set")
OUT = ROOT / "app" / "content" / "kb_tasks.json"


def _hints(item: dict, titles: dict[str, str], prefix: str) -> list[dict]:
    """Дистракторы задания: неверный ответ → код ошибки, её название из каталога и подсказка."""
    out = []
    for d in (item.get("diagnostic") or {}).get("distractors") or []:
        if d.get("answer") and d.get("error_code"):
            code = d["error_code"]               # в БЗ встречаются коды без номера подтемы; в журнале все вида «3.2.1.…»
            out.append({"answer": d["answer"], "error_code": code if code.startswith(prefix) else prefix + code,
                        "title": titles.get(d["error_code"], ""), "hint": d.get("hint", "")})
    return out


def _convert(item: dict, topic: str, subtopic: dict, kind: str, titles: dict[str, str]) -> dict | None:
    if item.get("answer_type") not in AUTO_TYPES or item.get("requires_graph"):
        return None
    if not str(item.get("answer", "")).strip() or not str(item.get("statement", "")).strip():
        return None
    hints = _hints(item, titles, subtopic["subtopic_id"] + ".")
    if kind == "task" and not hints:
        return None
    return {
        "external_id": item["id"],
        "kind": kind,                      # "task" — проверочное задание, "example" — разобранный пример
        "topic": topic,
        "subtopic_id": subtopic["subtopic_id"],
        "subtopic_title": subtopic["title"],
        "skill_id": item.get("skill_id"),
        "difficulty": int(item.get("difficulty", 1)),
        "question": item["statement"],
        "correct_answer": str(item["answer"]),
        "answer_type": item["answer_type"],
        "explanation": item.get("solution", ""),
        "common_mistake": item.get("common_mistake"),
        "error_hints": hints,
    }


def build(kb_dir: Path) -> dict:
    nfc = unicodedata.normalize
    files = {nfc("NFC", p.relative_to(kb_dir).as_posix()): p for p in kb_dir.rglob("*.json")}
    manifest = json.loads((kb_dir / "manifest.json").read_text(encoding="utf-8"))
    items: list[dict] = []
    for rel in manifest["topic_files"]:
        doc = json.loads(files[nfc("NFC", rel)].read_text(encoding="utf-8"))
        for sub in doc["subtopics"]:
            topic = SUBTOPIC_TO_TOPIC.get(sub["subtopic_id"])
            if not topic or sub.get("content_status") != "authored":
                continue
            titles = {e["error_code"]: e.get("description", "") for e in sub.get("common_errors", [])}
            for key, kind in (("assessment_pool", "task"), ("examples", "example")):
                for raw in sub.get(key, []):
                    converted = _convert(raw, topic, sub, kind, titles)
                    if converted:
                        items.append(converted)
    items.sort(key=lambda i: i["external_id"])
    digest = hashlib.sha256(json.dumps(items, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"kb_version": digest, "items": items}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", type=Path, default=ROOT.parent / "axiom-ai" / "backend" / "data" / "kb")
    args = ap.parse_args()
    data = build(args.kb)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    tasks = [i for i in data["items"] if i["kind"] == "task"]
    print(f"kb_version={data['kb_version']}: {len(tasks)} заданий, "
          f"{len(data['items']) - len(tasks)} примеров -> {OUT.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
