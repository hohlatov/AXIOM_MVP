"""Exact percent checks, independently evaluated from original rates and units."""
import json,re
from decimal import Decimal,localcontext
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_ratio_cards import number
from verify_decimal_addition_cards import exact


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text())['subtopics'][3]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/percent_of_number_batch_32.json').read_text())
    # Use original percentages for complements, not the stored model's derived rate.
    expressions={
      'E':['360*2.5/100','0.48*125/100','200*20/100+200*15/100','800*30/100*(1-25/100)','600*5/100','2.4*1000*35/100','1.2*1000*(1-12.5/100)'],
      'A':['840*0.5/100','0.36*150/100','300*10/100+300*25/100','240*60/100*(1-25/100)','800*3/100','1.8*1000*45/100','0.8*1000*(1-37.5/100)']}
    for case in cases:
        c=cards[case['id']];m=case['model'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        base=F(m['base'])*F(m.get('factor','1'));rates=[F(p)/100 for p in m['rates']]
        if m.get('mode')=='sum':q=base*sum(rates)
        else:
            q=base
            for rate in rates:q*=rate
        expr=expressions[c['id'][0]][int(c['id'].rsplit('-',1)[1])-6]
        assert number(c['answer'])==q==exact(expr)
        with localcontext() as ctx:
            ctx.prec=50;assert F(exact(expr,Decimal))==q
        # All numerical parameters of the independent expression appear in the condition,
        # except conversion factor 1000 and arithmetic constants 1, 100.
        source=c['statement'].replace('{,}','.');parameters=re.findall(r'\d+(?:\.\d+)?',expr)
        for param in parameters:
            if param not in ('1','100','1000'):assert param in source,(c['id'],param)
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=q
        if 'участников' in source or 'значков' in source or 'книг' in source or 'фруктов' in source:assert q.denominator==1
    old={
      'E':['240*15/100','600*(1-45/100)','80*60/100*75/100','48000*(1-13/100)','2500*(1+12/100)*(1-12/100)'],
      'A':['180*35/100','1200*(1-30/100)','400*(1-25/100)*(1-40/100)','3600*7*(1-15/100)','800*(1-25/100)*(1+25/100)']}
    for prefix,exprs in old.items():
        for i,expr in enumerate(exprs,1):
            c=cards[f'{prefix}-1.4.4-{i:02}'];raw=c['answer'].replace('руб.','').replace('\\,','')
            q=exact(expr);assert number(raw)==q
            for wrong in c.get('diagnostic',{}).get('distractors',[]):
                raw=wrong['answer'].replace('руб.','').replace('г','').replace('\\,','');assert number(raw)!=q
    assert 'учебной задачи' in cards['E-1.4.4-04']['statement']
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing percent answers; exact Fraction/Decimal, original percentage bases, complements, units, distractors and all 24 coverage combinations verified.')


if __name__=='__main__':main()
