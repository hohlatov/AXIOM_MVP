"""OGE 13 practice: clean statements, exam-style picture choice and tolerant exact checking."""
import re
from pathlib import Path

import pytest
import sympy as sp

from app.bank_practice import BankPractice
from app.inequality_lessons import for_card
from app.inequality_math import check, parse_set
from app.inequality_practice import BRANCHES
from app.skills import SkillsService


@pytest.fixture(scope='module')
def bank():
    return BankPractice(SkillsService(Path(__file__).resolve().parents[1] / 'data' / 'kb'))


@pytest.fixture(scope='module')
def cards(bank):
    return [c for c in bank.cards.values() if 13 in c['oge_task_numbers']]


def test_every_stage_has_cards_on_three_levels(cards):
    stages = {sid for path in BRANCHES.values() for sid, _ in path}
    for sid in stages:
        levels = {c['difficulty'] for c in cards if c['skill_id'] == sid}
        assert levels == {1, 2, 3}, sid


def test_statements_have_no_template_artifacts(cards):
    for card in cards:
        for pattern in (r'\(x-\(', r'(?<![\d])0x', r'\+\(', r'\\frac\{-', r'(?<![\d.])1x', r'\\(?:le|ge|lt|gt|cdot)[a-zA-Z]'):
            assert not re.search(pattern, card['statement']), (card['id'], card['statement'])


def test_picture_choice_has_exactly_one_matching_figure(cards):
    picks = [c for c in cards if c['inequality_kind'] == 'pick']
    assert len(picks) == 3 * 3 * 12
    for card in picks:
        assert len(card['option_graphs']) == 4 and card['answer'] in '1234'
        sets = []
        for g in card['option_graphs']:
            lo, hi = g['x_range']
            points = {p['x']: p['filled'] for p in g['points']}
            pieces = []
            for s in g['shading']:
                a, z = s['from'], s['to']
                left = -sp.oo if a == lo and a not in points else sp.nsimplify(a)
                right = sp.oo if z == hi and z not in points else sp.nsimplify(z)
                pieces.append(sp.Interval(left, right, left_open=left == -sp.oo or not points.get(a, False),
                                          right_open=right == sp.oo or not points.get(z, False)))
            sets.append(sp.Union(*pieces))
        assert len(set(map(str, sets))) == 4, card['id']
        # all four figures share one scale, as on the exam
        assert len({tuple(g['x_range']) for g in card['option_graphs']}) == 1, card['id']


def test_checker_accepts_own_answers_and_pupil_notation(cards):
    for card in cards:
        assert check(card, card['answer'], '')['assessment'] == 'correct', card['id']
    assert parse_set('-3≤x≤4') == parse_set('[-3; 4]')
    assert parse_set('-3<x<=4') == parse_set('(-3; 4]')
    assert parse_set('(-oo;4)') == parse_set('(-∞; 4)')
    assert parse_set('x<-4 или x>8') == parse_set('(-∞; -4) ∪ (8; +∞)')
    pick = {'inequality_kind': 'pick', 'answer': '3'}
    for answer, ok in [('3', True), ('3)', True), ('рисунок 3', True), ('№3', True), ('2', False), ('33', False)]:
        assert (check(pick, answer)['assessment'] == 'correct') is ok, answer


def test_every_stage_has_a_lesson(cards):
    for sid in {c['skill_id'] for c in cards}:
        card = next(c for c in cards if c['skill_id'] == sid)
        assert for_card(card)['steps'], sid


def test_catalogue_and_public_task_expose_pictures(bank):
    item = next(n for n in bank.catalogue()['numbers'] if n['number'] == 13)
    assert [b['id'] for b in item['branches']] == ['linear', 'quadratic', 'systems']
    task = bank.next(13, 2, [], [], False, None, 'linear', '4.2.1.pick')
    assert len(task['option_graphs']) == 4 and 'укажи номер рисунка' in task['statement']
