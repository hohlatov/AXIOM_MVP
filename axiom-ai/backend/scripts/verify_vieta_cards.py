"""Check Vieta cards against roots computed from the original equations."""
import json
import re
from fractions import Fraction as F
from math import isqrt

from verify_authored_equations import ROOT, evaluate, numbers


def polynomial_from_answer(answer):
    text = answer.replace('$', '').replace('{,}', '.').replace(' ', '')
    left, right = text.split('=')
    assert right == '0'
    left = re.sub(r'\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}', r'F(\1,\2)', left)
    left = left.replace('^', '**')
    left = re.sub(r'(\d|\))x', r'\1*x', left)
    return left


def main():
    cards = {}
    for path in (ROOT/'backend/data/kb').rglob('*.json'):
        for sub in json.loads(path.read_text()).get('subtopics', []):
            for pool in ('examples', 'assessment_pool'):
                for card in sub.get(pool, []):
                    cards[card['id']] = card
    cases = json.loads((ROOT/'docs/kb_checks/vieta_batch_03.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer'], case['id']
        p = case['polynomial']
        c = evaluate(p, F(0))
        a = (evaluate(p, F(2))-2*evaluate(p, F(1))+c)/2
        b = evaluate(p, F(1))-a-c
        assert a == 1, case['id']
        disc = b*b-4*a*c
        assert disc >= 0
        n, d = isqrt(disc.numerator), isqrt(disc.denominator)
        assert n*n == disc.numerator and d*d == disc.denominator
        sqrt = F(n, d)
        roots = {(-b-sqrt)/(2*a), (-b+sqrt)/(2*a)}
        assert roots == {F(v) for v in case['roots']}, case['id']
        assert all(evaluate(p, x) == 0 for x in roots)
        ordered = sorted(roots)
        assert len(ordered) == 2
        total, product = sum(ordered), ordered[0]*ordered[1]
        assert total == -b/a and product == c/a
        mode = case['mode']
        if mode == 'compose':
            answer_poly = polynomial_from_answer(card['answer'])
            for x in (F(0), F(1), F(2), *roots):
                assert evaluate(answer_poly, x) == (x-ordered[0])*(x-ordered[1]), case['id']
            expected = None
        else:
            if mode == 'roots':
                expected = roots
            elif mode == 'sum':
                expected = {total}
            elif mode == 'product':
                expected = {product}
            else:
                assert mode.startswith('other:')
                known = F(mode.split(':')[1])
                assert known in roots
                expected = roots - {known}
            assert numbers(card['answer']) == expected, case['id']
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode == 'compose':
                wrong_poly = polynomial_from_answer(wrong['answer'])
                assert any(evaluate(wrong_poly, x) != (x-ordered[0])*(x-ordered[1]) for x in (F(0), F(1), F(2)))
            else:
                assert numbers(wrong['answer']) != expected, case['id']
    print(f'OK: {len(cases)} Vieta cards; roots, answers and diagnostic alternatives verified exactly.')


if __name__ == '__main__':
    main()
