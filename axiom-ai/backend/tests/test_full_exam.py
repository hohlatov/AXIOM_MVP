
import os
os.environ.pop("OPENAI_API_KEY", None)

from fastapi.testclient import TestClient
from app.main import app

client=TestClient(app)

def test_full_exam_has_25_tasks():
    r=client.post("/api/exam/new")
    assert r.status_code==200
    data=r.json()
    assert [t["task_number"] for t in data["tasks"]]==list(range(1,26))
    assert "context_1_5" in data

def test_context_has_no_answers():
    data=client.post("/api/exam/new").json()
    blob=str(data)
    assert "reference_solution" not in blob
    assert '"answer"' not in blob

def test_short_answer_endpoint():
    data=client.post("/api/exam/new").json()
    task=next(t for t in data["tasks"] if t["task_number"]==6)
    r=client.post("/api/answer",json={"task_id":task["id"],"answer":"definitely-wrong"})
    assert r.status_code==200
    assert r.json()["correct"] is False

def test_second_part_uses_grade():
    data=client.post("/api/exam/new").json()
    task=next(t for t in data["tasks"] if t["task_number"]==20)
    r=client.post("/api/grade",json={
        "task_id":task["id"],
        "solution":{"steps":[{"id":"step_1","latex":"x=1"}]},
        "graph":None,
        "geometry":None
    })
    assert r.status_code==200

def test_public_exam_keeps_task_visualization_but_hides_solution_visuals():
    data=client.post("/api/exam/new").json()
    t16=next(t for t in data["tasks"] if t["task_number"]==16)
    assert "visualization" in t16
    blob=str(data)
    assert "solution_diagram" not in blob
    assert "solution_graph" not in blob

def test_task13_exposes_format_hint_without_answer():
    data=client.post("/api/exam/new").json()
    t13=next(t for t in data["tasks"] if t["task_number"]==13)
    assert t13.get("answer_format")
    assert "answer" not in t13


def test_review_variants_for_single_number():
    r=client.get("/api/review/16")
    assert r.status_code==200
    data=r.json()
    assert data["task_number"]==16
    assert data["count"]>1
    assert all(t["task_number"]==16 for t in data["tasks"])
    assert all("answer" not in t and "solution" not in t for t in data["tasks"])
    assert all("visualization" in t for t in data["tasks"])
