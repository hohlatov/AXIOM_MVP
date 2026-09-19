"""Юнит-тесты правил ритма недели (app/core/rhythm.py) — без БД."""
from datetime import date, timedelta

from app.core import rhythm as rules

MON = date(2026, 9, 7)  # понедельник


def weeks(*spec: tuple[int, int, bool]) -> list[rules.WeekInput]:
    """spec: (done, goal, paused) по неделям подряд, начиная с MON."""
    return [rules.WeekInput(monday=MON + timedelta(weeks=i), done=d, goal=g, paused=p) for i, (d, g, p) in enumerate(spec)]


def test_week_boundaries():
    assert rules.week_start(date(2026, 9, 13)) == MON          # воскресенье → понедельник той же недели
    assert rules.week_start(MON) == MON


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


def test_missed_week_breaks_streak_even_after_a_long_run():
    """Щитов больше нет: пропуск обрывает серию, лучшая сохраняется."""
    result = rules.replay_streak(weeks(*[(3, 3, False)] * 6, (0, 3, False)), None)
    assert result.current_streak == 0 and result.best_streak == 6
    assert result.streak_ended_last_week is True


def test_paused_week_is_neutral():
    result = rules.replay_streak(weeks((3, 3, False), (0, 3, True), (3, 3, False)), None)
    assert result.current_streak == 2


def test_met_week_during_pause_still_counts():
    result = rules.replay_streak(weeks((3, 3, True)), None)
    assert result.current_streak == 1


def test_week_paused_overlap():
    assert rules.week_paused([(MON + timedelta(days=6), MON + timedelta(days=10))], MON)
    assert not rules.week_paused([(MON + timedelta(days=7), MON + timedelta(days=10))], MON)


def test_pause_validation():
    today = date(2026, 9, 16)                       # среда
    assert rules.earliest_pause_start(today) == date(2026, 9, 14)
    assert rules.pause_is_valid(date(2026, 9, 14), date(2026, 9, 20), today) is None
    assert rules.pause_is_valid(date(2026, 9, 20), date(2026, 9, 19), today)      # конец раньше начала
    assert rules.pause_is_valid(date(2026, 9, 13), date(2026, 9, 14), today)      # прошлая неделя
    assert rules.pause_is_valid(date(2026, 9, 14), date(2026, 9, 28), today)      # 15 дней
