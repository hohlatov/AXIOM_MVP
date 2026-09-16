"""Юнит-тесты чистых правил прогресса (app/core/progress.py) — без БД."""
from datetime import datetime, timedelta, timezone

from app.core import progress as rules
from app.core.answer_check import answers_match

NOW = datetime(2026, 9, 16, 12, 0, tzinfo=timezone.utc)


def test_level_curve():
    assert rules.level_for_xp(0).level == 1
    assert rules.level_for_xp(139).level == 1
    info = rules.level_for_xp(140)  # переход 1→2 стоит 100 + 40·1
    assert (info.level, info.xp_into_level, info.xp_for_next_level) == (2, 0, 180)
    assert rules.level_for_xp(140 + 180).level == 3
    assert rules.level_for_xp(-50).xp_total == 0


def test_skill_state_thresholds():
    assert rules.skill_state(None, 0, None, None) == rules.NOT_STARTED
    assert rules.skill_state(1.0, 2, NOW, NOW) == rules.INTRO          # мало попыток
    assert rules.skill_state(0.3, 10, NOW, NOW) == rules.INTRO         # низкое владение
    assert rules.skill_state(0.5, 10, NOW, NOW) == rules.PRACTICE
    assert rules.skill_state(0.9, 5, NOW, NOW) == rules.PRACTICE       # «Уверенно» требует ≥ 6 попыток
    assert rules.skill_state(0.9, 6, NOW, NOW) == rules.CONFIDENT


def test_mastered_requires_delayed_confirmation():
    first = NOW - timedelta(days=8)
    assert rules.skill_state(0.9, 8, first, NOW) == rules.MASTERED
    assert rules.skill_state(0.9, 8, NOW - timedelta(days=6), NOW) == rules.CONFIDENT
    assert rules.skill_state(0.6, 8, first, NOW) == rules.PRACTICE    # подтверждение не спасает низкое владение


def test_review_due_is_label_only_for_confident_topics():
    old = NOW - timedelta(days=22)
    assert rules.review_due(rules.CONFIDENT, old, NOW) is True
    assert rules.review_due(rules.MASTERED, old, NOW) is True
    assert rules.review_due(rules.PRACTICE, old, NOW) is False
    assert rules.review_due(rules.CONFIDENT, NOW - timedelta(days=20), NOW) is False


def test_active_seconds_caps_idle_gaps():
    stamps = [NOW, NOW + timedelta(minutes=1), NOW + timedelta(minutes=30), NOW + timedelta(minutes=31)]
    # 60 с + 180 с (пауза 29 мин урезана до 3 мин) + 60 с
    assert rules.active_seconds(stamps) == 300
    assert rules.active_seconds([NOW]) == 0
    assert rules.active_seconds(list(reversed(stamps))) == 300


def test_daily_multiplier():
    assert rules.daily_multiplier(59 * 60) == 1.0
    assert rules.daily_multiplier(60 * 60) == 0.5
    assert rules.daily_multiplier(90 * 60) == 0.0


def test_difficulty_multiplier():
    assert rules.difficulty_multiplier(rules.MASTERED, 0.9, 5) == 0.5
    assert rules.difficulty_multiplier(rules.PRACTICE, 0.2, 5) == 1.5   # ожидаемое 1.0 > 0.2 + 0.25
    assert rules.difficulty_multiplier(rules.PRACTICE, 0.5, 2) == 1.0
    assert rules.difficulty_multiplier(rules.NOT_STARTED, None, 5) == 1.0


def test_xp_for_answer():
    common = dict(k=1.0, daily=1.0)
    assert rules.xp_for_answer(is_correct=False, already_solved=False, first_attempt_on_task=True, **common) == (0, 0)
    assert rules.xp_for_answer(is_correct=True, already_solved=True, first_attempt_on_task=False, **common) == (0, 0)
    assert rules.xp_for_answer(is_correct=True, already_solved=False, first_attempt_on_task=True, **common) == (10, 5)
    assert rules.xp_for_answer(is_correct=True, already_solved=False, first_attempt_on_task=False, **common) == (10, 0)
    assert rules.xp_for_answer(is_correct=True, already_solved=False, first_attempt_on_task=True, k=0.5, daily=0.5) == (2, 2)
    assert rules.xp_for_answer(is_correct=True, already_solved=False, first_attempt_on_task=True, k=1.0, daily=0.0) == (0, 0)


def test_timezone_resolution_falls_back_to_moscow():
    assert rules.resolve_timezone("Asia/Vladivostok").key == "Asia/Vladivostok"
    assert rules.resolve_timezone("Not/AZone").key == rules.DEFAULT_TIMEZONE
    assert rules.resolve_timezone(None).key == rules.DEFAULT_TIMEZONE
    assert rules.is_valid_timezone("Europe/Samara") and not rules.is_valid_timezone("Mars/Olympus")


def test_fractions_equal_decimals():
    assert answers_match("1/2", "0.5")
    assert answers_match("0,5", "1/2")
    assert answers_match("-3/4", "-0.75")
    assert not answers_match("1/0", "0")
    assert not answers_match("1/3", "0.3")
