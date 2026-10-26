"""Verify answers against expressions parsed from the task text, including equations."""
import json
import math
import re
from fractions import Fraction as F

from verify_authored_equations import ROOT, evaluate, numbers

FRAC = re.compile(r'\\(?:dfrac|frac)(?:\{(-?\d+)\}|(\d))(?:\{(-?\d+)\}|(\d))')


def latex(expr):
    def replace(match):
        a, b, c, d = match.groups()
        return f'F({a or b},{c or d})'
    return FRAC.sub(replace, expr).replace('\\left', '').replace('\\right', '').replace(' ', '')


def reduced(answer):
    match = re.fullmatch(r'\$\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}\$', answer)
    if match:
        a, b = map(int,match.groups()); return b > 0 and math.gcd(a,b) == 1
    return bool(re.fullmatch(r'\$-?\d+\$', answer))


def main():
    path = next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_2*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.2.3')
    cards = {e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/fraction_addition_batch_18.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        expected = evaluate(case['expression'], F(0))
        assert numbers(card['answer'])=={expected} and reduced(card['answer']),card['id']
        blocks = re.findall(r'\$(.*?)\$',card['statement'])
        if case['kind']=='equation':
            equation = next(latex(b) for b in blocks if '=' in b and 'x' in b)
            left,right=equation.split('=')
            assert evaluate(left,expected)==evaluate(right,expected)
            slope=(evaluate(left,F(1))-evaluate(right,F(1)))-(evaluate(left,F(0))-evaluate(right,F(0)))
            assert slope!=0
        elif case['kind']=='remainder':
            parts=[]
            for block in blocks:
                for a,b,c,d in FRAC.findall(block):parts.append(F(int(a or b),int(c or d)))
            assert expected==1-sum(parts) and 0<=expected<=1
        else:
            candidates=[]
            for block in blocks:
                expr=latex(block).split("=")[0]
                if not any(c in expr for c in '+-'):
                    continue
                try:candidates.append(evaluate(expr,F(0)))
                except (SyntaxError,ValueError,ZeroDivisionError):pass
            assert expected in candidates,card['id']
        denominators=[int(c or d) for a,b,c,d in FRAC.findall(card['statement']) if int(c or d)>0]
        assert math.lcm(*denominators)<=100,card['id']
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            # An unreduced equal value is still wrong when the question explicitly requires reduction.
            assert numbers(wrong['answer'])!={expected} or not reduced(wrong['answer']),card['id']
    repairs={
        'B-1.2.3-010':'7/8-1/6+1/12','B-1.2.3-015':'1-1/4-2/5',
        'B-1.2.3-020':'5/6-(7/15-1/4)+1/10','A-1.2.3-012':'3/5+(7/10-1/4)',
        'A-1.2.3-019':'(7/9-5/12)+(3/8-1/6)','A-1.2.3-016':'3/10+5/12+1/6',
    }
    for ident,expr in repairs.items():
        card=cards[ident];assert numbers(card['answer'])=={evaluate(expr,F(0))}
        assert not re.search(r'\\frac\{-',card['solution'])
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 23 new cards and 6 repaired cards; task-text expressions, equations, remainders and reduction verified.')


if __name__=='__main__':
    main()
