"""Verify mixed-number arithmetic by parsing mixed literals as sums, never products."""
import json
import math
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT,evaluate,numbers
from verify_fraction_addition_cards import latex

MIXED=re.compile(r'(\d+)\\(?:dfrac|frac)(?:\{(\d+)\}|(\d))(?:\{(\d+)\}|(\d))')


def mixed_parts(match):
    w,a,b,c,d=match.groups()
    return int(w),int(a or b),int(c or d)


def expression(block):
    def replace(match):
        w,n,d=mixed_parts(match)
        assert d>0
        return f'({w}+F({n},{d}))'
    text=MIXED.sub(replace,block)
    return latex(text).replace('\\cdot','*').replace(':','/')


def answer(answer):
    return evaluate(expression(answer.replace('$','')),F(0))


def canonical(text):
    raw=text.replace('$','').strip()
    match=MIXED.fullmatch(raw)
    if match:
        w,n,d=mixed_parts(match)
        return w>=1 and 0<n<d and math.gcd(n,d)==1
    match=re.fullmatch(r'\\(?:dfrac|frac)\{(\d+)\}\{(\d+)\}',raw)
    if match:
        n,d=map(int,match.groups())
        return d>0 and 0<n<d and math.gcd(n,d)==1
    return bool(re.fullmatch(r'\d+',raw))


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.2.5')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/mixed_numbers_batch_20.json').read_text())
    for case in cases:
        card=cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        expected=evaluate(case['expression'],F(0))
        assert answer(card['answer'])==expected and canonical(card['answer']),card['id']
        blocks=re.findall(r'\$(.*?)\$',card['statement'])
        if case['kind']=='equation':
            eq=next(expression(b) for b in blocks if 'x' in b and '=' in b)
            left,right=eq.split('=')
            assert evaluate(left,expected)==evaluate(right,expected)
            slope=(evaluate(left,F(1))-evaluate(right,F(1)))-(evaluate(left,F(0))-evaluate(right,F(0)))
            assert slope!=0
        elif case['kind']=='word':
            quantities=[F(w)+F(n,d) for match in MIXED.finditer(card['statement']) for w,n,d in [mixed_parts(match)]]
            assert len(quantities)==2
            if 'разрезали' in card['statement']:
                pieces=[int(b) for b in blocks if re.fullmatch(r'\d+',b)]
                assert len(pieces)==1 and pieces[0]>0
                assert expected==sum(quantities)/pieces[0]
            elif card['statement'].startswith('Из '):
                assert expected==quantities[0]-quantities[1] and expected>=0
            else:
                assert expected==sum(quantities)
        else:
            candidates=[]
            for block in blocks:
                try:candidates.append(evaluate(expression(block),F(0)))
                except (ValueError,SyntaxError,ZeroDivisionError):pass
            if expected not in candidates and 'произведение' in card['statement']:
                factors=[F(w)+F(n,d) for match in MIXED.finditer(card['statement']) for w,n,d in [mixed_parts(match)]]
                assert len(factors)==2
                candidates.append(factors[0]*factors[1])
            assert expected in candidates,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert answer(wrong['answer'])!=expected or not canonical(wrong['answer']),card['id']
    old=cards['B-1.2.5-020']
    assert numbers(old['answer'])=={((F(2)+F(5,6))+(F(1)+F(7,12)))*F(4,9)-(F(1)+F(1,3))}
    assert 'отлитой части' in old['statement']
    assert answer(r'$2\dfrac{1}{3}$')==F(7,3)
    assert not canonical(r'$2\dfrac{2}{6}$')
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 24 mixed-number cards and 1 repaired context; task-text arithmetic, equations, canonical answers verified.')


if __name__=='__main__':
    main()
