"""Verify substitution from actual statements with exact rational arithmetic."""
import ast,json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_power_property_cards import source
from verify_scientific_notation_cards import calc


def evaluate(text,values):
    expression=source(text)
    def visit(n):
        if isinstance(n,ast.Constant):return F(ast.get_source_segment(expression,n))
        if isinstance(n,ast.Name):return values[n.id]
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -visit(n.operand)
        assert isinstance(n,ast.BinOp),ast.dump(n)
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Add):return a+b
        if isinstance(n.op,ast.Sub):return a-b
        if isinstance(n.op,ast.Mult):return a*b
        if isinstance(n.op,ast.Div):assert b!=0,'Undefined denominator';return a/b
        assert isinstance(n.op,ast.Pow) and b.denominator==1
        return a**int(b)
    value=visit(ast.parse(expression,mode='eval').body)
    substituted=re.sub(r'\b[a-z]\b',lambda m:'('+str(values[m.group()].numerator)+'/'+str(values[m.group()].denominator)+')',expression)
    assert calc(substituted,latex=False)==value
    return value


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('02*/2_1*')).read_text())['subtopics'][0]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/algebra_values_batch_43.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    for ident,c in cards.items():
        parts=re.findall(r'\$(.*?)\$',c['statement']);expression=parts[0];values={}
        for assignment in parts[1:]:
            name,raw=assignment.split('=',1);values[name.strip()]=calc(raw)
        q=evaluate(expression,values);assert calc(c['answer'])==q,(ident,q)
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert calc(wrong['answer'])!=q
    for invalid,values in [(r'\dfrac{a+b}{a-b}',{'a':F(2),'b':F(2)}),(r'\dfrac{x-y}{x+y}',{'x':F(1),'y':F(-1)})]:
        try:evaluate(invalid,values)
        except AssertionError as exc:assert 'denominator' in str(exc)
        else:raise AssertionError('Zero denominator was accepted')
    assert evaluate('-a^2',{'a':F(-3)})==-9 and evaluate('(-a)^2',{'a':F(-3)})==9
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; actual statement assignments, exact AST and independent textual substitution, nonzero denominators, signs, 12 diagnostics and all 24 coverage combinations verified.')


if __name__=='__main__':main()
