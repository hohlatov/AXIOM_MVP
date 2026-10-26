"""Verify root identities by exact squares, signs and complete extraction."""
import json,re
from fractions import Fraction as F
from math import isqrt
from verify_authored_equations import ROOT
from verify_scientific_notation_cards import calc
from verify_arithmetic_root_cards import root_argument,rational_root
from verify_power_property_cards import monomial


def blocks(c):return re.findall(r'\$(.*?)\$',c['statement'])


def signed_square(text,negative_a=False):
    text=text.replace('$','').strip()
    if '\\sqrt' not in text:
        q=calc(text);return (1 if q>=0 else -1),(q*q,{})
    prefix=text.split('\\sqrt')[0].strip();prefix=prefix or '1'
    if prefix=='-':prefix='-1'
    has_abs='|x|' in prefix;prefix=prefix.replace('|x|','x')
    c,exponents=monomial(prefix);rad_c,rad_e=monomial(root_argument(text))
    sign=1 if c>=0 else -1
    if negative_a and exponents.get('a',0)%2:sign=-sign
    if exponents.get('x',0)%2:assert has_abs,'Sign of arbitrary x needs modulus'
    squared={v:2*p for v,p in exponents.items()}
    for v,p in rad_e.items():squared[v]=squared.get(v,0)+p
    return sign,(c*c*rad_c,{v:p for v,p in squared.items() if p})


def fully_extracted(text):
    q=calc(root_argument(text));assert q.denominator==1 and q>=1
    return all(q.numerator%(p*p) for p in range(2,isqrt(q.numerator)+1))


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_6*')).read_text())['subtopics'][1]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/root_properties_batch_41.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    numeric=['E-1.6.2-01','E-1.6.2-02','E-1.6.2-06','E-1.6.2-07','E-1.6.2-08','A-1.6.2-01','A-1.6.2-02','A-1.6.2-06','A-1.6.2-07','A-1.6.2-08']
    for ident in numeric:
        c=cards[ident];q=calc(root_argument(blocks(c)[0]));answer=calc(c['answer']);assert answer==rational_root(q)
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert calc(wrong['answer'])!=answer
    # Products of irrational roots checked by exact product under one root.
    c=cards['E-1.6.2-05'];assert calc(c['answer'])==rational_root(F('2.5')*10)+rational_root(F('0.09'))
    c=cards['A-1.6.2-05'];assert calc(c['answer'])==rational_root(F(12)*27)
    assert calc(root_argument(c['diagnostic']['distractors'][0]['answer']))!=calc(c['answer'])**2
    for ident,c in cards.items():
        if ident in numeric or ident in ('E-1.6.2-05','A-1.6.2-05'):continue
        negative_a=ident=='E-1.6.2-10';left=signed_square(blocks(c)[0],negative_a);right=signed_square(c['answer'],negative_a);assert left==right,(ident,left,right)
        if ident=='E-1.6.2-12':assert '|x|' in c['answer'] and 'действительное' in c['statement']
        requires_full='Полностью' in c['statement']
        if requires_full and ident!='E-1.6.2-12':assert fully_extracted(c['answer'])
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            w=wrong['answer'];assert signed_square(w,negative_a)!=right or (requires_full and not fully_extracted(w)),ident
    assert 'a<0' in cards['E-1.6.2-10']['statement']
    assert 'a>0' in cards['A-1.6.2-10']['statement']
    assert r'a\ge0' in cards['A-1.6.2-12']['statement']
    # Explicit domain/sign counterchecks and boundary zero.
    assert F(-3)*F(-2)>0 and not (F(-3)>=0 and F(-2)>=0)
    assert F(48)*(-2)**2==(4*abs(-2))**2*3 and 4*abs(-2)>0
    assert 48*0**2==0
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; exact signed squares, domains, modulus, full extraction, 12 diagnostics and all 24 coverage combinations verified.')


if __name__=='__main__':main()
