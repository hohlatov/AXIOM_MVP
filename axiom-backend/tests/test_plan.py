"""План до экзамена «где лежат баллы» (app/api/v1/plan.py, growth-features R1)."""
from datetime import datetime, timedelta, timezone

from app.api.v1.forecast import Result
from app.api.v1.plan import SCALE_FROM, choose_focus

MONDAY = datetime(2026, 10, 12, 0, 0, tzinfo=timezone.utc)
PASSWORD = "testpassword123"


def results_for(number: int, right: int, total: int, at: datetime) -> list[Result]:
    return [Result(number=number, subtopic_id=None, score=1 if i < right else 0, max_score=1,
                   at=at + timedelta(minutes=i)) for i in range(total)]


def test_almost_mastered_numbers_come_first_and_targets_limit_part_two():
    before = MONDAY - timedelta(days=3)
    results = results_for(12, 3, 5, before) + results_for(15, 1, 5, before)   # №12 почти освоен, №15 — плохо
    focus = [n for n, _ in choose_focus(results, MONDAY, 100, target=4)]
    assert focus[0] == 12                                    # 0,6 × 1 балл — быстрее всех
    assert len(focus) == 3 and all(6 <= n <= 22 for n in focus)
    assert all(n <= 19 for n, _ in choose_focus([], MONDAY, 100, target=3))    # на «3» часть 2 не нужна


def test_plan_is_fixed_for_the_week():
    before = MONDAY - timedelta(days=2)
    results = results_for(9, 3, 5, before)
    first = choose_focus(results, MONDAY, 100, target=4)
    # за неделю ученик освоил №9 — план недели тот же, отметка «освоено» придёт из текущего состояния
    later = results + results_for(9, 5, 5, MONDAY + timedelta(days=2))
    assert choose_focus(later, MONDAY, 100, target=4) == first


def test_mastered_numbers_leave_the_plan_next_week():
    before = MONDAY - timedelta(days=2)
    mastered = []
    for n in range(6, 20):
        mastered += results_for(n, 5, 5, before)
    focus = [n for n, _ in choose_focus(mastered, MONDAY, 100, target=5)]
    assert focus and all(n >= 20 for n in focus)               # часть 1 освоена — план ведёт в часть 2


async def test_plan_endpoint(client):
    await client.post("/api/v1/auth/register", json={"email": "plan@school.ru", "password": PASSWORD, "grade": 9, "parental_consent": True})
    headers = {"Authorization": f"Bearer {(await client.post('/api/v1/auth/login', json={'email': 'plan@school.ru', 'password': PASSWORD})).json()['access_token']}"}
    plan = (await client.get("/api/v1/progress/plan", headers=headers)).json()
    assert plan["target_grade"] is None and plan["target_points"] is None and len(plan["focus"]) == 3
    assert plan["days_left"] > 0 and plan["scale_note"]
    await client.put("/api/v1/progress/goal", headers=headers, json={"target_grade": 4, "study_days": [0, 2, 4]})
    plan = (await client.get("/api/v1/progress/plan", headers=headers)).json()
    assert plan["target_grade"] == 4 and plan["target_points"] == SCALE_FROM[4] == 15
    assert all({"number", "title", "points", "state", "done"} <= f.keys() for f in plan["focus"])
