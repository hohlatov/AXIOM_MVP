"""Verify decimal place values and ordered answers using exact rational arithmetic."""
import json
import math
from fractions import Fraction as F

from verify_authored_equations import ROOT,numbers


def ordered(answer):
    return tuple(next(iter(numbers(part))) for part in answer.split(';'))


def grid(left,right,places):
    left,right=F(left),F(right);assert left<right
    scale=10**places
    return tuple(F(n,scale) for n in range(math.floor(left*scale)+1,math.ceil(right*scale)))


def actual(answer,mode):
    if mode=='compare':return answer.replace('$','').strip()
    if mode=='order':return ordered(answer)
    return numbers(answer)


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.1')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_intro_batch_22.json').read_text())
    for case in cases:
        card,m=cards[case['id']],case['model'];mode=m['mode']
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        if mode=='place':
            assert all(0<=n<=9 for n in m['digits']) and len(m['digits'])<=3
            expected={F(m['whole'])+sum(F(n,10**i) for i,n in enumerate(m['digits'],1))}
        elif mode=='digit':
            matches=[n for n in range(10) if F(m['template'].replace('a',str(n)))==F(m['target'])]
            assert len(matches)==1;expected={F(matches[0])}
        elif mode=='compare':
            a,b=map(F,m['values']);expected='<' if a<b else '>' if a>b else '='
        elif mode=='maximum':
            values=list(map(F,m['values']));assert values.count(max(values))==1;expected={max(values)}
        elif mode=='order':
            expected=tuple(sorted(map(F,m['values']),reverse=m['reverse']))
        else:
            values=grid(m['left'],m['right'],m['places'])
            if mode=='grid_unique':
                assert len(values)==1;expected=set(values)
            else:
                assert mode=='grid_count';expected={F(len(values))}
        assert actual(card['answer'],mode)==expected,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert actual(wrong['answer'],mode)!=expected,card['id']
    midpoint=(F('4.6')+F('4.7'))/2
    assert numbers(cards['E-1.3.1-04']['answer'])=={midpoint}
    assert midpoint-F('4.6')==F('4.7')-midpoint
    assert ordered(cards['A-1.3.1-04']['answer'])==grid('7.25','7.65',1)
    assert cards['E-1.3.1-03']['answer_type']==cards['A-1.3.1-03']['answer_type']=='expression'
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 decimal-introduction cards, 2 repaired questions, exact grids and ordered answers verified.')


if __name__=='__main__':
    main()
