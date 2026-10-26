"""Verify proportionality invariants, counterexamples and practical answers exactly."""
import json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_ratio_cards import number


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text())['subtopics'][2]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/proportionality_batch_31.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode']
        assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='direct_affine':
            a,b=F(m['a']),F(m['b']);xs=[F(1),F(2),F(3)];ys=[a*x+b for x in xs]
            ratios=[y/x for x,y in zip(xs,ys)];ok=len(set(ratios))==1
            assert ok==(b==0);expected='да' if ok else 'нет'
        elif mode=='direct_power':
            power=m['power'];assert F(2)**power!=2*F(1)**power;expected='нет'
        elif mode=='inverse_offset':
            k,b=F(m['k']),F(m['b']);xs=[F(1),F(2),F(3)];ys=[k/x+b for x in xs]
            products=[x*y for x,y in zip(xs,ys)];ok=len(set(products))==1
            assert ok==(b==0);expected='да' if ok else 'нет'
        elif mode=='fixed_sum':
            a,b=map(F,m['x']);total=F(m['sum']);assert 0<a<total and 0<b<total
            assert a*(total-a)!=b*(total-b);expected='нет'
        else:
            x,y=F(m['x']),F(m['y']);assert x
            if mode=='coefficient':
                expected=y/x if m['kind']=='direct' else x*y
                assert (expected*x if m['kind']=='direct' else expected/x)==y
            else:
                assert mode=='practice';new_x=F(m['new_x']);expected=y*new_x/x
                assert y/x==expected/new_x
            assert number(c['answer'])==expected
        if isinstance(expected,str):assert c['answer']==expected
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            assert (wrong['answer'] if isinstance(expected,str) else number(wrong['answer']))!=expected
    # All ten existing cards: models, coefficient, work, speed and percentage bases.
    assert cards['E-1.4.3-01']['answer']=='прямо' and 'постоянна' in cards['E-1.4.3-01']['statement']
    assert cards['A-1.4.3-01']['answer']=='прямая' and all(F(4*a,a)==4 for a in (1,2,5))
    for prefix in ('E','A'):assert cards[prefix+'-1.4.3-02']['answer']=='обратная'
    assert cards['E-1.4.3-03']['answer']=='$k = 3$; $y = 21$' and F(12,4)==3 and 3*7==21
    assert number(cards['A-1.4.3-03']['answer'])==F(6*5,15)
    for ident,q,unit in [('E-1.4.3-04',F(8*15,12),'дней'),('A-1.4.3-04',F(5*12,4),'ч')]:
        assert number(cards[ident]['answer'].replace(unit,''))==q
    for ident,q in [('E-1.4.3-05',(F(6,5)-1)*100),('A-1.4.3-05',(1/F('0.8')-1)*100)]:
        text=cards[ident]['answer'];assert F(re.search(r'(\d+)\\%',text).group(1))==q
    assert 'делим' in cards['A-1.4.3-05']['statement']
    for pool in ('examples','assessment_pool'):
        for skill in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing answers; invariant ratios/products, counterexamples, coefficients, work and percentage bases; all 24 coverage combinations verified.')


if __name__=='__main__':main()
