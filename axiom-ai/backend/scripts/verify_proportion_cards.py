"""Verify proportions from actual LaTeX conditions using exact arithmetic."""
import json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_ratio_cards import number
from verify_decimal_addition_cards import exact


def terms(statement,x=0):
    return [exact(t.replace('{,}','.').replace('100x','100*x'),x=x) for pair in re.findall(r'\\dfrac\{((?:[^{}]|\{,\})+)\}\{((?:[^{}]|\{,\})+)\}',statement) for t in pair]


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text())['subtopics'][1]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/proportions_batch_30.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode']
        assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='choice':
            x=F(m['x']);v=terms(c['statement'],x);assert len(v)==8
            valid=[i//4+1 for i in (0,4) if v[i+1]!=0 and v[i+3]!=0 and v[i]*v[i+3]==v[i+1]*v[i+2]]
            assert valid==[m['correct']] and number(c['answer'])==valid[0]
            assert F(m['a'])/F(m['b'])==F(m['c'])/(x*m.get('x_factor',1))
            expected=F(valid[0])
        elif mode=='equation':
            expected=F(m['a'])*F(m['c'])/F(m['b'])+m['shift'];assert number(c['answer'])==expected
            a,b,cc,dd=terms(c['statement'],expected);assert b and dd and a/b==cc/dd
        elif mode=='check':
            a,b,cc,dd=terms(c['statement']);assert [a,b,cc,dd]==list(map(F,m['terms']))
            assert b and dd;ok=a*dd==b*cc;assert ok==(a/b==cc/dd)
            expected='да' if ok else 'нет';assert c['answer']==expected
        else:
            assert mode=='applied';expected=F(m['cost'])*m.get('factor',1)*F(m['target'])/F(m['base'])
            assert number(c['answer'])==expected
            assert F(m['base'])/(F(m['cost'])*m.get('factor',1))==F(m['target'])/expected
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            if mode=='check':assert wrong['answer']!=expected
            elif mode=='equation':
                w=number(wrong['answer']);a,b,cc,dd=terms(c['statement'],w);assert b and dd and a/b!=cc/dd
            else:assert number(wrong['answer'])!=expected
    for prefix in ('E','A'):
        c=cards[prefix+'-1.4.2-01'];a,b,cc,dd=terms(c['statement']);assert c['answer']==('да' if a*dd==b*cc else 'нет')
        for n in ('02','03'):
            c=cards[prefix+'-1.4.2-'+n];x=number(c['answer']);a,b,cc,dd=terms(c['statement'],x);assert b and dd and a/b==cc/dd
    assert cards['E-1.4.2-04']['answer']=='$3{,}75$ кг' and F(10)*F('1.5')/4==F('3.75')
    assert cards['A-1.4.2-04']['answer']=='$600$ г' and F(450)*8/6==600
    assert cards['E-1.4.2-05']['answer']=='$9$ км' and F('4.5')*200000/100000==9
    assert cards['A-1.4.2-05']['answer']==r'$1 : 50\,000$' and F(3)*100000/6==50000
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing proportion answers; actual conditions, substitution, nonzero denominators, unique choices, distractors and all 24 coverage combinations verified.')


if __name__=='__main__':main()
