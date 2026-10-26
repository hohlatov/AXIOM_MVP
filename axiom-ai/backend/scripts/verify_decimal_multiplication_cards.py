"""Check exact decimal products, division, scaling and portions without binary float."""
import json
import re
from decimal import Decimal,localcontext
from fractions import Fraction as F

from verify_authored_equations import ROOT,numbers
from verify_decimal_addition_cards import exact,from_math


def expression(block):
    return from_math(block).replace('\\cdot','*').replace(':','/')


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.4')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_multiplication_batch_25.json').read_text())
    for case in cases:
        card=cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        expected=exact(case['expression'])
        with localcontext() as context:
            context.prec=50
            assert F(exact(case['expression'],Decimal))==expected
        assert numbers(card['answer'])=={expected},card['id']
        blocks=re.findall(r'\$(.*?)\$',card['statement'])
        if case['kind']=='portions':
            amount,size=map(lambda b:F(from_math(b)),blocks)
            assert size>0 and expected.denominator==1 and expected*size==amount
        else:
            candidates=[]
            for block in blocks:
                if '\\cdot' in block or ':' in block:
                    candidates.append(exact(expression(block)))
            assert expected in candidates,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert numbers(wrong['answer'])!={expected}
    # Recheck old cards and preserve the stated order of paired results.
    for prefix in ('E','A'):
        for i in range(1,6):
            card=cards[f'{prefix}-1.3.4-{i:02}']
            blocks=re.findall(r'\$(.*?)\$',card['statement'])
            expected=tuple(exact(expression(block)) for block in blocks)
            actual=tuple(next(iter(numbers(block))) for block in re.findall(r'\$(.*?)\$',card['answer']))
            assert actual==expected,card['id']
            if i==3:assert card['answer_type']=='expression'
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing decimal-multiplication cards; exact arithmetic, scaling, portions and order verified.')


if __name__=='__main__':
    main()
