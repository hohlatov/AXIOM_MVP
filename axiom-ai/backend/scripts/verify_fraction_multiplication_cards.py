"""Check multiplication/division against task text and distinguish part from whole."""
import json
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers
from verify_fraction_addition_cards import FRAC, latex, reduced


def expression(block):
    expr = latex(block).replace('\\cdot','*').replace(':','/')
    return re.sub(r'\)x', ')*x', expr)


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.2.4')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/fraction_multiplication_batch_19.json').read_text())
    for case in cases:
        card=cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        expected=evaluate(case['expression'],F(0))
        assert numbers(card['answer'])=={expected} and reduced(card['answer']),card['id']
        blocks=re.findall(r'\$(.*?)\$',card['statement'])
        if case['kind']=='equation':
            eq=next(expression(b) for b in blocks if '=' in b and 'x' in b)
            left,right=eq.split('=')
            assert evaluate(left,expected)==evaluate(right,expected)
            slope=(evaluate(left,F(1))-evaluate(right,F(1)))-(evaluate(left,F(0))-evaluate(right,F(0)))
            assert slope!=0
        elif case['kind'] in ('fraction_of_number','number_by_fraction'):
            ratios=[F(int(a or b),int(c or d)) for a,b,c,d in FRAC.findall(card['statement'])]
            known=[int(b) for b in blocks if re.fullmatch(r'\d+',b)]
            assert len(known)==1 and all(0<q<=1 for q in ratios)
            if case['kind']=='fraction_of_number':
                if len(ratios)==1:
                    assert expected==known[0]*ratios[0]
                else:
                    assert len(ratios)==2
                    remainder=known[0]*(1-ratios[0])
                    assert expected==remainder*ratios[1] and 0<=expected<=remainder
            else:
                assert len(ratios)==1
                share=1-ratios[0] if card['statement'].startswith('После') else ratios[0]
                assert share>0 and expected*share==known[0]
        else:
            candidates=[]
            for block in blocks:
                expr=expression(block)
                try:candidates.append(evaluate(expr,F(0)))
                except (SyntaxError,ValueError,ZeroDivisionError):pass
            assert expected in candidates,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert numbers(wrong['answer'])!={expected} or not reduced(wrong['answer']),card['id']
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 29 fraction-multiplication cards; task-text arithmetic, equations, part/whole and remainders verified.')


if __name__=='__main__':
    main()
