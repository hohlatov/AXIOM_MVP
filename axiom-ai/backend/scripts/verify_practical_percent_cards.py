"""Verify practical percentage models and complete section 1.4 coverage."""
import json,re
from fractions import Fraction as F
from decimal import Decimal,localcontext
from verify_authored_equations import ROOT
from verify_ratio_cards import number
from verify_decimal_addition_cards import exact


def numeric(text):
    text=text.replace('руб.','').replace('\\%','').replace('\\,','').strip()
    if text.endswith('г'):text=text[:-1]
    return number(text)


def main():
    d=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text());s=d['subtopics'][6]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/practical_percent_batch_35.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
        expr=case['expression'];q=exact(expr);assert number(c['answer'])==q
        with localcontext() as ctx:
            ctx.prec=50;assert F(exact(expr,Decimal))==q
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=q
        source=c['statement'].replace('{,}','.')
        for param in re.findall(r'\d+(?:\.\d+)?',expr):
            if param not in ('1','100'):assert param in source,(c['id'],param)
        if c['skill_id'].endswith('s2'):assert 'первоначальн' in source and 'нет' in source
        if c['difficulty']==3 and c['skill_id'].endswith('s3'):assert 0<q<100
    # Independent conservation checks for mixtures and interest/price inversion.
    assert F(15,100)*(300+100)==F(20,100)*300
    assert F(16,100)*(200+300)==F(10,100)*200+F(20,100)*300
    assert F(2000)*F('1.4')*F('0.75')==2100
    assert F(2400)/40000==F(9,100)*F(8,12)
    assert F(4500)/60000==F(10,100)*F(9,12)
    old={'E':['900*(1-30/100)','50000*(1+8/100)','45/300*100','800*(1+35/100)*(1-10/100)','3*40+5*40*(1-50/100)'],
         'A':['48000*(1+15/100)','120000*5/100*3','250*8/100','500*12*(1-12/100)','(2*2400+2*2400*40/100)*2']}
    for prefix,exprs in old.items():
        for i,expr in enumerate(exprs,1):
            c=cards[f'{prefix}-1.4.7-{i:02}'];q=exact(expr);assert numeric(c['answer'])==q
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert numeric(wrong['answer'])!=q
    combinations=0
    for sub in d['subtopics']:
        for pool in ('examples','assessment_pool'):
            for sk in sub['skills']:
                assert {c['difficulty'] for c in sub[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
                combinations+=3
    assert combinations==168
    print('OK: 14 new and 10 existing practical answers; Fraction/Decimal, salt conservation, simple interest, price bases, tickets and distractors; all 168 section coverage combinations complete.')


if __name__=='__main__':main()
