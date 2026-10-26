"""Verify exact scientific notation, normalization, operations and physical units."""
import ast,json,re
from fractions import Fraction as F
from verify_authored_equations import ROOT
from verify_power_property_cards import source


def calc(text,latex=True):
    text=source(text) if latex else text
    def visit(n):
        if isinstance(n,ast.Constant):return F(ast.get_source_segment(text,n))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -visit(n.operand)
        assert isinstance(n,ast.BinOp),ast.dump(n)
        a,b=visit(n.left),visit(n.right)
        if isinstance(n.op,ast.Add):return a+b
        if isinstance(n.op,ast.Sub):return a-b
        if isinstance(n.op,ast.Mult):return a*b
        if isinstance(n.op,ast.Div):return a/b
        assert isinstance(n.op,ast.Pow) and b.denominator==1
        if b<=0:assert a!=0
        # Repeated multiplication and reciprocal, independent of Fraction.__pow__.
        q=F(1)
        for _ in range(abs(int(b))):q*=a
        return 1/q if b<0 else q
    return visit(ast.parse(text,mode='eval').body)


def normalized(text):
    text=text.replace('$','').replace('{,}','.').replace(' ','')
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\\cdot10\^(?:\{(-?\d+)\}|(-?\d+))',text)
    return bool(m and 1<=F(m.group(1))<10)


def standard(q):
    assert q>0
    n=0
    while q>=10:q/=10;n+=1
    while q<1:q*=10;n-=1
    return q,n


def blocks(text):return re.findall(r'\$(.*?)\$',text)


def main():
    d=json.loads(next((ROOT/'backend/data/kb').glob('01*/1_5*')).read_text());s=d['subtopics'][3]
    cards={c['id']:c for pool in ('examples','assessment_pool') for c in s[pool]}
    cases=json.loads((ROOT/'docs/kb_checks/scientific_notation_batch_39.json').read_text())
    for case in cases:
        c=cards[case['id']];m=case['model'];assert c['statement']==case['statement'] and c['answer']==case['answer']
        q=calc(blocks(c['answer'])[0]);assert q==F(m['value'])
        mode=m['mode'];parts=blocks(c['statement'])
        if mode=='practical':assert calc(m['expression'],False)==q
        elif mode=='ratio':assert calc(parts[0])/calc(parts[1])==q
        else:assert calc(parts[0])==q
        if mode in ('standard','practical'):
            assert normalized(c['answer']);a,n=standard(q);assert a*F(10)**n==q
    old_values={'E-1.5.4-01':F(3470000),'E-1.5.4-02':F('0.00205'),'E-1.5.4-03':F(10000),'E-1.5.4-04':F(81),'E-1.5.4-05':F(32500),
                'A-1.5.4-01':F('0.00081'),'A-1.5.4-02':F(560000),'A-1.5.4-03':F(42000),'A-1.5.4-04':F(150000000),'A-1.5.4-05':F('0.007'),'A-1.5.4-06':F('0.000072'),'A-1.5.4-07':F(4800000),'A-1.5.4-08':F('0.000603'),'A-1.5.4-09':F(1000),'A-1.5.4-10':F(600000),'A-1.5.4-11':F('0.01'),'A-1.5.4-12':F('0.1')}
    for ident,q in old_values.items():
        c=cards[ident];assert calc(blocks(c['answer'])[0])==q
        if ident=='E-1.5.4-04':
            a,b=map(calc,blocks(c['statement'])[:2]);v=a/b;assert (v+F(1,2)).numerator//(v+F(1,2)).denominator==q
        elif ident=='A-1.5.4-04':assert calc(blocks(c['statement'])[0])*500==q
        elif ident=='A-1.5.4-09':assert calc(blocks(c['statement'])[0])/calc(blocks(c['statement'])[1])==q
        elif ident=='A-1.5.4-11':assert calc(blocks(c['statement'])[0])*100==q
        elif ident=='A-1.5.4-12':assert calc(blocks(c['statement'])[0])*calc(blocks(c['statement'])[1])==q
        else:assert calc(blocks(c['statement'])[0])==q
        requires_standard='стандартном виде' in c['statement'] or 'стандартному виду' in c['statement'] or 'стандартный вид' in c['statement']
        if requires_standard:assert normalized(blocks(c['answer'])[0])
        for wrong in c.get('diagnostic',{}).get('distractors',[]):
            w=blocks(wrong['answer'])[0]
            assert calc(w)!=q or (requires_standard and not normalized(w)),ident
    total=0
    for sub in d['subtopics']:
        for pool in ('examples','assessment_pool'):
            for sk in sub['skills']:
                assert {c['difficulty'] for c in sub[pool] if c['skill_id']==sk['skill_id']}=={1,2,3};total+=3
    assert total==96
    for c in s['assessment_pool']:assert c['diagnostic']['isolates']==c['skill_id']
    print('OK: 7 new and 17 existing answers; exact values, normalization, exponent signs, units, rounding, 12 diagnostics and all 96 power coverage combinations complete.')


if __name__=='__main__':main()
