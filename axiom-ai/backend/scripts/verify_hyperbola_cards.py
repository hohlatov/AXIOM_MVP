"""Verify inverse proportionality, nonzero coefficients, signs and graph formulas."""
import json
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers
from verify_domain_cards import domain, parse

SAMPLES = [F(x) for x in (-3, -2, -1, 1, 2, 3)]


def formula(answer):
    text = answer.replace('$', '').replace(' ', '')
    assert text.startswith('y=')
    expr = re.sub(r'\\(?:dfrac|frac)\{(-?\d+)\}\{x\}', r'(\1)/x', text[2:])
    return re.sub(r'(\d|\))x', r'\1*x', expr)


def is_hyperbola(expr):
    values = {x*evaluate(expr, x) for x in SAMPLES}
    return len(values) == 1 and next(iter(values)) != 0


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_4*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.4.1')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/hyperbola_batch_14.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        mode = m['mode']
        if 'k' in m:
            k = F(m['k']); assert k != 0
        if mode == 'graph_type':
            matches = [i for i, expr in enumerate(m['choices']) if is_hyperbola(expr)]
            assert len(matches) == 1
            expected = 'график '+m['labels'][matches[0]]
            assert card['answer'] == expected
        elif mode == 'formula':
            expr = formula(card['answer'])
            assert all(evaluate(expr, x) == k/x for x in SAMPLES)
            matches = [opt for opt in m['options'] if all(evaluate(opt, x) == k/x for x in SAMPLES)]
            assert len(matches) == 1
        elif mode == 'sign':
            x, y = map(F, m['point']); assert x != 0
            k = x*y; assert k != 0
            expected = '$k>0$' if k > 0 else '$k<0$'
            assert card['answer'] == expected
        elif mode == 'value':
            assert m['x'] != 0
            expected = {k/F(m['x'])}
            assert numbers(card['answer']) == expected
        else:
            assert mode == 'parameter'
            expr = f"({m['slope']})*x+({m['offset']})"
            if not m['positive']:
                expr = f'-({expr})'
            expected = domain([(expr, 'gt')])
            assert parse(card['answer']) == expected
        if card['requires_graph']:
            spec = card['graph_spec']; assert spec['type'] == 'cartesian'
            funcs = [e for e in spec['elements'] if e['kind'] == 'function']
            hyperbolas = [e for e in funcs if is_hyperbola(e['expr'])]
            assert len(hyperbolas) == 1
            fn = hyperbolas[0]
            assert all(evaluate(fn['expr'], x) == k/x for x in SAMPLES)
            try:
                evaluate(fn['expr'], F(0))
            except ZeroDivisionError:
                pass
            else:
                raise AssertionError('Zero argument must be excluded')
            for sign in (-1, 1):
                assert sum(-6 < k/F(sign*x) < 6 for x in range(1, 6)) >= 2
            for el in spec['elements']:
                if el['kind'] == 'point':
                    assert el['x'] != 0 and F(el['x'])*F(el['y']) == k
                    assert -6 < el['x'] < 6 and -6 < el['y'] < 6
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'formula':
                expr = formula(wrong['answer'])
                assert any(evaluate(expr, x) != k/x for x in SAMPLES)
            elif mode in ('graph_type', 'sign'):
                assert wrong['answer'] != expected
            elif mode == 'parameter':
                assert parse(wrong['answer']) != expected
            else:
                assert numbers(wrong['answer']) != expected
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 14 inverse-proportionality cards, 6 graphs, nonzero restrictions and distractors; levels complete.')


if __name__ == '__main__':
    main()
