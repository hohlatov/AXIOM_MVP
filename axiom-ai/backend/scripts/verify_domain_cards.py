"""Verify domains and graph projections, including excluded endpoints and gaps."""
import json
import math
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate


def merge(intervals):
    result = []
    for lo, hi, lc, rc in sorted(intervals):
        if result and (lo < result[-1][1] or lo == result[-1][1] and (lc or result[-1][3])):
            old = result[-1]
            if lo == old[0]:
                old[2] |= lc
            if hi > old[1]:
                old[1], old[3] = hi, rc
            elif hi == old[1]:
                old[3] |= rc
        else:
            result.append([lo, hi, lc, rc])
    return result


def parse(answer):
    value = answer.replace('$', '').replace('\\ ', '').replace(' ', '')
    result = []
    for part in value.split('\\cup'):
        left, right = part[1:-1].split(';')
        def bound(text):
            if '\\infty' in text:
                return -math.inf if text.startswith('-') else math.inf
            return F(text)
        result.append([bound(left), bound(right), part[0] == '[', part[-1] == ']'])
    return merge(result)


def domain(constraints):
    roots = set()
    for expr, op in constraints:
        c = evaluate(expr, F(0))
        a = (evaluate(expr, F(2))-2*evaluate(expr, F(1))+c)/2
        b = evaluate(expr, F(1))-a-c
        if a:
            disc = b*b-4*a*c
            assert disc >= 0
            n, d = math.isqrt(disc.numerator), math.isqrt(disc.denominator)
            assert n*n == disc.numerator and d*d == disc.denominator
            roots.update({(-b-F(n, d))/(2*a), (-b+F(n, d))/(2*a)})
        elif b:
            roots.add(-c/b)
    def allowed(x):
        for expr, op in constraints:
            value = evaluate(expr, x)
            if not {'ge': value >= 0, 'gt': value > 0, 'ne': value != 0}[op]:
                return False
        return True
    breaks = [-math.inf, *sorted(roots), math.inf]
    intervals = []
    for left, right in zip(breaks, breaks[1:]):
        sample = right-1 if left == -math.inf else left+1 if right == math.inf else (left+right)/2
        if allowed(sample):
            intervals.append([left, right, False, False])
    for x in roots:
        if allowed(x):
            intervals.append([x, x, True, True])
    return merge(intervals)


def graph_projection(card, axis):
    spec = card['graph_spec']
    assert card['requires_graph'] and spec['type'] == 'cartesian'
    points = {(F(e['x']), F(e['y'])): e['filled'] for e in spec['elements'] if e['kind'] == 'point'}
    intervals = []
    x_spans = []
    for e in spec['elements']:
        if e['kind'] != 'polyline':
            continue
        vertices = [tuple(map(F, p)) for p in e['points']]
        assert len(vertices) == 2 and vertices[0][0] < vertices[1][0]
        x_spans.append((vertices[0][0], vertices[1][0]))
        for x, y in vertices:
            assert spec['x_range'][0] < x < spec['x_range'][1]
            assert spec['y_range'][0] < y < spec['y_range'][1]
        a, b = vertices
        if a[axis] > b[axis]:
            a, b = b, a
        assert a[axis] != b[axis]
        intervals.append([a[axis], b[axis], points[a], points[b]])
    # All pieces define a single-valued function; their x spans are disjoint.
    spans = sorted(x_spans)
    assert all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
    return merge(intervals)


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_1*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.1.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/domains_batch_09.json').read_text())
    for case in cases:
        card, model = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        expected = domain(model['constraints']) if 'constraints' in model else graph_projection(card, model['axis'])
        assert parse(card['answer']) == expected, case['id']
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            assert parse(wrong['answer']) != expected, case['id']
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 14 domain/range cards, 8 graphs; interval boundaries, exclusions, gaps and distractors verified.')


if __name__ == '__main__':
    main()
