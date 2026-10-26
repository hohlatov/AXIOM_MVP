"""Verify original systems, ordered answers, and diagnostic alternatives exactly."""
import json
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers


def value(expr, x, y):
    expr = re.sub(r'\by\b', f'F({y.numerator},{y.denominator})', expr)
    return evaluate(expr, x)


def residual(eq, x, y):
    left, right = eq.split('=')
    return value(left, x, y) - value(right, x, y)


def point(answer):
    parts = answer.replace('$', '').strip().strip('()').split(';')
    assert len(parts) == 2
    return tuple(next(iter(numbers(part))) for part in parts)


def main():
    cards = {}
    for path in (ROOT/'backend/data/kb').rglob('*.json'):
        for sub in json.loads(path.read_text()).get('subtopics', []):
            for pool in ('examples', 'assessment_pool'):
                for card in sub.get(pool, []):
                    cards[card['id']] = card
    cases = json.loads((ROOT/'docs/kb_checks/systems_batch_04.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer'], case['id']
        matrix = []
        for eq in case['equations']:
            c = residual(eq, F(0), F(0))
            a = residual(eq, F(1), F(0)) - c
            b = residual(eq, F(0), F(1)) - c
            for x, y in ((F(2), F(-1)), (F(1, 2), F(3))):
                assert residual(eq, x, y) == a*x+b*y+c
            matrix.append((a, b, -c))
        (a, b, c), (d, e, f) = matrix
        determinant = a*e-b*d
        if determinant:
            solution = ((c*e-b*f)/determinant, (a*f-c*d)/determinant)
            assert all(residual(eq, *solution) == 0 for eq in case['equations'])
            count = 1
        else:
            assert (a, b) != (0, 0) and (d, e) != (0, 0)
            inconsistent = a*f != c*d or b*f != c*e
            count = 0 if inconsistent else None
            solution = None
        mode = case['mode']
        if mode == 'point':
            assert solution is not None and point(card['answer']) == solution, case['id']
        elif mode == 'candidate':
            candidate = tuple(F(v) for v in case['candidate'])
            expected = 'да' if all(residual(eq, *candidate) == 0 for eq in case['equations']) else 'нет'
            assert card['answer'] == expected, case['id']
        elif mode == 'y':
            assert solution is not None and numbers(card['answer']) == {solution[1]}, case['id']
        else:
            assert mode == 'count' and count is not None
            assert numbers(card['answer']) == {F(count)}, case['id']
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'point':
                wrong_point = point(wrong['answer'])
                assert wrong_point != solution and any(residual(eq, *wrong_point) != 0 for eq in case['equations'])
            elif mode == 'candidate':
                assert wrong['answer'] in ('да', 'нет') and wrong['answer'] != expected
            elif mode == 'y':
                assert numbers(wrong['answer']) != {solution[1]}
            else:
                assert wrong['answer'] != card['answer']
    print(f'OK: {len(cases)} system cards; both equations, ordered answers and distractors verified.')


if __name__ == '__main__':
    main()
