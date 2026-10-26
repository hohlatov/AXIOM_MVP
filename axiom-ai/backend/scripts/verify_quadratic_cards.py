"""Verify general quadratic cards, complete root sets and strict/non-strict signs."""
import json
from fractions import Fraction as F
from math import isqrt

from verify_authored_equations import ROOT, evaluate, numbers
from verify_domain_cards import domain, parse
from verify_system_cards import point
from verify_parabola_cards import formula


def coefficients(expr):
    c = evaluate(expr, F(0))
    a = (evaluate(expr, F(2))-2*evaluate(expr, F(1))+c)/2
    b = evaluate(expr, F(1))-a-c
    assert a != 0
    for x in (-3, -1, 3):
        assert evaluate(expr, F(x)) == a*x*x+b*x+c
    return a, b, c


def roots(a, b, c):
    disc = b*b-4*a*c
    if disc < 0:
        return set()
    n, d = isqrt(disc.numerator), isqrt(disc.denominator)
    assert n*n == disc.numerator and d*d == disc.denominator
    return {(-b-F(n, d))/(2*a), (-b+F(n, d))/(2*a)}


def check_graph(card, expr):
    spec = card['graph_spec']
    assert card['requires_graph'] and spec['type'] == 'cartesian'
    fn = next(e for e in spec['elements'] if e['kind'] == 'function')
    assert fn['label'] == 'y=f(x)'
    assert all(evaluate(fn['expr'], F(x)) == evaluate(expr, F(x)) for x in (-3, -1, 0, 1, 3))
    for el in spec['elements']:
        if el['kind'] == 'point':
            x, y = F(str(el['x'])), F(str(el['y']))
            assert evaluate(expr, x) == y
            assert spec['x_range'][0] < x < spec['x_range'][1] and spec['y_range'][0] < y < spec['y_range'][1]
    a, b, c = coefficients(expr)
    xv = -b/(2*a); yv = evaluate(expr, xv)
    assert spec['x_range'][0] < xv < spec['x_range'][1] and spec['y_range'][0] < yv < spec['y_range'][1]


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_3*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.3.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/quadratic_batch_13.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        expr, mode = m['expr'], m['mode']
        a, b, c = coefficients(expr)
        if mode == 'roots':
            expected = roots(a, b, c)
            assert (numbers(card['answer']) == expected if expected else card['answer'] == 'нулей нет')
            assert all(evaluate(expr, x) == 0 for x in expected)
        elif mode == 'vertex':
            x = -b/(2*a); expected = (x, evaluate(expr, x))
            assert point(card['answer']) == expected
            assert all(evaluate(expr, x+shift) == a*shift**2+expected[1] for shift in (-2, -1, 1, 2))
        elif mode == 'sign':
            transformed = f'-({expr})' if m['op'] in ('lt', 'le') else expr
            op = 'ge' if m['op'] in ('ge', 'le') else 'gt'
            expected = domain([(transformed, op)])
            assert parse(card['answer']) == expected
        else:
            assert mode == 'formula'
            answer = formula(card['answer'])
            assert all(evaluate(answer, F(x)) == evaluate(expr, F(x)) for x in (-2, -1, 0, 1, 2))
            matches = [opt for opt in m['options'] if all(evaluate(opt, F(x)) == evaluate(expr, F(x)) for x in (-2, -1, 0, 1, 2))]
            assert len(matches) == 1
        if card['requires_graph']:
            check_graph(card, expr)
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'roots':
                assert numbers(wrong['answer']) != expected
            elif mode == 'vertex':
                assert point(wrong['answer']) != expected
            elif mode == 'sign':
                assert parse(wrong['answer']) != expected
            else:
                answer = formula(wrong['answer'])
                assert any(evaluate(answer, F(x)) != evaluate(expr, F(x)) for x in (-2, -1, 0, 1, 2))
    check_graph(cards['A-5.3.2-03'], 'x**2-9')
    assert parse(cards['A-5.3.2-03']['answer']) == domain([('x**2-9', 'gt')])
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 14 quadratic cards, 10 new and 1 repaired graph; roots, vertices, signs and distractors verified.')


if __name__ == '__main__':
    main()
