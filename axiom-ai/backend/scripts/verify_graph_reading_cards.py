"""Derive graph-reading answers from actual polyline vertices, not duplicated answers."""
import json
from fractions import Fraction as F

from verify_authored_equations import ROOT, numbers
from verify_system_cards import point
from verify_domain_cards import merge, parse


def value(points, x):
    x = F(x)
    for (a, b), (c, d) in zip(points, points[1:]):
        if a <= x <= c:
            return b+(d-b)*(x-a)/(c-a)
    raise AssertionError('Argument outside graph')


def zero_set(points):
    isolated, intervals = set(), []
    for (a, b), (c, d) in zip(points, points[1:]):
        if b == d == 0:
            intervals.append([a, c, True, True])
        elif b == 0:
            isolated.add(a)
        elif d == 0:
            isolated.add(c)
        elif b*d < 0:
            isolated.add(a-b*(c-a)/(d-b))
    return merge(intervals+[[x, x, True, True] for x in isolated])


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_4*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.4.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/graph_reading_batch_15.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        spec = card['graph_spec']; assert card['requires_graph'] and spec['type'] == 'cartesian'
        lines = [e for e in spec['elements'] if e['kind'] == 'polyline']; assert len(lines) == 1
        pts = [tuple(map(F, p)) for p in lines[0]['points']]
        assert all(p[0] < q[0] for p, q in zip(pts, pts[1:]))
        for x, y in pts:
            assert spec['x_range'][0] < x < spec['x_range'][1] and spec['y_range'][0] < y < spec['y_range'][1]
        mode = m['mode']
        if mode == 'point_at':
            expected = (F(m['x']), value(pts, m['x']))
            actual = point(card['answer'])
        elif mode == 'max_point':
            left, right = map(F, m['bounds'])
            candidates = [(left, value(pts, left)), (right, value(pts, right))]+[(x, y) for x, y in pts if left < x < right]
            top = max(y for x, y in candidates)
            winners = {(x, y) for x, y in candidates if y == top}; assert len(winners) == 1
            expected = winners.pop(); actual = point(card['answer'])
        elif mode == 'monotone':
            intervals = [[a, c, True, True] for (a, b), (c, d) in zip(pts, pts[1:]) if (d-b)*m['direction'] > 0]
            expected = merge(intervals); actual = parse(card['answer'])
        elif mode in ('zeros', 'zero_interval'):
            expected = zero_set(pts)
            actual = parse(card['answer']) if mode == 'zero_interval' else merge([[x, x, True, True] for x in numbers(card['answer'])])
        elif mode == 'difference':
            expected = {value(pts, m['xs'][0])-value(pts, m['xs'][1])}
            actual = numbers(card['answer'])
        else:
            assert mode == 'compare'
            a, b = (value(pts, x) for x in m['xs'])
            expected = 'больше' if a > b else 'меньше' if a < b else 'равны'
            actual = card['answer']
        assert actual == expected, case['id']
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode in ('point_at', 'max_point'):
                actual = point(wrong['answer'])
            elif mode in ('monotone', 'zero_interval'):
                actual = parse(wrong['answer'])
            elif mode == 'zeros':
                actual = merge([[x, x, True, True] for x in numbers(wrong['answer'])])
            elif mode == 'compare':
                actual = wrong['answer']
            else:
                actual = numbers(wrong['answer'])
            assert actual != expected
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 14 graph-reading cards; interpolation, extrema, strict monotonicity, zeros and distractors verified.')


if __name__ == '__main__':
    main()
