"""POST /api/tutor/together — «Решаем вместе»: одна реплика пошагового разбора (без состояния)."""
import json
import os

os.environ.setdefault("AXIOM_MOCK_LLM", "1")

from fastapi.testclient import TestClient  # noqa: E402

from app import llm, together  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
TASK = {"task_number": 9, "condition": "Решите уравнение $2x+3=7$.", "topic": "Уравнения", "solution": "$2x=4$, $x=2$", "answer": "2"}


def test_first_turn_asks_a_question_without_evaluating():
    body = client.post("/api/tutor/together", json={"task": TASK, "dialog": []}).json()
    assert body["reply"] and body["step_ok"] is None and body["done"] is False


def test_rejects_part_two_and_empty_condition():
    assert client.post("/api/tutor/together", json={"task": {**TASK, "task_number": 22}}).status_code == 400
    assert client.post("/api/tutor/together", json={"task": {**TASK, "condition": ""}}).status_code == 422


def test_model_gets_hidden_reference_and_dialog(monkeypatch):
    seen = {}

    def fake_complete(**kw):
        seen.update(kw)
        return json.dumps({"reply": "Верно! Что дальше?", "step_ok": True, "done": False})

    monkeypatch.setattr(llm, "complete", fake_complete)
    service = together.SolveTogether()
    service.mock = False
    out = service.turn(TASK, [{"role": "tutor", "text": "Что перенести?"}, {"role": "student", "text": "2x=4"}])
    assert out == {"reply": "Верно! Что дальше?", "step_ok": True, "done": False}
    payload = json.loads(seen["user"])
    assert payload["hidden_answer"] == "2" and payload["dialog"][-1]["text"] == "2x=4"
    assert seen["json_schema"]["required"] == ["reply", "step_ok", "done"]
