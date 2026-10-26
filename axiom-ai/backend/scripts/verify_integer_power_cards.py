"""Verify integer powers, Laurent monomials, ordering and excluded zero bases."""
import json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_power_property_cards import monomial
from verify_ratio_cards import number


def form(text):return monomial(text,integer_powers=True)


def val(text):
    coefficient,powers=form(text);assert not powers
    return coefficient


def blocks(c):return re.findall(r'\$(.*?)\$',c['statement'])


def ordered(text):
    text=text.replace('$','').replace('\\ ','')
    return tuple(val(x) for group in text.split(';') for x in group.split('='))


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_5*')).read_text())['subtopics'][2]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/integer_powers_batch_38.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    find_ids={'E-1.5.3-07':(3,81),'A-1.5.3-07':(2,32)}
    order_ids={'E-1.5.3-04','A-1.5.3-12'}
    compare_ids={'E-1.5.3-11','E-1.5.3-12','A-1.5.3-04','A-1.5.3-11'}
    for ident,c in cards.items():
        if ident in find_ids:
            base,denominator=find_ids[ident];n=number(c['answer']);assert n>0 and n.denominator==1
            assert base**int(n)==denominator and F(base)**(-int(n))==F(1,denominator)
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=n
        elif ident in order_ids:
            text=blocks(c)[0];parts=re.split(r';|,| и ',text.replace('\\ ','')) if ident=='E-1.5.3-04' else [blocks(c)[0],blocks(c)[1],blocks(c)[2]]
            values=sorted(val(x) for x in parts);assert ordered(c['answer'])==tuple(values)
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert ordered(wrong['answer'])!=tuple(values)
        elif ident in compare_ids:
            a,b=map(val,blocks(c)[:2]);sign='<' if a<b else '>' if a>b else '='
            assert sign in c['answer']
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert sign not in wrong['answer']
        else:
            left=form(blocks(c)[0]);right=form(c['answer']);assert left==right,(ident,left,right)
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert form(wrong['answer'])!=right
    # Independent reciprocal calculations and coefficient inversion.
    assert val('(-2)^{-3}')==1/F((-2)*(-2)*(-2))
    assert val('(-7)^0')==1
    assert val('(0{,}5)^{-3}')==1/(F('0.5')*F('0.5')*F('0.5'))
    assert form(cards['E-1.5.3-09']['answer'])==(F(125,8),{'y':3,'x':-3})
    for expr in ('0^0','0^{-1}'):
        try:form(expr)
        except (AssertionError,ZeroDivisionError):pass
        else:raise AssertionError('Undefined zero base accepted: '+expr)
    for ident,var in [('E-1.5.3-02','x'),('A-1.5.3-02','a'),('E-1.5.3-08','a')]:assert var+r'\ne0' in cards[ident]['statement']
    for ident in ('E-1.5.3-09','A-1.5.3-09'):
        for var in ('x','y'):assert var+r'\ne0' in cards[ident]['statement']
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; integer powers, exact Laurent monomials, reciprocals, zero-base exclusions, ordering with equality, 12 diagnostics and all 24 coverage combinations verified.')


if __name__=='__main__':main()
