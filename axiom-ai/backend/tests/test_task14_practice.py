"""OGE 14 practice: exam-style word problems, clean wording, lessons and exact numeric checking."""
import re
from pathlib import Path

import pytest

from app.bank_practice import BankPractice
from app.practice_math import number
from app.progression_lessons import for_card
from app.progression_practice import STAGES, dec, plural
from app.skills import SkillsService


@pytest.fixture(scope='module')
def bank():
    return BankPractice(SkillsService(Path(__file__).resolve().parents[1] / 'data' / 'kb'))


@pytest.fixture(scope='module')
def cards(bank):
    return [c for c in bank.cards.values() if 14 in c['oge_task_numbers']]


def test_every_stage_has_three_levels(cards):
    for sid, _ in STAGES:
        assert {c['difficulty'] for c in cards if c['skill_id'] == sid} == {1, 2, 3}, sid


def test_exam_plots_are_present(cards):
    families = {c['progression_family'] for c in cards}
    # амфитеатр по двум рядам, торможение, путь поезда, охлаждение, рост колонии, распад изотопа, отскок мяча
    assert {'two_rows', 'braking', 'train', 'cooling', 'growth', 'decay', 'threshold', 'seats', 'seats_total'} <= families
    statements = ' '.join(c['statement'] for c in cards)
    for phrase in ('В амфитеатре', 'Поезд начал движение', 'Водитель автомобиля начал торможение', 'радиоактивного изотопа',
                   'чашку Петри', 'Каучуковый мячик', 'эпидемии'):
        assert phrase in statements, phrase


def test_wording_has_no_template_artifacts(cards):
    for card in cards:
        s = card['statement']
        for pattern in (r'Прибавка', r'с номером \d', r'\d\s*г\.', r'q=1\$', r'\\le[a-zA-Z]', r'(?<![\d,])-\d+ °C'):
            assert not re.search(pattern, s), (card['id'], s)


def test_answers_are_exact_and_checkable(bank, cards):
    for card in cards:
        assert number(card['answer']) is not None
        result = bank._grade_check(card['id'], card['answer'], '')
        assert result['assessment'] == 'correct', (card['id'], card['answer'])
    train = next(c for c in cards if c['progression_family'] == 'train')
    comma = train['answer']
    assert bank._grade_check(train['id'], comma.replace(',', '.'), '')['assessment'] == 'correct'


def test_every_card_has_a_lesson(cards):
    for card in cards:
        assert for_card(card) and for_card(card)['steps'], card['id']


def test_helpers():
    assert dec('63/10') == '6,3' and dec(-50) == '-50' and dec('1/3') == '1/3'
    assert [plural(n, 'ряд', 'ряда', 'рядов') for n in (1, 2, 5, 11, 21, 22, 25)] == ['ряд', 'ряда', 'рядов', 'рядов', 'ряд', 'ряда', 'рядов']


def test_catalogue_branches(bank):
    item = next(n for n in bank.catalogue()['numbers'] if n['number'] == 14)
    assert [b['id'] for b in item['branches']] == ['arithmetic', 'geometric']
