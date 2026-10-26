"""Check decimal expression priority, nested grouping and quantitative estimation bounds."""
import json
import re
from decimal import Decimal,localcontext
from fractions import Fraction as F

from verify_authored_equations import ROOT,numbers
from verify_decimal_addition_cards import exact
from verify_fraction_expression_cards import parse_latex


def expression(block):
    return parse_latex(block.replace('{,}','.'))


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.6')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_expressions_batch_27.json').read_text())
    for case in cases:
        card,m=cards[case['id']],case['model'];mode=m['mode']
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        value=exact(m['expr'])
        block=re.findall(r'\$(.*?)\$',card['statement'])[0]
        left=block.split('=')[0]
        assert exact(expression(left))==value
        if mode=='calculate':
            expected=value
            assert numbers(card['answer'])=={expected}
            with localcontext() as context:
                context.prec=50
                assert F(exact(m['expr'],Decimal))==value
        elif mode=='claim':
            claimed,bound=F(m['claimed']),F(m['bound'])
            assert value!=claimed
            if '*' in m['expr']:
                assert 0<value<bound<claimed
            else:
                assert 0<claimed<bound<value
            assert F(block.split('=')[1].replace('{,}','.'))==claimed
            expected='нет'
            assert card['answer']==expected
        else:
            assert mode=='compare'
            target=F(m['target']);assert value!=target
            expected='больше' if value>target else 'меньше'
            assert card['answer']==expected
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert wrong['answer']!=expected if isinstance(expected,str) else numbers(wrong['answer'])!={expected}
    for prefix in ('E','A'):
        for i in (1,2,3,5):
            card=cards[f'{prefix}-1.3.6-{i:02}']
            block=re.findall(r'\$(.*?)\$',card['statement'])[0]
            assert numbers(card['answer'])=={exact(expression(block))},card['id']
    # Validate the strict bounding arguments in the repaired old estimation solutions.
    original=exact('9.98*5.02')
    lower=F('49.9')+F(9)*F('0.02')
    assert original>lower>50
    original=exact('4.98*3.01')
    upper=F('14.94')+F(5)*F('0.01')
    assert original<upper<15 and cards['A-1.3.6-04']['answer']=='меньше'
    assert '>' in cards['E-1.3.6-04']['answer']
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing expression answers; grouping, order, exact values and estimation bounds verified.')


if __name__=='__main__':
    main()
