"""Small-number training policy; old cards remain readable for saved work."""
import ast
import re
from decimal import Decimal
from .power_root_math import parse
from .task8_hint_plan import tex

REVISION='small-numbers-v5-rationalization'
MEMORY_SKILLS=('1.5.1.s1','1.6.1.s1')


def allowed(card):
    sid=card['skill_id'];level=card['difficulty'];standard=sid.startswith('1.5.4.')
    formulas=re.findall(r'\$([^$]+)\$',card['statement'])
    trees=[]
    for formula in formulas:
        for part in re.split('[=<>]',formula):
            try:trees.append(parse(part)[1])
            except (ValueError,TypeError):
                # Do not offer unbounded symbolic exponents or large literals.
                if any(abs(float(n.replace(',','.')))> (10**6 if standard else 400) for n in re.findall(r'(?<![a-zA-Z])\d+(?:[.,]\d+)?',part)):return False
    if sid in MEMORY_SKILLS and level in (1,2):
        if len(trees)!=1:return False
        tree=trees[0]
        if sid=='1.5.1.s1':
            if not isinstance(tree,ast.BinOp) or not isinstance(tree.op,ast.Pow):return False
            if not isinstance(tree.left,ast.Constant) or not isinstance(tree.right,ast.Constant) or tree.right.value!=2:return False
            v=tree.left.value
        else:
            if not isinstance(tree,ast.Call) or tree.func.id!='S':return False
            try:v=parse(tex(tree))[0]
            except ValueError:return False
            if not v.is_Integer:return False
        if not (2<=v<=10 if level==1 else 11<=v<=15):return False
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node,ast.Constant) and isinstance(node.value,(int,float)) and abs(node.value)>(10**6 if standard else 400):return False
            if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Pow):
                try:
                    exponent=parse(tex(node.right))[0]
                    if exponent.is_number and abs(exponent)>(6 if standard else 12):return False
                    base=parse(tex(node.left))[0]
                    if base.is_number and not standard:
                        if abs(base)>15:return False
                        value=parse(tex(node))[0]
                        if value.is_Rational and (abs(value)>1000 or value.q>1000):return False
                except ValueError:return False
            if isinstance(node,ast.Call) and node.func.id=='S':
                if any(isinstance(n,ast.Constant) and isinstance(n.value,float) and Decimal(str(n.value)).as_tuple().exponent < -2 for n in ast.walk(node.args[0])):return False
                try:
                    rad=parse(tex(node.args[0]))[0]
                    if rad.is_number and (rad<0 or rad>400):return False
                except ValueError:return False
    try:
        result=parse(card['answer'])[0]
        if result.is_Rational and (abs(result)>(10**6 if standard else 1000) or result.q>(10**6 if standard else 1000)):return False
    except ValueError:pass
    return True


def rank(card):
    if card['skill_id'] not in MEMORY_SKILLS:return (1,0)
    try:
        expr=re.findall(r'\$([^$]+)\$',card['statement'])[0]
        value,tree=parse(expr)
        if card['skill_id']=='1.5.1.s1' and isinstance(tree,ast.BinOp):return (0,sample_order(float(parse(tex(tree.left))[0]),card['difficulty']))
        return (0,sample_order(float(value),card['difficulty'])) if value.is_Integer else (1,float(value))
    except (ValueError,IndexError):return (2,0)


def sample_order(value,level):
    sample=(3,5,8,4,7,9,2,6,10) if level==1 else (12,15,11,14,13)
    return sample.index(value) if value in sample else 100+value
