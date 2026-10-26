"""A gradual decimal-only pool. Other task-6 branches keep their existing tasks."""
import ast
import hashlib
import re
from fractions import Fraction as F
from .practice_math import expression,evaluate

REVISION='decimal-smooth-v4'
SKILLS=('1.3.3.s1','1.3.3.s2','1.3.4.s1','1.3.4.s2','1.3.6.s1','1.3.6.s2','1.3.6.s3')
REQUIRED={1:5,2:4,3:2}


def has_decimal_operand(card):
    if card['skill_id'] not in SKILLS:return True
    formulas=re.findall(r'\$([^$]+)\$',card['statement'])
    if not formulas:return False
    for formula in formulas:
        try:tree=expression(formula)
        except (ValueError,RecursionError):continue
        for n in ast.walk(tree):
            if isinstance(n,ast.Constant) and isinstance(n.value,float) and not float(n.value).is_integer():return True
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='F':
                try:
                    if evaluate(n).denominator!=1:return True
                except (ValueError,ZeroDivisionError):pass
    return False


def decimal(q):
    return format(float(q),'.6f').rstrip('0').rstrip('.').replace('.',r'{,}')


def add_variants(cards):
    for sid in SKILLS:
        for level in (1,2,3):
            seen=set();count=0
            for i in range(3000):
                scale=10 if level==1 else 100 if level==2 else 1000
                # Early arithmetic uses small tenths; later stages introduce hundredths,
                # thousandths and additional actions, without large whole parts.
                x=F(1+i%89,scale) if level==1 else F(11+(i*13)%999,scale)
                y=F(1+(i//9+i*7)%49,10) if level==1 else F(13+(i*17+i//7)%799,100 if level==2 else 1000)
                if x.denominator==1 and y.denominator==1:continue
                a,b=decimal(x),decimal(y)
                if sid=='1.3.3.s1':formula=f'{a}+{b}';q=x+y
                elif sid=='1.3.3.s2':
                    x,y=max(x,y),min(x,y);formula=decimal(x)+'-'+decimal(y);q=x-y
                elif sid=='1.3.4.s1':
                    if level==1:y=F(1+i%9,10);b=decimal(y)
                    formula=a+r'\cdot '+b;q=x*y
                elif sid=='1.3.4.s2':
                    # Construct dividends from exact short quotients. There is always
                    # a non-integer operand, while a whole-number answer remains valid.
                    y=F(1+i%9,10) if level==1 else F(1+i%19,10 if level==2 else 100)
                    q=F(1+i//9%39,10) if level==1 else F(11+i%199,10 if level==2 else 100)
                    x=q*y
                    if x.denominator==1 and y.denominator==1:continue
                    formula=decimal(x)+':'+decimal(y)
                else:
                    z=F(1+i%5,10);c=decimal(z)
                    families={
                        '1.3.6.s1':[(a+'+'+b+r'\cdot '+c,x+y*z),(a+r'\cdot '+b+'+'+c,x*y+z),(a+'+'+b+':'+c,x+y/z),(a+':'+b+r'\cdot '+c,x/y*z),(a+r'\cdot '+b+':'+c,x*y/z),(a+'-'+b+r'\cdot '+c,x-y*z)],
                        '1.3.6.s2':[('('+a+'+'+b+r')\cdot '+c,(x+y)*z),(a+':'+c+'+'+b,x/z+y),('('+a+'+'+b+'):'+c,(x+y)/z),(a+r'\cdot '+b+'+'+c+r'\cdot '+a,x*y+z*x),(a+'+'+b+'-'+c,x+y-z)],
                        '1.3.6.s3':[('('+a+'+'+b+'):'+c,(x+y)/z),(a+r'\cdot ('+b+'+'+c+')',x*(y+z)),('('+a+'-'+b+r')\cdot '+c,(x-y)*z),(a+':('+b+'+'+c+')',x/(y+z)),('('+a+'+'+b+r')\cdot ('+c+'+'+a+')',(x+y)*(z+x)),(a+'-('+b+'-'+c+')',x-y+z)]}
                    family=i%len(families[sid]);formula,q=families[sid][family]
                    if q<0:continue
                    # Decimal tasks have exact finite answers with at most six places.
                    d=q.denominator
                    for factor in (2,5):
                        while d%factor==0:d//=factor
                    if d!=1 or 10**6%q.denominator:continue
                if formula in seen:continue
                seen.add(formula);ident=f'kb:decimal-smooth:{sid}:{level}:{count}';count+=1
                cards[ident]={'id':ident,'bank_task_id':ident,'source':'knowledge_bank','skill_id':sid,'skill':{'1.3.3.s1':'Складывать десятичные дроби','1.3.3.s2':'Вычитать десятичные дроби','1.3.4.s1':'Умножать десятичные дроби','1.3.4.s2':'Делить десятичные дроби','1.3.6.s1':'Действия с десятичными дробями','1.3.6.s2':'Вычислять и оценивать результат','1.3.6.s3':'Десятичные дроби и скобки'}[sid], 'subtopic_id':sid.rsplit('.',1)[0],'subtopic':'Десятичные дроби','topic':'Десятичные дроби','difficulty':level,'statement':f'Вычисли ${formula}$.','answer':decimal(q),'answer_type':'number','requires_solution':False,'requires_graph':False,'workspace_type':'short','graph_spec':None,'oge_task_numbers':[6],'decimal_practice_only':True,'decimal_smooth':True,'decimal_operands':[str(x),str(y)],'expression_family':f'{sid}:{family}' if sid.startswith('1.3.6.') else sid,'solution':''}
                if count>=96:break
            if count<96:raise ValueError(f'Not enough distinct decimal tasks for {sid}:{level}')


def rank(card,previous,pool):
    # Authored old cards remain a fallback; new cards bridge the numeric steps.
    # Prefer different answers instead of endless variants of the same result.
    recent=[c for c in previous[-6:] if c['skill_id']==card['skill_id']]
    if card['skill_id']=='1.3.4.s1' and card.get('decimal_operands'):
        left,right=card['decimal_operands']
        return (not card.get('decimal_smooth',False),
                sum(c.get('decimal_operands',[None,None])[1]==right for c in recent[-3:]),
                sum(bool(set(c.get('decimal_operands',[])) & {left,right}) for c in recent[-2:]),
                sum(c['answer']==card['answer'] for c in recent),
                F(left).denominator==1,
                abs(F(left))>2 if card['difficulty']==1 else False,
                hashlib.sha256(('|'.join(c['id'] for c in recent)+'|'+card['id']).encode()).hexdigest())
    return (not card.get('decimal_smooth',False),sum(c.get('expression_family')==card.get('expression_family') for c in recent[-3:]),sum(c['answer']==card['answer'] for c in recent))
