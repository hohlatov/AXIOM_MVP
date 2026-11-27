"""Шаги урока для занятия AXIOM (app/lesson_api.py): цель, карточка нужного навыка и уровня, разбор."""
from fastapi.testclient import TestClient

from app import adaptive_lesson as A
from app.lesson_api import topic_lesson
from app.main import app, bank_practice, lesson_catalog

client = TestClient(app)
NUMBERS = (9, 10, 11, 13, 14)   # номера, на которых идут занятия «Пути»


def post(path, body):
    return client.post(f"/api/practice/lesson/{path}", json=body)


def test_target_without_history_is_first_skill_of_the_path():
    for number in NUMBERS:
        data = post("target", {"number": number, "receipts": []}).json()
        assert data["skill_id"] and data["skill"] and data["lesson_id"], number
        assert data["repeated"] is False
        lesson = data["topic_lesson"]                                    # урок каталога, в который входит навык цели
        assert data["skill_id"] in {s["skill_id"] for s in lesson["stages"]}, number
        assert lesson["title"] and lesson["opening"]["question"] and lesson["intro"] and lesson["summary"], number


def test_every_path_skill_belongs_to_a_catalog_lesson():
    # цель урока — любой этап маршрута номера; для каждого есть урок с текстами, иначе занятие осталось бы без них
    for number in NUMBERS:
        _, _, path = A.route(bank_practice, number)
        for sid in path:
            lesson = topic_lesson(lesson_catalog, number, sid)
            assert lesson and lesson["id"].startswith(f"{number}-"), (number, sid)
    assert topic_lesson(None, 9, path[0]) is None and topic_lesson(lesson_catalog, 9, "нет-такого") is None


def test_card_matches_skill_and_level_and_is_checkable():
    goal = post("target", {"number": 9}).json()
    seen, task = [], None
    for level in (1, 2, 3):
        task = post("card", {"number": 9, "skill_id": goal["skill_id"], "level": level, "seen": seen}).json()["task"]
        assert task and task["context_token"] and task["id"] not in seen
        assert task["skill_id"] == goal["skill_id"]
        assert "answer" not in task and "solution" not in task        # эталон ученику не уходит
        seen.append(task["id"])
    right = str(bank_practice.cards[task["id"]]["answer"])
    check = client.post("/api/practice/bank/check", json={
        "task_id": task["id"], "answer": right, "context_token": task["context_token"]}).json()
    assert check["correct"] is True and check["receipt"]                # квитанция годится для следующей цели


def test_seen_cards_are_not_repeated_until_the_skill_runs_out():
    goal = post("target", {"number": 13}).json()
    seen = []
    for _ in range(6):
        task = post("card", {"number": 13, "skill_id": goal["skill_id"], "level": 1, "seen": seen}).json()["task"]
        if task is None:
            break
        assert task["id"] not in seen
        seen.append(task["id"])
    assert len(seen) >= 2


def test_base_adds_prerequisite_cards_for_a_skill_with_prerequisites():
    from app import adaptive_lesson as A
    for number in NUMBERS:
        _, _, path = A.route(bank_practice, number)
        for sid in path:
            prerequisites = set(bank_practice.policy.prerequisites_for(number, sid)) - {sid}
            if not prerequisites:
                continue
            ids = set()
            for _ in range(8):
                task = post("card", {"number": number, "skill_id": sid, "level": 1, "related": "base",
                                     "seen": sorted(ids)}).json()["task"]
                if task is None:
                    break
                assert task["skill_id"] in prerequisites | {sid}
                ids.add(task["id"])
            assert ids
            return
    raise AssertionError("ни у одного навыка нет предпосылок — проверь граф")


def test_explain_gives_theory_or_worked_example():
    for number in NUMBERS:
        goal = post("target", {"number": number}).json()
        data = post("explain", {"number": number, "skill_id": goal["skill_id"]}).json()
        assert data.get("theory") or data.get("worked"), number
        if data.get("worked"):
            assert data["worked"]["statement"] and data["worked"]["solution"]


def test_unknown_skill_and_number_are_rejected():
    assert post("card", {"number": 9, "skill_id": "no-such-skill", "level": 1}).status_code == 422
    assert post("target", {"number": 3}).status_code == 422


def test_routes_are_behind_the_service_token(monkeypatch):
    monkeypatch.setenv("AXIOM_SERVICE_TOKEN", "s3cret")
    assert post("target", {"number": 9}).status_code == 401
