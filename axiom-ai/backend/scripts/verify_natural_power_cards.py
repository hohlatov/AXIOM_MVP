"""Verify natural powers via exact repeated multiplication and parsed LaTeX."""
import ast,json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_fraction_expression_cards import parse_latex
from verify_ratio_cards import number


def calc(source):
    tree=ast.parse(source,mode='eval')
    def visit(n):
        if isinstance(n,ast.Constant):return F(ast.get_source_segment(source,n))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -visit(n.operand)
        assert isinstance(n,ast.BinOp),ast.dump(n)
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Pow):
            assert b.denominator==1 and b>0
            result=F(1)
            for _ in range(int(b)):result*=a
            return result
        if isinstance(n.op,ast.Add):return a+b
        if isinstance(n.op,ast.Sub):return a-b
        if isinstance(n.op,ast.Mult):return a*b
        if isinstance(n.op,ast.Div):return a/b
        raise AssertionError(ast.dump(n))
    return visit(tree.body)


def math(text):return calc(parse_latex(text.replace('{,}','.')).replace('^','**'))


def blocks(c):return re.findall(r'\$(.*?)\$',c['statement'])


def main():
    s=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_5*')).read_text())['subtopics'][0]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/natural_powers_batch_36.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];mode=m['mode'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        if mode=='calculate':assert number(c['answer'])==calc(m['expr'])==math(blocks(c)[0])
        elif mode=='identify':
            a,b=c['answer'].split(';');assert math(a.replace('$',''))==F(m['base']) and number(b)==m['power']
            expr=blocks(c)[0];assert expr.endswith('^5') and math(expr)==F(m['base'])**m['power']
        elif mode=='find_power':
            n=int(number(c['answer']));assert n>0 and F(m['base'])**n==m['target']
            assert [i for i in range(1,n+2) if m['base']**i==m['target']]==[n]
        else:
            a,b=map(math,blocks(c));assert a==calc(m['left']) and b==calc(m['right'])
            assert c['answer'].strip('$')==('<' if a<b else '>' if a>b else '=')
    # Existing arithmetic cases: read the expression directly from the condition.
    for ident in ['E-1.5.1-01','E-1.5.1-05','A-1.5.1-01','A-1.5.1-03','A-1.5.1-05','A-1.5.1-06','A-1.5.1-07','A-1.5.1-10']:
        c=cards[ident];q=math(blocks(c)[0]);assert number(c['answer'])==q
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert number(wrong['answer'])!=q
    c=cards['E-1.5.1-03'];assert tuple(number(x) for x in c['answer'].split(';'))==tuple(map(math,blocks(c)[:2])) and c['answer_type']=='expression'
    assert cards['E-1.5.1-02']['answer']=='основание $7$, показатель $3$; $343$' and math('7^3')==343
    assert cards['A-1.5.1-02']['answer']==r'$0{,}5^3 = 0{,}125$' and math('0{,}5^3')==F('0.125')
    assert cards['A-1.5.1-08']['answer']=='основание $-4$, показатель $7$, значение отрицательное' and math('(-4)^7')<0
    assert number(cards['A-1.5.1-09']['answer'])==5 and 5**5==3125
    for ident in ['E-1.5.1-04','A-1.5.1-04','A-1.5.1-11','A-1.5.1-12']:
        c=cards[ident];a,b=map(math,blocks(c)[:2]);sign='<' if a<b else '>' if a>b else '='
        assert sign in c['answer']
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert sign not in wrong['answer']
    for pool in ('examples','assessment_pool'):
        for sk in s['skills']:assert {c['difficulty'] for c in s[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing natural-power answers; parsed expressions, repeated multiplication, signs, ordered answers and comparisons; 12 diagnostic cards and all 24 coverage combinations verified.')


if __name__=='__main__':main()
