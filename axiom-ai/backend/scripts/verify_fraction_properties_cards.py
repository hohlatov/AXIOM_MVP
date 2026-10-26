"""Verify rational values AND requested representations/order for fraction properties."""
import json
import math
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, numbers


def pair(answer):
    text = answer.replace('$', '').strip()
    match = re.fullmatch(r'\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}', text)
    assert match, answer
    return tuple(map(int, match.groups()))


def sequence(answer):
    return tuple(next(iter(numbers(part))) for part in answer.split(';'))


def valid(answer, model):
    mode = model['mode']
    if 'source' in model:
        a,b = model['source']; assert b > 0
        source = F(a,b)
    if mode == 'target_den':
        n,d = pair(answer)
        return d == model['denominator'] and F(n,d) == source
    if mode == 'reduce':
        n,d = pair(answer)
        return F(n,d) == source and math.gcd(n,d) == 1
    if mode == 'denominator_steps':
        assert a*model['multiply'] % model['divide'] == 0 and b*model['multiply'] % model['divide'] == 0
        value = F(b*model['multiply'],model['divide'])
    elif mode == 'lcm':
        value = F(math.lcm(*model['denominators']))
        assert value <= 100
    elif mode in ('ordered_numerators','common_first_numerator'):
        fracs = model['fractions']
        common = math.lcm(*(d for n,d in fracs)); assert common <= 100
        numerators = tuple(F(n*(common//d)) for n,d in fracs)
        if mode == 'ordered_numerators':
            return sequence(answer) == numerators
        value = numerators[0]
    elif mode == 'compare':
        a,b = (F(*p) for p in model['fractions'])
        return answer.replace('$','').strip() == ('<' if a < b else '>' if a > b else '=')
    elif mode == 'order':
        actual = sequence(answer)
        expected = tuple(sorted(F(*p) for p in model['fractions']))
        return actual == expected
    elif mode == 'unknown_numerator':
        value = source*model['denominator']-model['offset']
        assert value.denominator == 1 and value > 0
        assert F(value+model['offset'],model['denominator']) == source
    elif mode == 'unknown_denominator':
        denominator = F(model['numerator'])/source
        value = denominator-model['offset']
        assert value.denominator == 1 and value > 0 and denominator != 0
        assert F(model['numerator'])/denominator == source
    else:
        assert mode == 'reduced_product'
        value = F(source.numerator*source.denominator)
    return numbers(answer) == {value}


def main():
    path = next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '1.2.2')
    cards = {e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/fraction_properties_batch_17.json').read_text())
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        assert valid(card['answer'],m),card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert not valid(wrong['answer'],m),card['id']
    # Equal values need distinct treatment when an unreduced answer was requested.
    assert not valid(r'$\dfrac{3}{4}$',{'mode':'target_den','source':[3,4],'denominator':20})
    assert not valid(r'$\dfrac{4}{6}$',{'mode':'reduce','source':[2,3]})
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']} == {1,2,3}
    print('OK: 19 fraction-property cards; exact values, requested denominators, reduction and order verified.')


if __name__ == '__main__':
    main()
