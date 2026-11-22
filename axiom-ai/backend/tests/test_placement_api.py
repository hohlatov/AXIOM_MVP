"""Входная диагностика для бэкенда AXIOM (app/placement_api.py): её шаги плюс ключ задания ОГЭ в нашем банке."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, placement
from app.placement import VERSION
from app.placement_api import bank_key

client = TestClient(app)
# банк «Вариантов ОГЭ» бэкенда AXIOM (есть, когда тесты идут из монорепозитория)
OUR_BANK = Path(__file__).resolve().parents[3] / "axiom-backend" / "app" / "content" / "oge_bank.json"


def walk(answer="", seed=5):
    answers, questions = [], []
    data = client.post("/api/placement/step", json={"answers": [], "seed": seed}).json()
    while not data["complete"]:
        q = data["question"]; questions.append(q)
        answers.append({"question_id": q["id"], "answer": answer})
        data = client.post("/api/placement/step", json={"answers": answers, "seed": seed, "version": VERSION}).json()
    return data, questions


def test_oge_questions_carry_bank_key_and_no_answer():
    data, questions = walk()
    assert data["result"]["checked_numbers"] == 14
    oge = [q for q in questions if q["kind"] == "oge"]
    assert oge and all(q["bank_key"].startswith(f"oge-{q['number']}-") for q in oge)
    assert all("bank_key" not in q for q in questions if q["kind"] == "probe")
    text = json.dumps(questions, ensure_ascii=False)
    assert '"answer"' not in text and '"solution"' not in text


def test_broken_history_is_rejected_with_422():
    first = client.post("/api/placement/step", json={"answers": [], "seed": 1}).json()
    r = client.post("/api/placement/step", json={"seed": 1, "version": VERSION,
                                                 "answers": [{"question_id": "чужое", "answer": "1"}]})
    assert first["question"] and r.status_code == 422


@pytest.mark.skipif(not OUR_BANK.exists(), reason="нет банка axiom-backend рядом")
def test_every_placement_task_is_in_our_bank():
    ours = {t["external_id"] for t in json.loads(OUR_BANK.read_text(encoding="utf-8"))["tasks"]}
    keys = {bank_key(placement.private[t["id"]]) for tasks in placement.oge.values() for t in tasks}
    missing = keys - ours
    assert not missing, f"{len(missing)} заданий диагностики нет в oge_bank.json — пересоберите: python -m scripts.export_oge"
