"""Verify line relations, intersections, slopes and graph data with exact arithmetic."""
import json
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers
from verify_system_cards import point, residual
from verify_linear_function_cards import expression


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_2*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.2.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/line_positions_batch_11.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        mode = m['mode']
        lines = [tuple(map(F, pair)) for pair in m.get('lines', [])]
        for eq, (k, b) in zip(m.get('equations', []), lines):
            assert all(residual(eq, F(x), k*x+b) == 0 for x in (-2, 0, 3))
        if mode == 'classify':
            (k, b), (l, c) = lines
            expected = 'пересекаются' if k != l else 'совпадают' if b == c else 'параллельны'
            assert card['answer'] == expected
        elif mode == 'parameter':
            assert F(m['slope_a']) != 0 and len(set(m['intercepts'])) == 2
            expected = {(F(m['target'])-F(m['slope_b']))/F(m['slope_a'])}
            assert numbers(card['answer']) == expected
        elif mode == 'intersection':
            (k, b), (l, c) = lines; assert k != l
            x = (c-b)/(k-l); y = k*x+b
            expected = (x, y)
            assert point(card['answer']) == expected and y == l*x+c
        elif mode in ('negative', 'positive'):
            matches = [i for i, (k, b) in enumerate(lines) if (k < 0 if mode == 'negative' else k > 0)]
            assert len(matches) == 1
            expected = 'прямая '+['I', 'II'][matches[0]]
            assert card['answer'] == expected
        elif mode == 'slope_difference':
            expected = {lines[1][0]-lines[0][0]}
            assert numbers(card['answer']) == expected
        else:
            assert mode == 'formula'
            k, b = F(m['k']), F(m['b'])
            assert all(k*F(x)+b == F(y) for x, y in m['points'])
            expr = expression(card['answer'])
            assert all(evaluate(expr, F(x)) == k*x+b for x in (-2, 0, 3))
        if card['requires_graph']:
            spec = card['graph_spec']; assert spec['type'] == 'cartesian'
            funcs = [el for el in spec['elements'] if el['kind'] == 'function']
            assert len(funcs) == len(lines) == 2
            for el, (k, b) in zip(funcs, lines):
                assert el['label'] in ('I', 'II')
                assert all(evaluate(el['expr'], F(x)) == k*x+b for x in (-2, 0, 3))
                assert sum(spec['y_range'][0] <= k*x+b <= spec['y_range'][1] for x in range(-5, 6)) >= 2
            for el in spec['elements']:
                if el['kind'] == 'point':
                    x, y = F(str(el['x'])), F(str(el['y']))
                    assert any(abs(k*x+b-y) < F(1, 10**9) for k, b in lines)
                    assert spec['x_range'][0] < x < spec['x_range'][1] and spec['y_range'][0] < y < spec['y_range'][1]
            if mode == 'intersection':
                assert -6 < expected[0] < 6 and -6 < expected[1] < 6
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'formula':
                expr = expression(wrong['answer'])
                assert any(evaluate(expr, F(x)) != k*x+b for x in (-2, 0, 3))
            elif mode == 'intersection':
                assert point(wrong['answer']) != expected
            elif isinstance(expected, str):
                assert wrong['answer'] != expected
            else:
                assert numbers(wrong['answer']) != expected
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 14 line-position cards, 6 graphs and distractors; both pools cover all skill levels.')


if __name__ == '__main__':
    main()
