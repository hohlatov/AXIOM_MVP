"""Отчёт по метрикам пилота: на этих цифрах команда принимает решения и выступает на защите — ошибка в формуле
незаметна глазом, поэтому каждый расчёт проверен на сценарии с заранее известным ответом."""
import json
from datetime import datetime, timedelta, timezone

from app import metrics_report as M
from app.metrics_report import Attempt, MistakeRow, Session, Student

NOW = datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc)   # понедельник
DAY = timedelta(days=1)


def student(uid, days_ago, **kw):
    return Student(uid, NOW - days_ago * DAY, **kw)


def attempts(uid, at, n=1, ok=True, kb=False):
    return [Attempt(uid, at + timedelta(minutes=i), ok, kb) for i in range(n)]


def lesson(uid, finished_at, outcome, mode="lesson"):
    return Session(uid, mode, finished_at - timedelta(minutes=20), finished_at, outcome, True)


def test_test_accounts_are_excluded():
    for email in ("e2e_smoke_abc@example.com", "demo_masha@example.com", "probe_x1@example.com", "someone@example.org"):
        assert M.is_test_email(email), email
    assert M.is_test_email("qa@test.ru")
    for email in ("ivan.petrov@mail.ru", "student@yandex.ru", None):
        assert not M.is_test_email(email), email
    assert M.is_test_email("valeria@mail.ru", extra=(r"^valeria@",))  # аккаунты команды — через --exclude


def test_funnel_counts_each_step_against_the_whole_cohort():
    a, b, c = student("a", 10, goal_set=True), student("b", 10, goal_set=True), student("c", 10)
    sessions = [
        Session("a", "placement", NOW - 10 * DAY, NOW - 10 * DAY, None, True),
        Session("b", "placement", NOW - 10 * DAY, NOW - 3 * DAY, None, False),   # бросил, закрыта по сроку
        lesson("a", NOW - 9 * DAY, "passed"),
        lesson("a", NOW - 2 * DAY, "review_ok", mode="review"),
        lesson("b", NOW - 9 * DAY, "abandoned"),
    ]
    r = M.build_report([a, b, c], attempts("a", NOW - 3 * DAY), sessions, [], NOW)
    funnel = {name: (x.num, x.den) for name, x in r.funnel}
    assert funnel["Зарегистрировались"] == (3, 3)
    assert funnel["Задали цель"] == (2, 3)
    assert funnel["Прошли диагностику"] == (1, 3)
    assert funnel["Начали первое занятие"] == (2, 3)
    assert funnel["Завершили занятие"] == (1, 3)          # брошенное занятие не считается завершённым
    assert funnel["Освоили тему (контроль сдан)"] == (1, 3)
    assert funnel["Прошли повторение"] == (1, 3)
    assert funnel["Вернулись на второй неделе"] == (1, 3)  # попытка на 7-й день после регистрации


def test_activation_needs_a_finished_lesson_within_48_hours():
    fast, slow, quit_ = student("fast", 5), student("slow", 5), student("quit", 5)
    sessions = [
        lesson("fast", fast.created_at + timedelta(hours=47), "control_failed"),  # итог есть, даже если контроль не сдан
        lesson("slow", slow.created_at + timedelta(hours=49), "passed"),           # опоздал
        lesson("quit", quit_.created_at + timedelta(hours=1), "partial"),          # бросил посередине
    ]
    r = M.build_report([fast, slow, quit_], [], sessions, [], NOW)
    assert (r.activation.num, r.activation.den) == (1, 3)


def test_retention_counts_only_students_whose_day_has_come():
    old = student("old", 10)       # D1 и D7 уже можно считать
    new = student("new", 0)        # зарегистрировался сегодня: в знаменатель не попадает
    week = student("week", 3)      # D1 можно, D7 ещё рано
    data = attempts("old", old.created_at + DAY) + attempts("old", old.created_at + 7 * DAY) + attempts("week", week.created_at + 2 * DAY)
    r = M.build_report([old, new, week], data, [], [], NOW)
    assert (r.d1.num, r.d1.den) == (1, 2)   # old вернулся на день 1, week — только на день 2
    assert (r.d7.num, r.d7.den) == (1, 1)


