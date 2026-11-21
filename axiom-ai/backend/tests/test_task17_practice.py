"""OGE 17 practice: quadrilateral stages with three levels, consistent figures, exact checking and lessons."""
import json
import re
from pathlib import Path

import pytest

from app.bank_practice import BankPractice
from app.quadrilateral_practice import BRANCHES
from app.plane_common import dec
from app.plane_practice import ROUTE_FILES, lesson
from app.power_root_math import parse
from app.skills import SkillsService

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def bank():
    return BankPractice(SkillsService(ROOT / 'data' / 'kb'))


@pytest.fixture(scope='module')
def cards(bank):
    return [c for c in bank.cards.values() if 17 in c["oge_task_numbers"]]


def test_only_generated_cards_and_three_levels_per_stage(cards):
    assert all(c.get('geometry_number') == 17 for c in cards)
    for stages in BRANCHES.values():
        for sid, _ in stages:
            assert sorted(c['difficulty'] for c in cards if c['skill_id'] == sid) == [1] * 12 + [2] * 12 + [3] * 12, sid


def test_routes_match_generator():
    routes = json.loads((ROOT / 'data' / 'diagnostics' / ROUTE_FILES[17]).read_text())
    assert {k: v['learning_path'] for k, v in routes['branches'].items()} == {k: [s for s, _ in v] for k, v in BRANCHES.items()}
    stages = {s for v in BRANCHES.values() for s, _ in v}
    for sid, parents in routes['prerequisites'].items():
        assert sid in stages and set(parents) <= stages


def test_catalogue_branches(bank):
    item = next(n for n in bank.catalogue()['numbers'] if n['number'] == 17)
    assert [b['id'] for b in item['branches']] == ['parallelogram', 'rhombus', 'trapezoid']
    assert item['practice_revision'] == 'quadrilateral-path-v1'


def test_wording_has_no_template_artifacts(cards):
    for card in cards:
        s = card['statement']
        for pattern in (r'  ', r' [,.]', r'\$\s*\$', r'None', r'\*', r'sqrt\(', r'\{\}', r'\d\.\d', r'Найдите'):
            assert not re.search(pattern, s), (card['id'], pattern, s)


def test_answers_are_exact_terminating_and_checkable(bank, cards):
    for card in cards:
        value, _ = parse(card['answer'])
        assert value.is_rational and ',' not in dec(value) or re.fullmatch(r'\d+,\d+', dec(value)), card['id']
        assert bank._grade_check(card['id'], card['answer'], '')['assessment'] == 'correct', card['id']
        assert bank._grade_check(card['id'], dec(value), '')['assessment'] == 'correct', card['id']
    half = next(c for c in cards if c['answer'] == '15/2')
    for typed in ('7,5', '7.5', '7,5 см'):
        assert bank._grade_check(half['id'], typed, '')['assessment'] == 'correct', typed
    assert bank._grade_check(half['id'], '7', '')['assessment'] == 'incorrect'


def test_figures_reference_existing_points(cards):
    for card in cards:
        g = card['graph_spec']
        assert g['type'] == 'plane_figure' and g['circle'] is None and {'A', 'B', 'C', 'D'} <= set(g['points'])
        names = set(g['points'])
        used = {p for s in g['segments'] for p in s}
        for key in ('angles', 'right_angles'):
            used |= {m[k] for m in g[key] for k in ('vertex', 'from_', 'to')}
        used |= {m[k] for m in g['measures'] for k in ('from_', 'to')}
        assert used <= names, (card['id'], used - names)


def test_every_card_has_a_lesson_and_plan(cards):
    for card in cards:
        item = lesson(card)
        assert item and item['steps'] and item['id'] == card['skill_id'], card['id']
        assert len(card['geometry_plan']) == 3 and card['solution'].endswith(f'Ответ: {dec(parse(card["answer"])[0])}.')


def test_hints_follow_the_plan_without_a_model(bank, cards):
    from app.practice_coach import coach
    card = next(c for c in cards if c['geometry_family'] == 'par_bisector')
    authored = coach(bank.skills, card, '1', '', [card['skill_id']])
    assert authored['hint_source'] == 'authored' and 'равнобедренный треугольник ABK' in authored['hint']
    guided = coach(bank.skills, card, '1', 'P = 2 * 5', [card['skill_id']])
    assert guided['ai_used'] is False and 'равнобедренный треугольник ABK' in guided['hint']


def test_exam_plots_are_present(cards):
    text = ' '.join(c['statement'] for c in cards)
    for phrase in ('Биссектриса угла A параллелограмма', 'Высота BH параллелограмма', 'образует с его сторонами углы', 'острый угол между диагоналями',
                   'угол BDA равен', 'Диагональ трапеции делит её среднюю линию', 'образует с одним из оснований трапеции угол 150°',
                   'проведённая из вершины C, делит основание AD'):
        assert phrase in text, phrase
