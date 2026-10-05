from __future__ import annotations

import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "data" / "kb"


def main() -> int:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    available = {unicodedata.normalize("NFC", str(path.relative_to(ROOT))): path for path in ROOT.rglob("*.json")}
    profiles_doc = json.loads((ROOT / "skill_generation_profiles.json").read_text(encoding="utf-8"))
    profiles = profiles_doc.get("profiles", {})
    errors: list[str] = []
    counts = Counter()
    known_skill_ids: set[str] = set()
    skill_locations: dict[str, str] = {}

    for relative in manifest["topic_files"]:
        topic = json.loads(available[unicodedata.normalize("NFC", relative)].read_text(encoding="utf-8"))
        for subtopic in topic.get("subtopics", []):
            counts["subtopics"] += 1
            examples = subtopic.get("examples", [])
            skill_ids = {skill.get("skill_id") for skill in subtopic.get("skills", [])}
            if len(skill_ids) != len(subtopic.get("skills", [])):
                errors.append(f"{subtopic['subtopic_id']}: повторяющийся skill_id")
            known_skill_ids.update(skill_ids)
            for level in ("1", "2", "3"):
                if not subtopic.get("difficulty_levels", {}).get(level):
                    errors.append(f"{subtopic['subtopic_id']}: нет описания уровня {level}")
                if not any(example.get("difficulty") == int(level) for example in examples):
                    errors.append(f"{subtopic['subtopic_id']}: нет ни одного примера уровня {level}")
            for skill_id in skill_ids:
                counts["skills"] += 1
                if skill_id in skill_locations:
                    errors.append(f"{subtopic['subtopic_id']}: skill_id {skill_id} уже используется в {skill_locations[skill_id]}")
                skill_locations[skill_id] = subtopic["subtopic_id"]
                profile = profiles.get(skill_id, {})
                for level in ("1", "2", "3"):
                    counts["skill_levels"] += 1
                    if not profile.get("levels", {}).get(level, {}).get("goal"):
                        errors.append(f"{subtopic['subtopic_id']}/{skill_id}: нет профиля уровня {level}")
            for index, example in enumerate(examples):
                if example.get("skill_id") not in skill_ids:
                    errors.append(f"{subtopic['subtopic_id']}: пример {index} с неизвестным skill_id")
                for field in ("statement", "answer", "solution", "answer_type", "difficulty"):
                    if example.get(field) in (None, ""):
                        errors.append(f"{subtopic['subtopic_id']}: пример {index} без поля {field}")

    extra_profiles = set(profiles) - known_skill_ids
    if extra_profiles:
        errors.append(f"Лишние профили: {', '.join(sorted(extra_profiles)[:10])}")
    print(json.dumps({**counts, "errors": len(errors)}, ensure_ascii=False, indent=2))
    for error in errors:
        print(f"ERROR: {error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
