"""Exact radical polynomial arithmetic, including sqrt(x²) for nonpositive x."""
import ast,json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_fraction_expression_cards import parse_latex


def normalize(n):
    assert n>=0
    if n==0:return 0,1
    factor=1;d=2
    while d*d<=n:
        while n%(d*d)==0:n//=d*d;factor*=d
        d+=1
    return factor,n


def add(a,b,sign=1):
    out=a.copy()
    for key,c in b.items():out[key]=out.get(key,F(0))+sign*c
    return {k:v for k,v in out.items() if v}


def multiply(a,b):
    out={}
    for (d,p),c in a.items():
        for (e,q),v in b.items():
            k,r=normalize(d*e);key=(r,p+q);out[key]=out.get(key,F(0))+c*v*k
    return {k:v for k,v in out.items() if v}


def convert(text):
    text=text.replace('$','').replace('{,}','.')
    def scan(t):
        out='';i=0
        while i<len(t):
            if not t.startswith('\\sqrt',i):out+=t[i];i+=1;continue
            i+=5
            if t[i]=='{':
                start=i+1;depth=1;i+=1
                while depth:
                    if t[i]=='{':depth+=1
                    elif t[i]=='}':depth-=1
                    i+=1
                arg=t[start:i-1]
            else:arg=t[i];i+=1
            out+='R{'+scan(arg)+'}'
        return out
    text=parse_latex(scan(text)).replace('^','**')
    return re.sub(r'(?<=[0-9)x])(?=[xR(])','*',text)


def exact(text,nonpositive_x=False):
    text=convert(text)
    def visit(n):
        if isinstance(n,ast.Constant):return {(1,0):F(ast.get_source_segment(text,n))}
        if isinstance(n,ast.Name):assert n.id=='x';return {(1,1):F(1)}
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return {k:-v for k,v in visit(n.operand).items()}
        if isinstance(n,ast.Call):
            assert isinstance(n.func,ast.Name) and n.func.id=='R' and len(n.args)==1
            q=visit(n.args[0]);assert len(q)==1
            (d,p),c=next(iter(q.items()));assert d==1 and p%2==0 and c>=0
            k,r=normalize(c.numerator*c.denominator);coefficient=F(k,c.denominator)
            if p//2%2:
                assert nonpositive_x;coefficient=-coefficient
            return {(r,p//2):coefficient} if coefficient else {}
        assert isinstance(n,ast.BinOp),ast.dump(n)
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Add):return add(a,b)
        if isinstance(n.op,ast.Sub):return add(a,b,-1)
        if isinstance(n.op,ast.Mult):return multiply(a,b)
        if isinstance(n.op,ast.Div):
            assert len(b)==1
            (d,p),c=next(iter(b.items()));assert c
            return multiply(a,{(d,-p):1/(c*d)})
        assert isinstance(n.op,ast.Pow) and set(b)=={(1,0)}
        power=b[(1,0)];assert power.denominator==1 and power>=0
        out={(1,0):F(1)}
        for _ in range(int(power)):out=multiply(out,a)
        return out
    return visit(ast.parse(text,mode='eval').body)


def main():
    d=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_6*')).read_text());s=d['subtopics'][2]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/root_expressions_batch_42.json').read_text())
    for case in cases:
        c=cards[case['id']];assert c['statement']==case['statement'] and c['answer']==case['answer']
    for ident,c in cards.items():
        negative=ident in ('E-1.6.3-07','A-1.6.3-07')
        expr=re.findall(r'\$(.*?)\$',c['statement'])[0]
        answer=exact(c['answer'],negative);assert exact(expr,negative)==answer,ident
        for wrong in c.get('diagnostic',{}).get('distractors',[]):assert exact(wrong['answer'],negative)!=answer,ident
    assert r'x\le0' in cards['E-1.6.3-07']['statement'] and 'x<0' in cards['A-1.6.3-07']['statement']
    assert exact(cards['E-1.6.3-07']['answer'].replace('x','(0)'))=={}
    assert exact(cards['A-1.6.3-07']['answer'].replace('x','(-2)'))=={(3,0):F(8)}
    for ident in ('E-1.6.3-10','E-1.6.3-11','A-1.6.3-10','A-1.6.3-11'):
        answer=cards[ident]['answer'];denominator=answer.rsplit('}{',1)[-1];assert '\\sqrt' not in denominator
    total=0
    for sub in d['subtopics']:
        for pool in ('examples','assessment_pool'):
            for sk in sub['skills']:
                assert {c['difficulty'] for c in sub[pool] if c['skill_id']==sk['skill_id']}=={1,2,3};total+=3
    assert total==72
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; exact radical polynomials, identities for nonpositive x, rationalization, 12 diagnostics and all 72 root coverage combinations complete.')


if __name__=='__main__':main()
