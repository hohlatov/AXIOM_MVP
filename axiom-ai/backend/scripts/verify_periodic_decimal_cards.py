"""Verify periodic decimals with exact fractions and remainder-cycle division."""
import json
import re
from fractions import Fraction as F
from verify_authored_equations import ROOT


def clean(text):
    return text.replace('$','').replace('{,}','.').strip()


def value(text):
    text=clean(text)
    frac=re.fullmatch(r'\\dfrac\{(\d+)\}\{(\d+)\}',text)
    if frac:return F(*map(int,frac.groups()))
    m=re.fullmatch(r'(\d+)\.(\d*)\((\d+)\)',text)
    if not m:return F(text)
    whole,pre,period=m.groups()
    return F(int(whole))+F(int(pre or '0'),10**len(pre))+F(int(period),10**len(pre)*(10**len(period)-1))


def division(q):
    whole,r=divmod(q.numerator,q.denominator);seen={};digits=[]
    while r and r not in seen:
        seen[r]=len(digits);digit,r=divmod(10*r,q.denominator);digits.append(str(digit))
    assert r, 'Expected a nonterminating expansion'
    k=seen[r]
    return f'{whole}.'+''.join(digits[:k])+'('+''.join(digits[k:])+')'


def minimal(block):
    return next(block[:n] for n in range(1,len(block)+1) if len(block)%n==0 and block[:n]*(len(block)//n)==block)


def main():
    p=next((ROOT/'backend/data/kb').glob('01*/1_3*'))
    s=next(s for s in json.loads(p.read_text())['subtopics'] if s['subtopic_id']=='1.3.7')
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/periodic_decimals_batch_28.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode']
        assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='period':
            expected=minimal(m['block']);assert clean(c['answer'])==expected
        elif mode=='write':
            expected=division(F(m['fraction']));assert clean(c['answer'])==expected
            assert value(c['answer'])==F(m['fraction'])
        elif mode=='fraction':
            expected=value(m['periodic']);assert value(c['answer'])==expected
            a,b=map(int,re.fullmatch(r'\\dfrac\{(\d+)\}\{(\d+)\}',clean(c['answer'])).groups())
            assert (a,b)==(expected.numerator,expected.denominator)
            assert value(division(expected))==expected
        else:
            a,b=value(m['left']),value(m['right']);expected='<' if a<b else '>' if a>b else '='
            assert clean(c['answer'])==expected
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            if mode in ('period','compare'):assert clean(wrong['answer'])!=expected
            elif mode=='write':assert value(wrong['answer'])!=F(m['fraction'])
            else:assert value(wrong['answer'])!=expected
    # Existing cards: rational values, canonical expansions, periods and comparison.
    assert clean(cards['E-1.3.7-01']['answer'])==minimal('27')
    assert cards['A-1.3.7-01']['answer']=='$45$; $3{,}1(45)$'
    for ident,q in [('E-1.3.7-02',F(2,3)),('A-1.3.7-02',F(5,11))]:
        assert clean(cards[ident]['answer'])==division(q)
    for ident,q in [('E-1.3.7-03',value('0.(5)')),('A-1.3.7-03',value('0.(12)')),('E-1.3.7-05',value('0.2(7)'))]:
        assert value(cards[ident]['answer'])==q
    mixed=cards['A-1.3.7-05']['answer'];assert mixed=='$1\\dfrac{11}{30}$'
    assert F(1)+F(11,30)==value('1.3(6)')
    left,right=cards['E-1.3.7-04']['answer'].split('>');assert value(left)>value(right)
    assert cards['A-1.3.7-04']['answer']=='равны' and value('0.(8)')==F(8,9)
    for sub in json.loads(p.read_text())['subtopics']:
        for pool in ('examples','assessment_pool'):
            for skill in sub['skills']:
                assert {c['difficulty'] for c in sub[pool] if c['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing answers; exact fractions, remainder cycles, minimal periods, distractors; all 168 decimal coverage combinations complete.')


if __name__=='__main__':main()
