
from pathlib import Path
import os

from fastapi.testclient import TestClient

os.environ.pop("OPENAI_API_KEY", None)

from app.main import app, repo

client = TestClient(app)


def test_health_has_all_numbers():
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert all(str(n) in data["task_counts"] for n in range(20, 26))


def test_public_task_hides_private_fields():
    response = client.get("/api/tasks/22/random")
    assert response.status_code == 200
    data = response.json()
    assert "condition" in data
    assert "grading_focus" in data
    assert "answer" not in data
    assert "reference_solution" not in data
    assert "solution_graph" not in data


def test_grade_without_key_returns_ungraded_not_fake_score():
    task = repo.random_public(22)
    payload = {
        "task_id": task.id,
        "solution": {"steps": [{"id": "step_1", "latex": "y=x^2"}]},
        "graph": {"version": 2, "curves": [{"type": "parabola", "a": 1, "b": 0, "c": 0}], "points": []},
        "geometry": None,
    }
    response = client.post("/api/grade", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["score"] is None
    assert data["ai_used"] is False


def test_unknown_task_id():
    payload = {
        "task_id": "oge-22-doesnotexist",
        "solution": {"steps": [{"id": "step_1", "latex": "x=1"}]},
    }
    assert client.post("/api/grade", json=payload).status_code == 404


def test_multiple_choice_number_is_accepted_for_task_11():
    data = client.get('/api/review/11').json()
    first = data['tasks'][0]
    assert first['options'][0].replace(' ', '') == 'k>0,b>0'
    ok = client.post('/api/answer', json={'task_id': first['id'], 'answer': '1'})
    assert ok.status_code == 200
    assert ok.json()['correct'] is True
    wrong = client.post('/api/answer', json={'task_id': first['id'], 'answer': '2'})
    assert wrong.status_code == 200
    assert wrong.json()['correct'] is False
