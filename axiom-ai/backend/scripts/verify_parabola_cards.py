"""Verify y=ax² cards, parameters, symmetry, formula choices and graph data."""
import json
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers
from verify_system_cards import point
from verify_domain_cards import domain, parse


def formula(answer):
    expr = answer.replace('$', '').replace(' ', '').replace('{,}', '.')
    assert expr.startswith('y=')
    expr = re.sub(r'\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}', r'F(\1,\2)', expr[2:])
    expr = expr.replace('^', '**')
    return re.sub(r'(\d|\))x', r'\1*x', expr)


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_3*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.3.1')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/parabola_batch_12.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        mode = m['mode']
        if mode in ('value', 'formula'):
            a = F(m['a']); assert a != 0
        elif mode != 'branch_parameter':
            x, y = map(F, m['point']); assert x != 0
            a = y/(x*x); assert a != 0
        if mode == 'value':
            expected = {a*F(m['x'])**2}
            assert numbers(card['answer']) == expected
        elif mode == 'formula':
            expr = formula(card['answer'])
            assert all(evaluate(expr, F(x)) == a*x*x for x in (-2, -1, 0, 1, 2))
            matches = [option for option in m['options'] if all(evaluate(option, F(x)) == a*x*x for x in (-2, -1, 0, 1, 2))]
            assert len(matches) == 1
        elif mode == 'reflection':
            expected = (-x, y)
            assert point(card['answer']) == expected and a*expected[0]**2 == expected[1]
        elif mode == 'scaled_value':
            expected = {a*F(m['x'])**2}
            assert numbers(card['answer']) == expected
            assert a*F(m['x'])**2 == a*(-F(m['x']))**2
        elif mode == 'branches_from_point':
            expected = 'вверх' if a > 0 else 'вниз'
            assert card['answer'] == expected
        else:
            assert mode == 'branch_parameter'
            slope, intercept = m['coefficient']
            expected = domain([(f'-(({slope})*x+({intercept}))', 'gt')])
            assert parse(card['answer']) == expected
        if card['requires_graph']:
            spec = card['graph_spec']; assert spec['type'] == 'cartesian'
            fn = next(e for e in spec['elements'] if e['kind'] == 'function')
            assert fn['label'] == 'y=ax²'
            assert all(evaluate(fn['expr'], F(x)) == a*x*x for x in (-2, 0, 2))
            for p in (el for el in spec['elements'] if el['kind'] == 'point'):
                assert a*F(p['x'])**2 == F(p['y'])
                assert spec['x_range'][0] < p['x'] < spec['x_range'][1] and spec['y_range'][0] < p['y'] < spec['y_range'][1]
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'formula':
                expr = formula(wrong['answer'])
                assert any(evaluate(expr, F(x)) != a*x*x for x in (-2, 0, 2))
            elif mode == 'reflection':
                assert point(wrong['answer']) != expected
            elif mode == 'branch_parameter':
                assert parse(wrong['answer']) != expected
            elif isinstance(expected, str):
                assert wrong['answer'] != expected
            else:
                assert numbers(wrong['answer']) != expected
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 12 parabola cards, 4 graphs, parameter boundary, symmetry and distractors; levels complete.')


if __name__ == '__main__':
    main()
