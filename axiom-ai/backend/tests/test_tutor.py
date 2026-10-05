
import os
os.environ.pop("OPENAI_API_KEY",None)
from fastapi.testclient import TestClient
from app.main import app
client=TestClient(app)

def test_short_tutor_tracks_mistakes_and_questions():
    exam=client.post("/api/exam/new").json()
    task=next(t for t in exam["tasks"] if t["task_number"]==6)
    r=client.post("/api/tutor",json={
        "task_id":task["id"],
        "attempts":[{"answer":"1","correct":False},{"answer":"2","correct":False}],
        "questions":["Почему нельзя просто сложить?"],
        "question":"Какой следующий шаг?"
    })
    assert r.status_code==200
    data=r.json()
    assert data["mistakes"]==2
    assert data["level"]==2
    assert data["hint"]
