"""POST /api/tutor/task — подсказка 1–4 к заданию, которое приходит в запросе (банк ОГЭ хранится в AXIOM)."""
import os

os.environ.pop("OPENAI_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
TASK = {"task_number": 9, "condition": "Решите уравнение $x^2=9$.", "topic": "Уравнения", "subtopic": "Квадратные",
        "solution": "$x=\pm 3$", "answer": "-3; 3"}


def test_level_follows_the_number_of_mistakes():
    r = client.post("/api/tutor/task", json={"task": TASK, "attempts": [{"answer": "3", "correct": False}] * 3})
    assert r.status_code == 200
    body = r.json()
    assert body["level"] == 3 and body["mistakes"] == 3 and body["hint"] and body["ai_used"] is False


def test_part_two_and_empty_condition_are_rejected():
    assert client.post("/api/tutor/task", json={"task": {**TASK, "task_number": 21}}).status_code == 400
    assert client.post("/api/tutor/task", json={"task": {**TASK, "condition": ""}}).status_code == 422
