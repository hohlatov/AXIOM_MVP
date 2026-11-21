"""OGE 15 practice: every stage has three levels, answers are exact, the checker accepts degrees and units."""
import re
from pathlib import Path

import pytest

from app.bank_practice import BankPractice
from app.power_root_math import parse
from app.skills import SkillsService
from app.triangle_lessons import for_card
from app.triangle_practice import BRANCHES, clean


@pytest.fixture(scope='module')
def bank():
    return BankPractice(SkillsService(Path(__file__).resolve().parents[1] / 'data' / 'kb'))


@pytest.fixture(scope='module')
def cards(bank):
    return [c for c in bank.cards.values() if 15 in c['oge_task_numbers']]


def test_every_stage_has_three_levels(cards):
    for stages in BRANCHES.values():
        for sid, _ in stages:
            assert {c['difficulty'] for c in cards if c['skill_id'] == sid} == {1, 2, 3}, sid


def test_wording_has_no_template_artifacts(cards):
    for card in cards:
        s = card['statement']
        for pattern in (r'  ', r' [,.]', r'\$\s*\$', r'\b1x', r'\+-', r'None', r'\*', r'sqrt\(', r'\{\}'):
            assert not re.search(pattern, s), (card['id'], s)


def test_answers_are_exact_and_checkable(bank, cards):
    for card in cards:
        value, _ = parse(card['answer'])
        assert not value.free_symbols, card['id']
        result = bank._grade_check(card['id'], card['answer'], '')
        assert result['assessment'] == 'correct', (card['id'], card['answer'])


@pytest.mark.parametrize('typed', ['114°', '114 °', '114 градусов', '114 град.', '114º'])
def test_checker_accepts_degree_sign(bank, cards, typed):
    card = next(c for c in cards if c['answer'] == '114')
    assert bank._grade_check(card['id'], typed, '')['assessment'] == 'correct'
    assert bank._grade_check(card['id'], typed.replace('114', '115'), '')['assessment'] == 'incorrect'


def test_checker_accepts_units_and_plain_sqrt(bank, cards):
    root = next(c for c in cards if c['answer'] == '10*sqrt(3)')
    for typed in ('10sqrt3', '10*sqrt(3)', '10 sqrt 3'):
        assert bank._grade_check(root['id'], typed, '')['assessment'] == 'correct', typed
    assert bank._grade_check(root['id'], '17,32', '')['assessment'] == 'incorrect'
    plain = next(c for c in cards if c['answer'] == '8')
    assert bank._grade_check(plain['id'], '8 см', '')['assessment'] == 'correct'
    assert clean(' 8 см. ') == '8' and clean('5 м') == '5'


def test_every_card_has_a_lesson(cards):
    for card in cards:
        assert for_card(card) and for_card(card)['steps'], card['id']


def test_catalogue_branches(bank):
    item = next(n for n in bank.catalogue()['numbers'] if n['number'] == 15)
    assert [b['id'] for b in item['branches']] == ['angles', 'right', 'segments', 'coordinates', 'similarity', 'area']
