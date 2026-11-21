"""OGE 19 practice: statement cards are consistent with the library, levels follow the exam formats, the checker is format-tolerant."""
import json
import re
from pathlib import Path

import pytest

from app.bank_practice import BankPractice
from app.plane_practice import ROUTE_FILES, lesson
from app.skills import SkillsService
from app.statements_practice import BRANCHES, LIBRARY, check

ROOT = Path(__file__).resolve().parents[1]
TRUTH = {s[0]: s[1] for lib in LIBRARY.values() for s in lib}
TEXT = {s[0]: s[2] for lib in LIBRARY.values() for s in lib}


@pytest.fixture(scope='module')
def bank():
    return BankPractice(SkillsService(ROOT / 'data' / 'kb'))


@pytest.fixture(scope='module')
def cards(bank):
    return [c for c in bank.cards.values() if 19 in c['oge_task_numbers']]


def test_library_is_unique_and_balanced():
    keys = [s[0] for lib in LIBRARY.values() for s in lib]
    assert len(keys) == len(set(keys)) == 100
    for lib in LIBRARY.values():
        assert sum(s[1] for s in lib) >= 10 and sum(not s[1] for s in lib) >= 9
        assert all(s[2].endswith('.') and s[3] and s[4] for s in lib)


def test_levels_and_answers_match_the_library(cards):
    for stages in BRANCHES.values():
        for sid, _ in stages:
            assert sorted(c['difficulty'] for c in cards if c['skill_id'] == sid) == [1] * 12 + [2] * 12 + [3] * 12, sid
    for card in cards:
        keys = card['geometry_spec']['statements']; truths = [TRUTH[k] for k in keys]
        listed = re.findall(r'^(\d)\) (.+)$', card['statement'], re.M)
        assert [t for _, t in listed] == [TEXT[k] for k in keys] and [n for n, _ in listed] == ['1', '2', '3']
        if card['difficulty'] == 1: assert sum(truths) == 1 and card['answer'] == str(truths.index(True) + 1)
        elif card['difficulty'] == 2: assert sum(truths) == 2 and card['answer'] == str(truths.index(False) + 1)
        else: assert any(truths) and card['answer'] == ''.join(str(n) for n, t in enumerate(truths, 1) if t)
        assert card['solution'].endswith(f"Ответ: {card['answer']}.")


def test_no_repeated_triples_or_concepts(cards):
    seen = set()
    for card in cards:
        key = (card['skill_id'], card['difficulty'], frozenset(card['geometry_spec']['statements']))
        assert key not in seen; seen.add(key)
        concepts = [s[4] for lib in LIBRARY.values() for s in lib if s[0] in card['geometry_spec']['statements']]
        assert len(concepts) == len(set(concepts)), card['id']


def test_exam_answers_are_spread(cards):
    answers = {c['answer'] for c in cards if c['difficulty'] == 3}
    assert {'1', '2', '3', '12', '13', '23', '123'} <= answers


def test_checker_is_tolerant_to_format_but_strict_on_content(cards):
    card = next(c for c in cards if c['difficulty'] == 3 and c['answer'] == '13')
    assert check(card, '13')['verdict'] == 'Верно!'
    for typed in ('31', '1 3', '1,3', '1, 3'):
        r = check(card, typed); assert r['assessment'] == 'correct' and 'по возрастанию' in r['verdict'], typed
    for typed in ('1', '123', '3', '113', '14', '', 'да'):
        assert check(card, typed)['assessment'] == 'incorrect', typed
    single = next(c for c in cards if c['difficulty'] == 1)
    assert check(single, single['answer'] + ')')['assessment'] == 'correct'
    assert check(single, '123')['assessment'] == 'incorrect'


def test_routes_catalogue_and_lessons(bank, cards):
    routes = json.loads((ROOT / 'data' / 'diagnostics' / ROUTE_FILES[19]).read_text())
    assert {k: v['learning_path'] for k, v in routes['branches'].items()} == {k: [s for s, _ in v] for k, v in BRANCHES.items()}
    item = next(n for n in bank.catalogue()['numbers'] if n['number'] == 19)
    assert [b['id'] for b in item['branches']] == ['basic', 'figures', 'exam'] and item['practice_revision'] == 'statements-path-v1'
    for card in cards:
        assert lesson(card)['steps'] and card['graph_spec'] is None


def test_hints_do_not_reveal_verdicts(bank, cards):
    from app.practice_coach import coach
    for card in cards[::17]:
        hint = coach(bank.skills, card, '1', '', [card['skill_id']])['hint']
        assert 'Неверно' not in hint and 'Верно:' not in hint and 'Ответ' not in hint, card['id']
