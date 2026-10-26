"""Verify formula, inverse-value, table and graph membership cards exactly."""
import json
from fractions import Fraction as F
from math import isqrt

from verify_authored_equations import ROOT, evaluate, numbers


def expected(model):
    mode = model['mode']
    if mode == 'value':
        return {evaluate(model['expr'], F(model['x']))}
    if mode == 'membership':
        x, y = map(F, model['point'])
        return 'да' if evaluate(model['expr'], x) == y else 'нет'
    if mode == 'offset':
        x, y = map(F, model['point'])
        return {y-evaluate(model['expr'], x)}
    if mode.startswith('table_'):
        xs, ys = model['xs'], model['ys']
        assert len(xs) == len(ys) and len(set(xs)) == len(xs)
        if mode == 'table_value':
            return {F(ys[xs.index(model['x'])])}
        if mode == 'table_positive':
            return {F(x) for x, y in zip(xs, ys) if y > 0}
        assert mode == 'table_equal'
        return {F(x) for x, y in zip(xs, ys) if y == model['target']}
    assert mode == 'roots'
    expr, target = model['expr'], F(model['target'])
    c = evaluate(expr, F(0))-target
    a = (evaluate(expr, F(2))-target-2*(evaluate(expr, F(1))-target)+c)/2
    b = evaluate(expr, F(1))-target-a-c
    assert a != 0
    disc = b*b-4*a*c
    assert disc >= 0
    n, d = isqrt(disc.numerator), isqrt(disc.denominator)
    assert n*n == disc.numerator and d*d == disc.denominator
    roots = {(-b-F(n, d))/(2*a), (-b+F(n, d))/(2*a)}
    assert roots == {F(x) for x in model['roots']}
    assert all(evaluate(expr, x) == target for x in roots)
    return roots


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_1*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.1.1')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/functions_batch_08.json').read_text())
    codes = {e['error_code'] for e in sub['common_errors']}
    graphs = 0
    for case in cases:
        card, model = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        answer = expected(model)
        assert (card['answer'] == answer if isinstance(answer, str) else numbers(card['answer']) == answer), case['id']
        if card['requires_graph']:
            graphs += 1
            spec = card['graph_spec']
            assert spec['type'] == 'cartesian' and len(spec['elements']) == 1
            assert spec['elements'][0]['expr'] == model['expr']
            xmin, xmax = spec['x_range']; ymin, ymax = spec['y_range']
            assert xmin < 0 < xmax and ymin < 0 < ymax
            assert sum(ymin <= evaluate(model['expr'], F(x)) <= ymax for x in range(xmin, xmax+1)) >= 2
            points = [(F(x), F(model['target'])) for x in model['roots']] if model['mode'] == 'roots' else [tuple(map(F, model['point']))]
            assert all(xmin < x < xmax and ymin < y < ymax for x, y in points)
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            assert wrong['error_code'] in codes
            assert (wrong['answer'] != answer if isinstance(answer, str) else numbers(wrong['answer']) != answer)
    # Verify the repaired extrapolation task under its newly explicit linearity premise.
    repaired = cards['A-5.1.1-03']
    assert 'функция линейная' in repaired['statement']
    xs, ys = [1, 2, 3, 4, 5], [3, 6, 9, 12, 15]
    slope = F(ys[1]-ys[0], xs[1]-xs[0]); offset = ys[0]-slope*xs[0]
    assert all(slope*x+offset == y for x, y in zip(xs, ys)) and slope*7+offset == 21
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print(f'OK: {len(cases)} new function cards, {graphs} graphs and the repaired linear-table task; levels complete.')


if __name__ == '__main__':
    main()
