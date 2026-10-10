"""POST /api/skills/check/task — проверка задания навыка без хранения состояния (задание приходит в запросе)."""
import os

os.environ.setdefault("AXIOM_MOCK_LLM", "1")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
TASK = {"statement": "Решите уравнение $x^2-9x=0$.", "answer": "$0; 9$", "solution": "$x(x-9)=0$",
        "answer_type": "number_set", "requires_solution": False, "skill": "Неполное квадратное уравнение"}


def test_checks_task_passed_in_request():
    r = client.post("/api/skills/check/task", json={"task": TASK, "answer": "0; 9"})
    assert r.status_code == 200
    body = r.json()
    assert body["correct"] is True and body["assessment"] == "correct"


def test_wrong_answer_is_reported():
    body = client.post("/api/skills/check/task", json={"task": TASK, "answer": "3"}).json()
    assert body["correct"] is False and body["errors"]


def test_empty_answer_and_missing_statement_are_rejected():
    assert client.post("/api/skills/check/task", json={"task": TASK}).status_code == 422
    assert client.post("/api/skills/check/task", json={"task": {**TASK, "statement": ""}, "answer": "1"}).status_code == 422