def test_days_follow_the_students_timezone():
    # Регистрация в 23:30 по Москве (20:30 UTC), попытка в 00:30 по Москве — это уже следующий день, то есть D1.
    s = Student("tz", datetime(2026, 10, 10, 20, 30, tzinfo=timezone.utc), tz="Europe/Moscow")
    r = M.build_report([s], attempts("tz", datetime(2026, 10, 10, 21, 30, tzinfo=timezone.utc)), [], [], NOW)
    assert r.d1.num == 1


def test_waps10_uses_calendar_weeks_and_the_threshold():
    a, b = student("a", 20), student("b", 20)
    monday = datetime(2026, 10, 12, 9, 0, tzinfo=timezone.utc)
    data = attempts("a", monday, n=10) + attempts("b", monday, n=9) + attempts("b", monday + 7 * DAY, n=10)
    r = M.build_report([a, b], data, [], [], NOW)
    assert r.waps10 == [("2026-10-12", 1, 2), ("2026-10-19", 1, 1)]


def test_learning_ratios():
    s = student("a", 10)
    sessions = [
        lesson("a", NOW - 9 * DAY, "passed"), lesson("a", NOW - 8 * DAY, "control_failed"),
        lesson("a", NOW - 7 * DAY, "stuck"), lesson("a", NOW - 6 * DAY, "abandoned"),
        lesson("a", NOW - 1 * DAY, "review_ok", mode="review"), lesson("a", NOW - 1 * DAY, "review_weak", mode="review"),
    ]
    mistakes = [MistakeRow("a", "fixed", "sign"), MistakeRow("a", "open", None), MistakeRow("a", "open", "order")]
    data = attempts("a", NOW - 9 * DAY, n=4, ok=False, kb=True) + attempts("a", NOW - 9 * DAY, n=3, ok=False)
    r = M.build_report([s], data, sessions, mistakes, NOW)
    assert (r.lessons_finished.num, r.lessons_finished.den) == (3, 4)
    assert (r.control_passed.num, r.control_passed.den) == (1, 2)   # «застрял» в контроль не попадает
    assert (r.reviews_passed.num, r.reviews_passed.den) == (1, 2)
    assert (r.mistakes_fixed.num, r.mistakes_fixed.den) == (1, 3)
    assert (r.kb_errors_recognized.num, r.kb_errors_recognized.den) == (2, 4)  # знаменатель — только задания базы знаний


def test_channels_group_by_first_utm():
    tg = [student(f"t{i}", 5, utm_source="tg") for i in range(2)]
    none = [student("n", 5)]
    sessions = [lesson("t0", tg[0].created_at + DAY, "passed")]
    r = M.build_report(tg + none, [], sessions, [], NOW)
    assert [(src, k, x.num, x.den) for src, k, x in r.channels] == [("tg", 2, 1, 2), ("без метки", 1, 0, 1)]


def test_empty_cohort_renders_without_division_by_zero():
    r = M.build_report([], [], [], [], NOW)
    assert "Учеников пока нет" in M.render_markdown(r)
    assert json.loads(M.to_json(r))["activation"] == {"num": 0, "den": 0, "pct": None}


def test_markdown_always_shows_numerator_and_denominator():
    s = student("a", 10, goal_set=True)
    text = M.render_markdown(M.build_report([s], [], [], [], NOW))
    assert "| Задали цель | 1 из 1 (100.0%) |" in text


async def test_load_reads_real_rows_and_skips_test_accounts(client):
    """Сквозная проверка загрузчика: ученик проходит занятие через API, отчёт его видит, а e2e-аккаунт — нет."""
    for email in ("real.student@mail.ru", "e2e_x@example.com"):
        await client.post("/api/v1/auth/register", json={"email": email, "password": "testpassword123", "grade": 9, "parental_consent": True})
    login = await client.post("/api/v1/auth/login", json={"email": "real.student@mail.ru", "password": "testpassword123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    await client.put("/api/v1/progress/goal", json={"target_grade": 4, "rhythm_goal": 3, "study_days": []}, headers=headers)
    task = (await client.get("/api/v1/trainer/next-task?subject=math", headers=headers)).json()
    await client.post("/api/v1/trainer/submit", json={"task_id": task["id"], "answer": "-99999"}, headers=headers)

    students, attempts_, sessions, mistakes = await M.load(None)
    assert len(students) == 1 and students[0].goal_set
    assert len(attempts_) == 1 and not attempts_[0].is_correct
    r = M.build_report(students, attempts_, sessions, mistakes, datetime.now(timezone.utc))
    assert r.students == 1
