"""Юнит-тесты правил пути и занятия (app/core/path.py, app/core/lesson.py) — без БД."""
from datetime import datetime, timedelta, timezone

from app.core import lesson as L
from app.core import path as P

NOW = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)


def states(**facts):
    return {s.topic: s for s in P.step_states(P.MATH_PATH, facts, NOW)}


def test_new_student_sees_prereqs_locked():
    s = states()
    assert s["Проценты"].status == P.AVAILABLE
    assert s["Уравнения"].status == P.AVAILABLE
    assert s["Неравенства"].status == P.LOCKED and s["Неравенства"].missing_prereqs == ("Уравнения",)
    assert s["Вероятность"].status == P.LOCKED and "Проценты" in s["Вероятность"].reason
    assert P.recommended_topic(list(s.values())) == "Проценты"


def test_passing_a_topic_unlocks_dependents():
    s = states(Уравнения=P.TopicFacts(confirmations=1, last_confirmed_at=NOW - timedelta(days=1)))
    assert s["Уравнения"].status == P.MASTERED
    assert s["Неравенства"].status == P.AVAILABLE


def test_review_is_due_after_7_days_then_after_21():
    first = states(Проценты=P.TopicFacts(confirmations=1, last_confirmed_at=NOW - timedelta(days=7)))
    assert first["Проценты"].status == P.REVIEW_DUE
    confirmed = states(Проценты=P.TopicFacts(confirmations=2, last_confirmed_at=NOW - timedelta(days=10)))
    assert confirmed["Проценты"].status == P.MASTERED
    later = states(Проценты=P.TopicFacts(confirmations=2, last_confirmed_at=NOW - timedelta(days=21)))
    assert later["Проценты"].status == P.REVIEW_DUE


def test_active_lesson_wins_and_is_recommended_first():
    s = states(Прогрессии=P.TopicFacts(active_lesson=True),
               Проценты=P.TopicFacts(confirmations=1, last_confirmed_at=NOW - timedelta(days=30)))
    assert s["Прогрессии"].status == P.IN_PROGRESS
    assert P.recommended_topic(list(s.values())) == "Прогрессии"


def test_recommended_prefers_placement_gaps():
    s = states(Проценты=P.TopicFacts(placement_score=2), Уравнения=P.TopicFacts(placement_score=0))
    assert s["Проценты"].placement == "strong" and s["Уравнения"].placement == "weak"
    assert P.recommended_topic(list(s.values())) == "Уравнения"


def test_everything_mastered_means_nothing_recommended():
    all_passed = {st.topic: P.TopicFacts(confirmations=1, last_confirmed_at=NOW) for st in P.MATH_PATH}
    assert P.recommended_topic(P.step_states(P.MATH_PATH, all_passed, NOW)) is None


def test_placement_summary():
    strong, growth, comment = P.placement_summary({"Проценты": 2, "Уравнения": 0, "Функции": 1}, P.MATH_PATH)
    assert strong == ["Проценты"]
    assert growth == ["Уравнения", "Функции"]
    assert "Уравнения" in comment
    assert P.placement_running_comment(4, 5).startswith("Пока держишь")
    assert P.placement_running_comment(1, 5).startswith("Сложные")


def test_branch_by_check_result():
    assert L.branch_for(0, 4) == L.ZERO and L.branch_for(1, 4) == L.ZERO
    assert L.branch_for(2, 4) == L.GAP and L.branch_for(3, 4) == L.GAP
    assert L.branch_for(4, 4) == L.STRONG
    assert L.training_start_difficulty(L.ZERO) == 1 and L.training_start_difficulty(L.GAP) == 2


def test_adaptive_difficulty():
    a = L.Adapt(2, 0, 0)
    for _ in range(3):
        a = L.adapt(a.difficulty, a.streak_ok, a.streak_bad, True)
    assert a.difficulty == 3                     # три верных подряд — сложнее
    a = L.adapt(3, 0, 1, False)
    assert a.difficulty == 2 and a.streak_bad == 2  # две ошибки подряд — проще
    assert L.adapt(1, 0, 1, False).difficulty == 1  # ниже первого уровня не опускаемся
    assert L.is_stuck(3) and not L.is_stuck(2)


def test_control_and_review_thresholds():
    assert L.control_passed(2) and not L.control_passed(1)
    assert L.review_passed(4) and not L.review_passed(3)
