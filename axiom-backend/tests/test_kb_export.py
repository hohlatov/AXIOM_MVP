"""
Артефакт app/content/kb_tasks.json — срез базы знаний Валентины для наших 7 тем
(docs/architecture/ai-integration.md, фаза 2). Проверяем целостность и что он не отстал от источника.
"""
import json
from pathlib import Path

import pytest

from app.content.kb_map import SUBTOPIC_TO_TOPIC, TOPIC_SUBTOPICS

ARTIFACT = Path(__file__).resolve().parents[1] / "app" / "content" / "kb_tasks.json"
KB_SOURCE = Path(__file__).resolve().parents[2] / "axiom-ai" / "backend" / "data" / "kb"


@pytest.fixture(scope="module")
def data():
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def test_every_path_topic_has_tasks_and_examples(data):
    for topic in TOPIC_SUBTOPICS:
        kinds = {i["kind"] for i in data["items"] if i["topic"] == topic}
        assert kinds == {"task", "example"}, topic


def test_ids_unique_and_fields_sane(data):
    ids = [i["external_id"] for i in data["items"]]
    assert len(ids) == len(set(ids))
    for i in data["items"]:
        assert i["subtopic_id"] in SUBTOPIC_TO_TOPIC and SUBTOPIC_TO_TOPIC[i["subtopic_id"]] == i["topic"]
        assert i["difficulty"] in (1, 2, 3)
        assert i["question"].strip() and i["correct_answer"].strip()
        assert i["answer_type"] in ("number", "number_set", "interval", "point", "point_set")
        assert len(i["correct_answer"]) <= 255


def test_every_task_has_error_hints_pointing_to_wrong_answers(data):
    for i in (x for x in data["items"] if x["kind"] == "task"):
        assert i["error_hints"], i["external_id"]
        for h in i["error_hints"]:
            assert h["error_code"].startswith(i["subtopic_id"] + "."), (i["external_id"], h["error_code"])
            assert h["answer"] != i["correct_answer"], i["external_id"]


def test_artifact_matches_valentina_source(data):
    """Если Валентина обновила KB или мы поменяли карту тем — артефакт надо перегенерировать."""
    if not KB_SOURCE.exists():  # в образе backend соседнего сервиса нет
        pytest.skip("axiom-ai не рядом")
    from scripts.export_kb import build

    assert build(KB_SOURCE)["kb_version"] == data["kb_version"], "запустите: python -m scripts.export_kb"
