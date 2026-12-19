"""Правила коинов, серии и заданий дня (app/core/game.py) — без базы."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core import game as G
from app.core import game_catalog as C

MSK = ZoneInfo("Europe/Moscow")
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def ans(key, minute=0, correct=True, **kw):
    return G.Answer(at=T0 + timedelta(minutes=minute), key=key, kind=kw.pop("kind", "other"), correct=correct, **kw)


def coins(*answers, finished=()):
    return sum(a.amount for a in G.replay(list(answers), list(finished), MSK).awards)


def test_coins_for_answers():
    assert coins(ans("a")) == 8                                        # 5 + 3 с первой попытки
    assert coins(ans("a", difficulty=3)) == 15
    assert coins(ans("a", kind="oge", number=9)) == 11
    assert coins(ans("a", correct=False), ans("a", 1)) == 5            # со второй попытки — без бонуса
    assert coins(ans("a", assisted=True)) == 3                         # с подсказкой — половина
    assert coins(ans("a"), ans("a", 1), ans("a", 99999)) == 8          # повтор решённой задачи ничего не даёт
    assert coins(ans("a", correct=False)) == 0


def test_partial_then_full_tops_up_to_the_full_reward():
    partial = ans("p", correct=False, partial=True, difficulty=2)
    assert coins(partial) == 4
    assert coins(partial, ans("p", 1, difficulty=2)) == 8


def test_part_two_pays_per_point_once():
    s = lambda m, score: ans("part2:x", m, kind="oge", number=21, score=score, correct=score > 0)  # noqa: E731
    h = G.replay([s(0, 0), s(1, 1), s(2, 1), s(3, 2), s(4, 2)], [], MSK)
    assert sum(a.amount for a in h.awards) == 30 and h.part2 == 1 and h.numbers == {21}
    assert len({a.ref for a in h.awards}) == len(h.awards)


def test_clean_run_breaks_on_mistake_and_fixed_counts():
    h = G.replay([ans("a"), ans("b", 1), ans("c", 2, correct=False), ans("c", 3), ans("d", 4)], [], MSK)
    d = h.days[date(2026, 12, 1)]
    assert (h.best_clean, d.clean_run, d.fixed, d.correct) == (2, 2, 1, 4)


def test_repeating_a_topic_counts_after_three_days():
    f = lambda i, days, mode="lesson": G.Finished(T0 + timedelta(days=days), str(i), mode, "Виета")  # noqa: E731
    h = G.replay([], [f(1, 0), f(2, 1), f(3, 4), f(4, 10, "review")], MSK)
    assert (h.lessons, h.reviews, [a.amount for a in h.awards]) == (3, 2, [40, 25, 25])


def test_day_border_follows_the_students_timezone():
    late = [G.Answer(datetime(2026, 12, 1, 21, 30, tzinfo=timezone.utc), "a", "other", True)]
    assert G.replay(late, [], MSK).active_days() == {date(2026, 12, 2)}
    assert G.replay(late, [], ZoneInfo("Europe/Kaliningrad")).active_days() == {date(2026, 12, 1)}


def test_streak_and_freezes():
    d = lambda n: date(2026, 12, n)  # noqa: E731
    active = {d(1), d(2), d(3), d(5)}
    assert G.current_streak(active, set(), d(5)) == 1 and G.current_streak(active, set(), d(6)) == 1
    assert G.current_streak(active, {d(4)}, d(5)) == 4 == G.best_streak(active, {d(4)})
    assert G.current_streak(active, set(), d(7)) == 0
    assert G.spend_freezes({d(1)}, set(), 1, d(3)) == [d(2)]
    assert G.spend_freezes({d(1)}, set(), 1, d(4)) == []               # двух дней одной заморозкой не закрыть
    assert G.spend_freezes({d(1)}, set(), 3, d(2)) == [] == G.spend_freezes(set(), set(), 3, d(9))


def test_quests_are_three_different_and_pay_bonus_when_all_done():
    sets = {tuple(G.quests_for(date(2026, 12, 1) + timedelta(days=i))) for i in range(60)}
    assert {q for s in sets for q in s} == set(C.QUESTS) and all(len(set(s)) == 3 for s in sets)
    everything = G.Day(**{f: 99 for f in G.Day.__dataclass_fields__})
    got = G.quest_awards(date(2026, 12, 1), everything, T0)
    assert len(got) == 4 and got[-1].kind == "quests_all" and G.quest_awards(date(2026, 12, 1), G.Day(), T0) == []


def test_catalogue_is_consistent():
    ids = {a.id for a in C.ACHIEVEMENTS}
    assert all(i.achievement in ids for i in C.ITEMS.values() if i.achievement)
    assert all(C.DEFAULT_LOOK[s] in {i.id for i in items} and C.ITEMS[C.DEFAULT_LOOK[s]].price == 0 for s, (_, items) in C.SLOTS.items())
    assert len(C.MYSTERY_POOL) == 7
