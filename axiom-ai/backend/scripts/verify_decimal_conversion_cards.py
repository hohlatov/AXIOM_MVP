"""Verify exact conversions and termination after reduction, including equal ordered values."""
import json
import re
from fractions import Fraction as F
from math import gcd

from verify_authored_equations import ROOT,numbers
from verify_fraction_properties_cards import pair


def finite(value):
    d=value.denominator
    for p in (2,5):
        while d%p==0:d//=p
    return d==1


def long_division(value):
    assert value>=0
    whole,remainder=divmod(value.numerator,value.denominator)
    digits=[];seen=set()
    while remainder:
        if remainder in seen:return None
        seen.add(remainder)
        digit,remainder=divmod(remainder*10,value.denominator)
        digits.append(str(digit))
    return str(whole)+('.'+''.join(digits) if digits else '')


def numeric(answer):return next(iter(numbers(answer)))


def sequence(answer):
    return tuple(numeric(p.strip()) for group in answer.split(';') for p in group.split('='))


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.5')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_conversion_batch_26.json').read_text())
    for case in cases:
        card,m=cards[case['id']],case['model'];mode=m['mode']
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        if mode in ('fraction','fraction_sum','fraction_product'):
            value=F(m['value'])
            if mode=='fraction':
                a,b=pair(card['answer']);assert gcd(a,b)==1 and F(a,b)==value
                expected=value
            else:
                expected=F(value.numerator+value.denominator if mode=='fraction_sum' else value.numerator*value.denominator)
                assert numeric(card['answer'])==expected
        elif mode=='decimal':
            value=F(m['whole'])+F(m['numerator'],m['denominator'])
            assert finite(value)
            division=long_division(value);assert division is not None
            assert numeric(card['answer'])==value==F(division)
            raw=card['answer'].replace('$','').replace('{,}','.')
            assert re.fullmatch(r'\d+(?:\.\d+)?',raw)
            expected=value
        elif mode=='finite':
            value=F(m['numerator'],m['denominator'])
            assert finite(value)==(long_division(value) is not None)
            expected='да' if finite(value) else 'нет'
            assert card['answer']==expected
        elif mode=='finite_count':
            values=[F(a,b) for a,b in m['fractions']]
            assert all(finite(v)==(long_division(v) is not None) for v in values)
            expected=F(sum(finite(v) for v in values))
            assert numeric(card['answer'])==expected
        else:
            assert mode=='compare'
            a,b=F(m['left']),F(m['right'])
            expected='<' if a<b else '>' if a>b else '='
            assert card['answer'].replace('$','')==expected
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            if mode=='fraction':
                a,b=pair(wrong['answer']);assert F(a,b)!=expected or gcd(a,b)!=1
            elif mode in ('finite','compare'):
                assert wrong['answer'].replace('$','')!=expected
            else:
                assert numeric(wrong['answer'])!=expected
    for ident,value in [('E-1.3.5-01','0.375'),('A-1.3.5-01','0.048')]:
        a,b=pair(cards[ident]['answer']);assert gcd(a,b)==1 and F(a,b)==F(value)
    for ident,value in [('E-1.3.5-02',F(7,20)),('A-1.3.5-02',F(13,40))]:
        assert numeric(cards[ident]['answer'])==value
    assert {F(3,16),F(9,25)}=={F(a,b) for a,b in [(3,16),(5,12),(9,25)] if finite(F(a,b))}
    old=cards['E-1.3.5-03']['answer']
    parsed={F(int(a),int(b)) for a,b in re.findall(r'\\dfrac\{(\d+)\}\{(\d+)\}',old)}
    assert parsed=={F(3,16),F(9,25)}
    assert cards['A-1.3.5-03']['answer']=='нет' and not finite(F(11,30))
    for ident,left,right,sign in [('E-1.3.5-04',F(5,8),F('0.62'),'>'),('A-1.3.5-04',F(7,25),F('0.3'),'<')]:
        first,second=cards[ident]['answer'].split(sign)
        assert numeric(first)==left and numeric(second)==right
        assert left>right if sign=='>' else left<right
    assert sequence(cards['E-1.3.5-05']['answer'])==tuple(sorted([F(2,5),F('0.39'),F(3,8),F('0.4')]))
    assert sequence(cards['A-1.3.5-05']['answer'])==tuple(sorted([F('0.55'),F(11,20),F(5,9),F('0.5')],reverse=True))
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing conversion answers; reduction, long division, termination and order verified.')


if __name__=='__main__':
    main()
