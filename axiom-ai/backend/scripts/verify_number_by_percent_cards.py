"""Verify recovered wholes by exact forward substitution and original-rate expressions."""
import json
from fractions import Fraction as F
from decimal import Decimal,localcontext
from verify_authored_equations import ROOT
from verify_ratio_cards import number
from verify_decimal_addition_cards import exact


def multiplier(changes):
    q=F(1)
    for p in changes:
        factor=1+F(p)/100;assert factor>0;q*=factor
    return q


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_4*')).read_text())['subtopics'][4]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/number_by_percent_batch_33.json').read_text())
    expressions={'E':['18/(2.5/100)','0.75/(125/100)','26/(1-35/100)','300/(20/100)','2160/((1-20/100)*(1-10/100))'],
                 'A':['6/(0.5/100)','0.84/(150/100)','25/(1-37.5/100)','450/(25/100)','2400/((1+25/100)*(1-20/100))']}
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode in ('recover','remaining'):
            p=F(m['percent'])/100;factor=p if mode=='recover' else 1-p;assert factor>0
            q=F(m['part'])/factor;assert q*factor==F(m['part'])
        elif mode=='changes':
            factor=multiplier(m['changes']);q=F(m['final'])/factor;assert q*factor==F(m['final'])
        elif mode=='check':
            q='да' if F(m['candidate'])*F(m['percent'])/100==F(m['part']) else 'нет'
        else:
            assert mode=='check_changes';factor=multiplier(m['changes']);q='да' if F(m['candidate'])*factor==F(m['final']) else 'нет'
            if q=='нет':assert F(m['final'])/factor!=F(m['candidate'])
        if isinstance(q,str):assert c['answer']==q
        else:
            assert number(c['answer'])==q
            expr=expressions[c['id'][0]][int(c['id'].rsplit('-',1)[1])-6]
            assert exact(expr)==q
            with localcontext() as ctx:
                ctx.prec=50;assert F(exact(expr,Decimal))==q
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert (wrong['answer'] if isinstance(q,str) else number(wrong['answer']))!=q
    old={'E':['54/(12/100)','36/(40/100)','4800/(1-20/100)',None,'2070/(1+15/100)'],
         'A':['26/(8/100)','45/(90/100)','780/(1+30/100)',None,'(18+12)/(1-70/100)']}
    for prefix,exprs in old.items():
        for i,expr in enumerate(exprs,1):
            c=cards[f'{prefix}-1.4.5-{i:02}']
            if expr:
                q=exact(expr);assert number(c['answer'].replace('руб.',''))==q
                for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=q
            else:
                total,percent,part=(250,14,35) if prefix=='E' else (160,35,56)
                assert F(total)*percent/100==part and c['answer']=='да' and c['answer_type']=='text'
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing answers; exact Fraction/Decimal, forward substitution, remaining shares, successive price factors, proposed-answer checks and all 24 coverage combinations verified.')


if __name__=='__main__':main()
