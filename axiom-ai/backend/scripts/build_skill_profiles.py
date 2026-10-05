from __future__ import annotations

import json
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "data" / "kb"
OUTPUT = ROOT / "skill_generation_profiles.json"

LEVEL_RULES = {
    "1": {
        "structure": "Одно ключевое действие или прямое применение определения/правила; без скрытого выбора метода.",
        "steps": "Ожидается 1–2 содержательных шага.",
        "check": "Проверить, что вычислительная громоздкость не маскирует проверяемый навык.",
    },
    "2": {
        "structure": "Тот же навык остаётся центральным, но добавляется одно ограничение, преобразование или связанный промежуточный шаг.",
        "steps": "Ожидается 2–3 содержательных шага.",
        "check": "Проверить дополнительное условие, ограничения и отсутствие неоднозначного ответа.",
    },
    "3": {
        "structure": "Многошаговая задача с выбором метода, разбором случаев, обоснованием или сочетанием двух представлений; увеличение чисел само по себе не считается усложнением.",
        "steps": "Ожидается не менее 3 содержательных шагов или полноценное доказательство.",
        "check": "Независимо решить задачу, проверить граничные случаи, ограничения и соответствие заявленному уровню.",
    },
}


def load_topics() -> list[dict]:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    available = {
        unicodedata.normalize("NFC", str(path.relative_to(ROOT))): path
        for path in ROOT.rglob("*.json")
        if path.name not in {OUTPUT.name, "manifest.json"}
    }
    return [
        json.loads(available[unicodedata.normalize("NFC", relative)].read_text(encoding="utf-8"))
        for relative in manifest["topic_files"]
    ]


def main() -> None:
    profiles: dict[str, dict] = {}
    for topic in load_topics():
        for subtopic in topic.get("subtopics", []):
            constraints = subtopic.get("generation_rules", {}).get("constraints", [])
            for skill in subtopic.get("skills", []):
                levels = {}
                for level in ("1", "2", "3"):
                    rule = LEVEL_RULES[level]
                    levels[level] = {
                        "goal": f"Проверить навык «{skill['title']}», не подменяя его соседним навыком подтемы.",
                        "difficulty": subtopic.get("difficulty_levels", {}).get(level, ""),
                        "structure": rule["structure"],
                        "expected_work": rule["steps"],
                        "quality_check": rule["check"],
                    }
                profiles[skill["skill_id"]] = {
                    "skill_id": skill["skill_id"],
                    "skill_title": skill["title"],
                    "subtopic_id": subtopic["subtopic_id"],
                    "subtopic_title": subtopic["title"],
                    "section_id": str(topic["section_id"]),
                    "levels": levels,
                    "domain_constraints": constraints,
                }
    payload = {"version": 1, "profile_count": len(profiles), "profiles": profiles}
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(profiles)} skill profiles and {len(profiles) * 3} level profiles to {OUTPUT}")


if __name__ == "__main__":
    main()
