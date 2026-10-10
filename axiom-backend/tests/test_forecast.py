"""Прогноз баллов ОГЭ и готовность (app/api/v1/forecast.py, фаза 4): формулы Валентины на серверных попытках."""
from datetime import datetime, timedelta, timezone

from app.api.v1.forecast import MIN_SAMPLE, Result, build, mastered

NOW = datetime(2026, 10, 10, 12, tzinfo=timezone.utc)


def r(number, ok=True, days_ago=1, sub=None, score=None, max_score=1):
    return Result(number, sub, score if score is not None else int(ok), max_score, NOW - timedelta(days=days_ago, minutes=number))


def test_no_forecast_on_a_small_sample():
    out = build([r(9)] * (MIN_SAMPLE - 1), 116, NOW)
    assert out.forecast is None and out.sample == MIN_SAMPLE - 1


def test_forecast_is_31_times_the_share_of_points_in_30_days():
    results = [r(n, ok=n % 2 == 0) for n in range(6, 16)]              # 5 из 10 верно
    results += [r(9, ok=False, days_ago=40)] * 5                         # старше 30 дней — не в прогнозе
    out = build(results, 116, NOW)
    assert out.sample == 10 and out.forecast == round(31 * 5 / 10) and out.numbers_tried == 10


def test_part_two_counts_its_partial_score():
    results = [r(9)] * 9 + [r(22, score=1, max_score=2)]
    assert build(results, 116, NOW).forecast == round(31 * 10 / 11)


def test_mastered_needs_last_right_and_70_percent_of_last_five():
    assert mastered([r(9, ok=False), r(9), r(9), r(9), r(9)])            # 4 из 5, последний верный
    assert not mastered([r(9), r(9), r(9), r(9), r(9, ok=False)])        # последний неверный
    assert not mastered([r(9, ok=False), r(9, ok=False), r(9)])          # 1 из 3 < 70 %
    assert not mastered([])


def test_readiness_weights_numbers_and_subtopics():
    results = [r(9, sub="3.1.1")] * 3 + [r(10)] * 2 + [r(11, ok=False)]
    out = build(results, 100, NOW)
    assert out.mastered_numbers == 2 and out.mastered_subtopics == 1
    assert out.readiness == round(100 * (0.55 * 2 / 25 + 0.45 * 1 / 100))
    states = {n.number: n.state for n in out.numbers}
    assert states[9] == "mastered" and states[11] == "learning" and states[1] == "new" and len(states) == 25
