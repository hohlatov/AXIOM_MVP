"""Verify domains from original denominator/root AST constraints and exact intervals."""
import ast,json,re,math
from fractions import Fraction as F
from verify_authored_equations import ROOT,evaluate
from verify_root_expression_cards import convert
from verify_domain_cards import domain,parse,merge


def constraints(expr):
    expr=re.sub(r'\\(d?frac)(\d)([a-z])',r'\\\1{\2}{\3}',expr)
    tree=ast.parse(convert(expr),mode='eval');result=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Call):
            assert isinstance(n.func,ast.Name) and n.func.id=='R';result.append((ast.unparse(n.args[0]),'ge'))
        if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div):
            if isinstance(n.right,ast.Call):result.append((ast.unparse(n.right.args[0]),'gt'))
            else:result.append((ast.unparse(n.right),'ne'))
    return result


def answer_domain(text):
    if '\\ne' in text:
        roots=sorted(set(F(x) for x in re.findall(r'x\s*\\ne\s*(-?\d+)',text)))
        assert roots
        bounds=[-math.inf,*roots,math.inf]
        return [[a,b,False,False] for a,b in zip(bounds,bounds[1:])]
    return parse(text)


def allowed(cs,x):
    for expr,op in cs:
        q=evaluate(expr,x)
        if not {'ge':q>=0,'gt':q>0,'ne':q!=0}[op]:return False
    return True


def degree(n):
    if isinstance(n,ast.Constant):return 0
    if isinstance(n,ast.Name):assert n.id=='x';return 1
    if isinstance(n,ast.UnaryOp):return degree(n.operand)
    assert isinstance(n,ast.BinOp)
    if isinstance(n.op,ast.Mult):return degree(n.left)+degree(n.right)
    if isinstance(n.op,(ast.Add,ast.Sub)):return max(degree(n.left),degree(n.right))
    assert isinstance(n.op,ast.Pow) and isinstance(n.right,ast.Constant)
    return degree(n.left)*n.right.value


def main():
    d=json.loads(next((ROOT/'backend/data/kb').glob('02*/2_1*')).read_text());s=d['subtopics'][1]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/expression_domains_batch_44.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    for ident,c in cards.items():
        parts=re.findall(r'\$(.*?)\$',c['statement']);skill=c['skill_id'][-2:]
        if skill=='s1':
            cs=constraints(parts[-1]);assert len(cs)==1 and cs[0][1]=='ne';expr=cs[0][0]
            roots={F(x) for x in c['answer'].replace('$','').split(';')};assert all(evaluate(expr,x)==0 for x in roots)
            deg=degree(ast.parse(expr,mode='eval').body)
            if len(roots)!=deg:
                assert ident=='E-2.1.2-07' and deg==3 and roots=={F(-3),F(2)}
                assert expr=='(x - 2) ** 2 * (x + 3)'
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert {F(x) for x in wrong['answer'].replace('$','').split(';')}!=roots
        elif skill=='s3':
            value=F(parts[0].split('=')[1]);cs=constraints(parts[1]);expected='да' if allowed(cs,value) else 'нет';assert c['answer']==expected
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert wrong['answer']!=expected
        else:
            cs=constraints(parts[0]);expected=domain(cs);assert answer_domain(c['answer'])==expected,ident
            for wrong in c.get('diagnostic',{}).get('distractors',[]):assert answer_domain(wrong['answer'])!=expected,ident
            for point in [F(-4),F(-3),F(-2),F(-1),F(0),F(1),F(2),F(3),F(4),F(5),F(6)]:
                in_answer=any((point>a or point==a and lc) and (point<b or point==b and rc) for a,b,lc,rc in expected)
                assert allowed(cs,point)==in_answer
    assert not allowed(constraints(r'\dfrac{x-4}{x^2-16}'),F(4))
    assert allowed(constraints(r'\sqrt{x+2}'),F(-2))
    assert not allowed(constraints(r'\dfrac1{\sqrt{x+2}}'),F(-2))
    for sub in d['subtopics']:
        for pool in ('examples','assessment_pool'):
            for sk in sub['skills']:assert {c['difficulty'] for c in sub[pool] if c['skill_id']==sk['skill_id']}=={1,2,3}
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing domain answers; original AST constraints, exact intervals, roots, cancellation exclusions and endpoint checks; all 48 section coverage combinations complete.')


if __name__=='__main__':main()
