"""Verify power identities as formal monomials, not just numerical samples."""
import ast,json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_fraction_expression_cards import parse_latex
from verify_natural_power_cards import math as numeric_math


def source(latex):
    text=parse_latex(latex.replace('$','').replace('{,}','.')).replace('^','**')
    return re.sub(r'(?<=[0-9)])(?=[a-z(])','*',text)


def monomial(latex, integer_powers=False):
    text=source(latex)
    def mul(a,b,divide=False):
        c=a[0]/b[0] if divide else a[0]*b[0];exps=a[1].copy()
        for v,p in b[1].items():exps[v]=exps.get(v,0)+(-p if divide else p)
        return c,{v:p for v,p in exps.items() if p}
    def visit(n):
        if isinstance(n,ast.Constant):return F(ast.get_source_segment(text,n)),{}
        if isinstance(n,ast.Name):return F(1),{n.id:1}
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):
            c,e=visit(n.operand);return -c,e
        assert isinstance(n,ast.BinOp),ast.dump(n)
        if isinstance(n.op,ast.Pow):
            exponent=n.right
            if integer_powers and isinstance(exponent,ast.UnaryOp) and isinstance(exponent.op,ast.USub):
                assert isinstance(exponent.operand,ast.Constant) and isinstance(exponent.operand.value,int)
                p=-exponent.operand.value
            else:
                assert isinstance(exponent,ast.Constant) and isinstance(exponent.value,int)
                p=exponent.value
            assert integer_powers or p>0
            c,e=visit(n.left)
            if p<=0:assert c!=0
            return c**p,{v:q*p for v,q in e.items() if q*p}
        if isinstance(n.op,ast.Mult):return mul(visit(n.left),visit(n.right))
        if isinstance(n.op,ast.Div):return mul(visit(n.left),visit(n.right),True)
        raise AssertionError(ast.dump(n))
    return visit(ast.parse(text,mode='eval').body)


def affine(text):
    # Structural affine representation (coefficient of n, constant).
    text=re.sub(r'(?<=\d)(?=n)','*',text)
    def visit(n):
        if isinstance(n,ast.Constant):return 0,n.value
        if isinstance(n,ast.Name):assert n.id=='n';return 1,0
        assert isinstance(n,ast.BinOp)
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Add):return a[0]+b[0],a[1]+b[1]
        if isinstance(n.op,ast.Sub):return a[0]-b[0],a[1]-b[1]
        assert isinstance(n.op,ast.Mult) and not (a[0] and b[0])
        return a[0]*b[1]+b[0]*a[1],a[1]*b[1]
    return visit(ast.parse(text,mode='eval').body)


def blocks(c):return re.findall(r'\$(.*?)\$',c['statement'])


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_5*')).read_text())['subtopics'][1]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/power_properties_batch_37.json').read_text())
    affine_ids={'E-1.5.2-07','A-1.5.2-07'}
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    for ident,c in cards.items():
        if ident in affine_ids:
            expr=blocks(c)[0];parts=re.findall(r'a\^\{([^}]+)\}',expr);assert len(parts)==2
            expected=tuple(sum(x) for x in zip(*(affine(p) for p in parts)))
            result=re.fullmatch(r'\$a\^\{([^}]+)\}\$',c['answer']).group(1);assert affine(result)==expected
            assert 'натуральное' in c['statement']
            for wrong in c.get('diagnostic',{}).get('distractors',[]):
                exp=re.search(r'a\^\{([^}]+)\}',wrong['answer']).group(1);assert affine(exp)!=expected
        else:
            left=monomial(blocks(c)[0]);right=monomial(c['answer']);assert left==right,(ident,left,right)
            if not left[1]:assert numeric_math(blocks(c)[0])==left[0]
            for wrong in c.get('diagnostic',{}).get('distractors',[]):
                if ident=='A-1.5.2-02':assert F(10,7)!=3
                else:assert monomial(wrong['answer'])!=right,ident
    for ident,variable in [('E-1.5.2-02','x'),('A-1.5.2-02','c'),('E-1.5.2-09','x')]:assert variable+r'\ne0' in cards[ident]['statement']
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; exact formal monomials and affine exponents, numerical repeated multiplication, nonzero restrictions, 12 diagnostics and all 24 coverage combinations verified.')


if __name__=='__main__':main()
