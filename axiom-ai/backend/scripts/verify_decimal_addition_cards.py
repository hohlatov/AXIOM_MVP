"""Verify decimal calculations using literal-preserving Fraction and Decimal evaluators."""
import ast
import json
import operator
import re
from decimal import Decimal,localcontext
from fractions import Fraction as F

from verify_authored_equations import ROOT,numbers

OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}


def exact(expr,number_type=F,x=0):
    def visit(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            # Use the literal spelling, never the binary floating-point value.
            return number_type(ast.get_source_segment(expr,node))
        if isinstance(node,ast.Name) and node.id=='x':return number_type(str(x))
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):return -visit(node.operand)
        if isinstance(node,ast.BinOp) and type(node.op) in OPS:return OPS[type(node.op)](visit(node.left),visit(node.right))
        raise ValueError(expr)
    return visit(ast.parse(expr,mode='eval').body)


def from_math(block):
    return block.replace('{,}','.').replace(' ','')


def main():
    path=next((ROOT/'backend/data/kb/01_числа_и_вычисления').glob('1_3*'))
    sub=next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id']=='1.3.3')
    cards={e['id']:e for pool in ('examples','assessment_pool') for e in sub[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/decimal_addition_batch_24.json').read_text())
    for case in cases:
        card=cards[case['id']]
        assert card['statement']==case['statement'] and card['answer']==case['answer']
        expected=exact(case['expression'])
        with localcontext() as context:
            context.prec=50
            assert F(exact(case['expression'],Decimal))==expected
        assert numbers(card['answer'])=={expected},card['id']
        blocks=re.findall(r'\$(.*?)\$',card['statement'])
        if case['kind']=='equation':
            eq=next(from_math(b) for b in blocks if 'x' in b and '=' in b)
            left,right=eq.split('=')
            assert exact(left,x=expected)==exact(right,x=expected)
            slope=(exact(left,x=1)-exact(right,x=1))-(exact(left)-exact(right))
            assert slope!=0
        elif case['kind'].endswith('_context'):
            values=[F(from_math(b)) for b in blocks]
            result=sum(values) if case['kind']=='sum_context' else values[0]-sum(values[1:])
            assert result==expected and expected>=0
        else:
            text=from_math(blocks[0]).split('=')[0]
            assert exact(text)==expected
        for wrong in card.get('diagnostic',{}).get('distractors',[]):
            assert numbers(wrong['answer'])!={expected}
    # Recheck all ten existing cards from their mathematical conditions.
    for card in (c for c in cards.values() if c['id'].endswith(('01','02','03','04','05'))):
        block=from_math(re.findall(r'\$(.*?)\$',card['statement'])[0])
        value=next(iter(numbers(card['answer'])))
        if '=' in block:
            left,right=block.split('=');assert exact(left,x=value)==exact(right,x=value)
        else:
            assert exact(block)==value
    for pool in ('examples','assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id']==skill['skill_id']}=={1,2,3}
    print('OK: 14 new and 10 existing decimal-addition cards; exact values, equations and contexts verified.')


if __name__=='__main__':
    main()
