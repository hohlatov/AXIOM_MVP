"""Check graph-system answers and the graph data rendered by KnowledgeVisual."""
import json
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers
from verify_system_cards import residual, point


def classify(equations):
    rows = []
    for eq in equations:
        c = residual(eq, F(0), F(0))
        a = residual(eq, F(1), F(0))-c
        b = residual(eq, F(0), F(1))-c
        rows.append((a, b, -c))
    (a, b, c), (d, e, f) = rows
    det = a*e-b*d
    if det:
        solution = ((c*e-b*f)/det, (a*f-c*d)/det)
        assert all(residual(eq, *solution) == 0 for eq in equations)
        return 1, solution
    assert (a, b) != (0, 0) and (d, e) != (0, 0)
    return (0 if a*f != c*d or b*f != c*e else None), None


def verify_graph(card, equations, solution):
    spec = card['graph_spec']
    assert card['requires_graph'] and spec['type'] == 'cartesian'
    funcs = [el for el in spec['elements'] if el['kind'] == 'function']
    assert len(funcs) == len(equations) == 2
    for func, eq in zip(funcs, equations):
        for x in (F(-2), F(0), F(3), F(1, 2)):
            y = evaluate(func['expr'], x)
            assert residual(eq, x, y) == 0, card['id']
        xmin, xmax = spec['x_range']
        ymin, ymax = spec['y_range']
        assert xmin < 0 < xmax and ymin < 0 < ymax
        # Each line has at least two visible sample points.
        visible = [x for x in range(xmin, xmax+1) if ymin <= evaluate(func['expr'], F(x)) <= ymax]
        assert len(visible) >= 2, card['id']
    if solution:
        x, y = solution
        assert spec['x_range'][0] < x < spec['x_range'][1]
        assert spec['y_range'][0] < y < spec['y_range'][1]


def main():
    path = next((ROOT/'backend/data/kb/03_уравнения_и_системы').glob('3_3*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '3.3.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/graph_systems_batch_05.json').read_text())
    graphs = 0
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        count, solution = classify(case['equations'])
        if case['mode'] == 'point':
            assert solution is not None and point(card['answer']) == solution
        else:
            assert case['mode'] == 'count'
            assert card['answer'] == 'бесконечно много' if count is None else numbers(card['answer']) == {F(count)}
        if card['requires_graph']:
            verify_graph(card, case['equations'], solution)
            graphs += 1
        else:
            assert 'graph_spec' not in card
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if solution:
                assert point(wrong['answer']) != solution
            elif wrong['answer'] == 'бесконечно много':
                assert count is not None
            else:
                assert count is None or numbers(wrong['answer']) != {F(count)}
    existing = {
        'E-3.3.2-05': ['y=x+1', 'y=-2*x+7'],
        'A-3.3.2-05': ['y=x/2+2', 'y=-x+8'],
    }
    for ident, equations in existing.items():
        count, solution = classify(equations)
        assert count == 1
        verify_graph(cards[ident], equations, solution)
        if ident.startswith('A'):
            assert solution[0] == solution[1]
        else:
            assert solution[0] > 0 and solution[1] > 0
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print(f'OK: {len(cases)} new answers, {graphs} new graphs, 2 repaired graphs; skill levels complete in both pools.')


if __name__ == '__main__':
    main()
