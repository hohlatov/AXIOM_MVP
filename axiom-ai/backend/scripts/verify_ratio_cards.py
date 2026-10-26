"""Exact verification of ratio cards, unit factors and ordered shares."""
import json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT


def number(text):
    text=text.replace('$','').replace('{,}','.').strip()
    m=re.fullmatch(r'\\dfrac\{(\d+)\}\{(\d+)\}',text)
    return F(*map(int,m.groups())) if m else F(text)


def main():
    p=next((ROOT/'backend/data/kb').glob('01*/1_4*'));s=json.loads(p.read_text())['subtopics'][0]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/ratios_batch_29.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode']
        assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='ratio':q=F(m['a'])/F(m['b'])
        elif mode=='remainder_ratio':q=F(m['total']-m['part'],m['part'])
        elif mode=='units':q=F(m['a'])/(F(m['b'])*F(m['factor']))
        elif mode=='share':
            weights=m['weights'];parts=[F(m['total'])*w/sum(weights) for w in weights]
            assert sum(parts)==m['total'] and all(parts[i]/parts[0]==F(weights[i],weights[0]) for i in range(len(parts)))
            q=parts[m['index']]
        else:
            assert mode=='complement';q=(1-F(m['part']))/F(m['part'])
        assert number(c['answer'])==q,(c['id'],q)
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=q
    # Independent unit identities, including area (not linear) conversions.
    assert F('0.03')*100**2/120==F(5,2)
    assert F('1.2')*10000/3000==4
    expected={'A-1.4.1-01':F(45,60),'E-1.4.1-02':F(40,200),'A-1.4.1-02':F(300,1500),'E-1.4.1-04':F(3,5),'A-1.4.1-05':F(84,12)*(7-2)}
    for ident,q in expected.items():assert number(cards[ident]['answer'])==q
    assert cards['E-1.4.1-01']['answer']==r'$\dfrac{3}{4}$ (или $0{,}75$)' and F(18,24)==F('0.75')
    assert cards['E-1.4.1-05']['answer']=='$30$ см' and F(72,12)*5==30
    assert cards['A-1.4.1-04']['answer']==r'$30\%$' and F(3,10)*100==30
    for prefix,total,weights in [('E',56,[3,5]),('A',91,[2,5])]:
        c=cards[prefix+'-1.4.1-03'];values=[number(v) for v in c['answer'].split(';')]
        assert values==[F(total)*w/sum(weights) for w in weights]
        assert c['answer_type']=='expression'
    assert number(cards['A-1.4.1-01']['diagnostic']['distractors'][0]['answer'])!=F(3,4)
    for pool in ('examples','assessment_pool'):
        for skill in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing ratio answers; unit factors, ordered shares, distractors and all 24 coverage combinations verified.')


if __name__=='__main__':main()
