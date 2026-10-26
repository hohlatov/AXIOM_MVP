"""Check arithmetic roots by exact squares, domains and strict integer bounds."""
import json,re
from math import isqrt
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_scientific_notation_cards import calc


def root_argument(text):
    pos=text.index('\\sqrt')+5
    if text[pos]!='{':return text[pos]
    depth=1;start=pos+1;pos+=1
    while depth:
        if text[pos]=='{':depth+=1
        elif text[pos]=='}':depth-=1
        pos+=1
    return text[start:pos-1]


def rational_root(q):
    assert q>=0
    a,b=isqrt(q.numerator),isqrt(q.denominator)
    assert a*a==q.numerator and b*b==q.denominator
    return F(a,b)


def square_of_nonnegative(text):
    text=text.replace('$','').strip()
    if '\\sqrt' not in text:
        q=calc(text);assert q>=0;return q*q
    coefficient=text.split('\\sqrt')[0].strip();c=calc(coefficient) if coefficient else F(1)
    q=calc(root_argument(text));assert c>=0 and q>=0
    return c*c*q


def blocks(c):return re.findall(r'\$(.*?)\$',c['statement'])


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_6*')).read_text())['subtopics'][0]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/arithmetic_roots_batch_40.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        mode=m['mode']
        if mode=='root':
            q=calc(root_argument(blocks(c)[0]));assert q==F(m['radicand']);assert calc(c['answer'])==rational_root(q)
        elif mode=='bounds':
            a,b=[calc(x) for x in c['answer'].split(';')];q=F(m['radicand']);assert a+1==b and a>=0 and a*a<q<b*b
        elif mode=='compare':
            a,b=map(square_of_nonnegative,blocks(c)[:2]);assert a==m['left_squared'] and b==m['right_squared']
            assert c['answer'].strip('$')==('<' if a<b else '>' if a>b else '=')
        elif mode=='existence':assert m['rhs']<0 and c['answer']=='нет'
        else:
            assert mode=='equation';x=calc(c['answer']);rad=x+m['shift'];assert rad>=0 and m['rhs']>=0 and rational_root(rad)==m['rhs']
    root_ids=['E-1.6.1-01','A-1.6.1-01','A-1.6.1-06','A-1.6.1-07','A-1.6.1-12']
    for ident in root_ids:
        c=cards[ident];q=calc(root_argument(blocks(c)[0]));answer=rational_root(q);assert calc(c['answer'])==answer
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert calc(wrong['answer'])!=answer
    assert calc(cards['E-1.6.1-02']['answer'])==9**2
    assert calc(cards['A-1.6.1-02']['answer'])==F('0.5')**2
    assert '\\pm' in cards['A-1.6.1-02']['diagnostic']['distractors'][0]['answer']
    for ident,q in [('E-1.6.1-03',40),('A-1.6.1-03',75),('A-1.6.1-08',20)]:
        c=cards[ident];a,b=map(int,re.findall(r'\d+',c['answer']));assert b==a+1 and a*a<q<b*b
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            wa,wb=map(int,re.findall(r'\d+',wrong['answer']));assert not (wa>=0 and wb==wa+1 and wa*wa<q<wb*wb)
    for ident in ['E-1.6.1-04','A-1.6.1-04','A-1.6.1-09','A-1.6.1-10']:
        c=cards[ident];a,b=map(square_of_nonnegative,blocks(c)[:2]);sign='<' if a<b else '>' if a>b else '=';assert sign in c['answer']
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert sign not in wrong['answer']
    assert calc(cards['E-1.6.1-05']['answer'])==len([n for n in range(0,11) if 10<n*n<95])
    assert calc(cards['A-1.6.1-05']['answer'])==max(n for n in range(20) if n*n<130)
    x=calc(cards['A-1.6.1-11']['answer']);assert x>=0 and x*x==F('2.25')
    assert calc(cards['A-1.6.1-11']['diagnostic']['distractors'][0]['answer'])<0
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; exact rational squares, nonnegative roots, domains, comparisons, strict bounds, 12 diagnostics and all 24 coverage combinations verified.')


if __name__=='__main__':main()
