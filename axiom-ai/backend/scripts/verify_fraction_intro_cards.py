"""Verify new fraction meaning, classification, conversions and natural bounds."""
import json
import math
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, numbers
from verify_domain_cards import domain


def mixed(answer):
    text = answer.replace('$', '').replace(' ', '')
    match = re.fullmatch(r'(\d+)\\(?:dfrac|frac)\{(\d+)\}\{(\d+)\}', text)
    assert match, answer
    whole, num, den = map(int, match.groups())
    assert 0 < num < den and math.gcd(num, den) == 1
    return F(whole)+F(num, den)


def natural(constraints):
    transformed = [('x-1', 'ge')]
    for expr, op, threshold in constraints:
        expr = re.sub(r'\bn\b', 'x', expr)
        diff = f'({expr})-({threshold})'
        if op in ('lt', 'le'):
            diff = f'-({diff})'
        transformed.append((diff, 'ge' if op in ('ge', 'le') else 'gt'))
    allowed = domain(transformed)
    result = set()
    for lo, hi, lc, rc in allowed:
        assert math.isfinite(lo) and math.isfinite(hi), 'Natural answer must be finite'
        for n in range(math.floor(lo), math.ceil(hi)+1):
            if (n > lo or lc and n == lo) and (n < hi or rc and n == hi):
                assert n >= 1
                result.add(F(n))
    return result


def answer_value(answer, mode):
    if mode in ('relation', 'classification'):
        return answer
    if mode == 'mixed':
        return {mixed(answer)}
    return numbers(answer)


def main():
    path = next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '1.2.1')
    cards = {e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/fraction_intro_batch_16.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model'];mode=m['mode']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        if mode in ('ratio','mixed'):
            assert m['denominator'] > 0
            expected = {F(m['numerator'],m['denominator'])}
        elif mode == 'improper_count':
            assert all(b > 0 for a,b in m['fractions'])
            expected = {F(sum(a >= b for a,b in m['fractions']))}
        elif mode == 'classification':
            expected = 'правильная' if m['numerator'] < m['denominator'] else 'неправильная'
        elif mode == 'relation':
            ratio = F(m['numerator'],m['denominator'])
            expected = 'меньше' if ratio < 1 else 'больше' if ratio > 1 else 'равна'
        elif mode == 'natural':
            expected = natural(m['constraints'])
        elif mode == 'numerator':
            assert 0 < m['remainder'] < m['denominator']
            expected = {F(m['whole']*m['denominator']+m['remainder'])}
        else:
            assert mode == 'difference'
            expected = {F(m['total']-m['part'])}
        assert answer_value(card['answer'],mode) == expected,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert answer_value(wrong['answer'],mode) != expected,card['id']
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']} == {1,2,3}
    print('OK: 20 fraction-introduction cards, natural bounds, reduced mixed numbers and distractors; levels complete.')


if __name__ == '__main__':
    main()
