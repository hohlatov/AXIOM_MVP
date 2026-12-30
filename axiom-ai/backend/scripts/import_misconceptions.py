"""Каталог ошибок и карточки метода из репозитория Валентины → data/misconceptions.

    python scripts/import_misconceptions.py <её каталог backend>

Каталог берётся целиком (без «соседней» ошибки поиск назвал бы не ту), но только с полями, нужными для поиска.
Карточки — только те, что могут сработать по тексту ответа.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "misconceptions"


def main(upstream: Path) -> None:
    catalog = json.loads((upstream / "data/kb/misconceptions_alg.json").read_text(encoding="utf-8"))
    entries = [{k: m[k] for k in ("id", "subtopic_id", "title", "signature")} for m in catalog["misconceptions"]]
    found_by_text = {m["id"] for m in entries if m["signature"]["kind"] in ("value", "set") or m["signature"].get("detector")}
    cards = [c for c in json.loads((upstream / "data/h03/method_cards_by_misconception.json").read_text(encoding="utf-8"))
             if c["misconception_id"] in found_by_text]
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in (("catalog.json", {"version": catalog["version"], "misconceptions": entries}), ("method_cards.json", cards)):
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"ошибок {len(entries)}, находятся по тексту {len(found_by_text)}, карточек {len(cards)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
