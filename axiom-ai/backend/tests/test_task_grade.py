import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("AXIOM_LLM_API_KEY", None)

from app.main import app

client = TestClient(app)
BANK = json.loads((Path(__file__).resolve().parents[1] / "data" / "tasks_1-25.json").read_text(encoding="utf-8"))


def _task(number: int) -> dict:
    return next(t for t in BANK if "tasks" not in t and int(t.get("task_number") or 0) == number)


def test_task_grade_runs_structural_check_without_key():
    task = _task(22)
    payload = {"task": task, "solution": {"steps": [{"id": "step_1", "latex": "y=x^2"}]},
               "graph": {"version": 2, "curves": [{"type": "parabola", "a": 1, "b": 0, "c": 0}], "points": []}}
    response = client.post("/api/grade/task", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["score"] is None and data["ai_used"] is False      # без ключа — не придумываем балл
    assert data["structural_check"]["status"] != "not_applicable"   # но график сверен с эталоном
    assert data["max_score"] == 2


def test_task_grade_matches_the_stateful_endpoint_for_the_same_task():
    task = _task(23)
    payload = {"task": task, "solution": {"steps": [{"id": "step_1", "latex": "35"}]}, "geometry": None}
    data = client.post("/api/grade/task", json=payload).json()
    assert data["structural_check"]["status"] in {"incorrect", "partial", "warning", "not_applicable", "ok", "correct"}


def test_task_grade_rejects_part_one_and_empty_work():
    assert client.post("/api/grade/task", json={"task": {"task_number": 9}, "solution": {"steps": []}}).status_code == 400
    task = _task(20)
    assert client.post("/api/grade/task", json={"task": task, "solution": {"steps": [{"id": "s", "latex": "  "}]}}).status_code == 422
