"""Юнит-тесты правил ритма недели (app/core/rhythm.py) — без БД."""
from datetime import date, datetime, timedelta

from app.core import rhythm as rules

MON = date(2026, 9, 7)  # понедельник


def weeks(*spec: tuple[int, int, bool]) -> list[rules.WeekInput]:
    """spec: (done, goal, paused) по неделям подряд, начиная с MON."""
    return [rules.WeekInput(monday=MON + timedelta(weeks=i), done=d, goal=g, paused=p) for i, (d, g, p) in enumerate(spec)]


def test_week_and_quarter_boundaries():
    assert rules.week_start(date(2026, 9, 13)) == MON          # воскресенье → понедельник той же недели
    assert rules.week_start(MON) == MON
    assert rules.quarter_start(date(2026, 11, 20)) == date(2026, 10, 1)
    assert rules.quarter_start(date(2026, 1, 1)) == date(2026, 1, 1)


def test_goal_history_applies_by_week():
    changes = [(MON, 2), (MON + timedelta(weeks=2), 4)]
    assert rules.goal_for_week([], MON) == rules.DEFAULT_GOAL
    assert rules.goal_for_week(changes, MON - timedelta(weeks=1)) == rules.DEFAULT_GOAL
    assert rules.goal_for_week(changes, MON + timedelta(weeks=1)) == 2
    assert rules.goal_for_week(changes, MON + timedelta(weeks=3)) == 4


def test_is_counted():
    assert rules.is_counted(20 * 60, False)
    assert rules.is_counted(8 * 60, True)
    assert not rules.is_counted(19 * 60, False)
    assert not rules.is_counted(60, True)  # весь план «пройден» за минуту — не засчитываем


def test_streak_grows_and_current_week_counts_only_when_met():
    closed = weeks((3, 3, False), (4, 3, False))
    assert rules.replay_streak(closed, rules.WeekInput(MON + timedelta(weeks=2), 1, 3, False)).current_streak == 2
    result = rules.replay_streak(closed, rules.WeekInput(MON + timedelta(weeks=2), 3, 3, False))
    assert (result.current_streak, result.best_streak, result.last_week_met) == (3, 3, True)


def test_missed_week_without_shield_ends_streak_but_keeps_best():
    result = rules.replay_streak(weeks((3, 3, False), (3, 3, False), (1, 3, False)), None)
    assert result.current_streak == 0
    assert result.best_streak == 2
    assert result.streak_ended_last_week is True and result.last_week_met is False


def test_shield_earned_every_four_weeks_and_spent_automatically():
    history = weeks(*[(3, 3, False)] * 4, (0, 3, False))
    result = rules.replay_streak(history, None)
    assert result.current_streak == 4           # щит сохранил серию
    assert result.shields == 0
    assert result.shield_used_last_week is True and result.streak_ended_last_week is False


def test_shields_cap_at_two():
    result = rules.replay_streak(weeks(*[(3, 3, False)] * 12), None)
    assert result.shields == rules.MAX_SHIELDS


def test_paused_week_is_neutral():
    result = rules.replay_streak(weeks((3, 3, False), (0, 3, True), (3, 3, False)), None)
    assert result.current_streak == 2
    assert result.shields == 0  # пауза не тратит щит


def test_met_week_during_pause_still_counts():
    result = rules.replay_streak(weeks((3, 3, True)), None)
    assert result.current_streak == 1


def test_pause_days_in_quarter_clips_to_quarter():
    q3 = date(2026, 7, 1)
    pauses = [(date(2026, 9, 25), date(2026, 10, 5)), (date(2026, 8, 1), date(2026, 8, 3))]
    assert rules.pause_days_in_quarter(pauses, q3) == 6 + 3
    assert rules.pause_days_in_quarter(pauses, date(2026, 10, 1)) == 5


def test_week_paused_overlap():
    assert rules.week_paused([(MON + timedelta(days=6), MON + timedelta(days=10))], MON)
    assert not rules.week_paused([(MON + timedelta(days=7), MON + timedelta(days=10))], MON)


def test_retro_pause_window_is_48_hours_after_week_end():
    tuesday_morning = datetime(2026, 9, 15, 9, 0)   # 33 часа после конца недели
    assert rules.pause_bounds(tuesday_morning) == MON
    wednesday = datetime(2026, 9, 16, 1, 0)        # 49 часов
    assert rules.pause_bounds(wednesday) == date(2026, 9, 14)
