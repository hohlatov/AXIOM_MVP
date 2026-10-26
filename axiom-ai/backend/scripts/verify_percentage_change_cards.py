"""Check percentage changes, inverse factors and percentage-point answer order."""
import json,re
from fractions import Fraction as F
from decimal import Decimal,ROUND_HALF_UP,localcontext
from verify_authored_equations import ROOT
from verify_ratio_cards import number
from verify_decimal_addition_cards import exact


def pair(text):return tuple(number(p) for p in text.split(';'))


def percent(text):
    m=re.search(r'(\d+(?:\{,\}\d+)?)\\%',text);assert m,text
    return F(m.group(1).replace('{,}','.'))


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text())['subtopics'][5]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/percentage_change_batch_34.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='change':
            old,new=F(m['old']),F(m['new']);assert old>0
            q=(new-old)/old*100*m['direction'];assert q>0
            assert old*(1+m['direction']*q/100)==new
        elif mode=='restore':
            factor=1+F(m['first'])/100;assert factor>0
            q=(1/factor-1)*100*m['direction'];assert q>0
            assert factor*(1+m['direction']*q/100)==1
        elif mode=='sequential':
            factor=F(1)
            for rate in m['rates']:factor*=1+F(rate)/100
            q=(factor-1)*100*m['direction'];assert q>0
            # Explicit starting amount confirms the final relative change.
            amount=F(200)
            for rate in m['rates']:amount+=amount*F(rate)/100
            assert (amount-200)/200*100*m['direction']==q
        else:
            old,new=F(m['old']),F(m['new']);pp=abs(new-old);q=pp if mode=='points' else (pp,pp/old*100)
        parse=pair if mode=='both' else number;assert parse(c['answer'])==q
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert parse(wrong['answer'])!=q
    # Independent expressions use original units, not normalized model inputs.
    exprs={'E-1.4.6-06':'(1000-0.8*1000)/(0.8*1000)*100','A-1.4.6-06':'(150-1.2*100)/(1.2*100)*100',
           'E-1.4.6-08':'(2*1000-1750)/(2*1000)*100','A-1.4.6-08':'(1.6*1000-1200)/(1.6*1000)*100'}
    for ident,expr in exprs.items():
        q=number(cards[ident]['answer']);assert exact(expr)==q
        with localcontext() as ctx:
            ctx.prec=50;assert F(exact(expr,Decimal))==q
    for ident,q in [('E-1.4.6-01',F(50,200)*100),('A-1.4.6-01',F(6000,40000)*100),('E-1.4.6-02',F(12,80)*100),('A-1.4.6-02',F(250,1250)*100),('E-1.4.6-05',(F('1.1')**2-1)*100),('A-1.4.6-05',(1-1/F('1.25'))*100)]:
        c=cards[ident];assert percent(c['answer'])==q
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert percent(wrong['answer'])!=q
    assert percent(cards['E-1.4.6-03']['answer'])==(F('1.2')*F('0.9')-1)*100 and 'увеличилось' in cards['E-1.4.6-03']['answer']
    assert percent(cards['A-1.4.6-03']['answer'])==(1-F('0.75')*F('1.25'))*100 and 'уменьшилось' in cards['A-1.4.6-03']['answer']
    c=cards['E-1.4.6-04'];assert 'до десятых' in c['statement']
    rounded=(Decimal(2)/Decimal(13)*100).quantize(Decimal('0.1'),rounding=ROUND_HALF_UP)
    assert c['answer']==r'на $2$ п.п.; примерно на $15{,}4\%$' and percent(c['answer'])==F(rounded)
    c=cards['A-1.4.6-04'];assert percent(c['answer'])==F(5,20)*100 and '$5$ п.п.' in c['answer']
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing change answers; initial bases, inverse factors, unit conversions, successive changes, percentage points, rounding and all 24 coverage combinations verified.')


if __name__=='__main__':main()
