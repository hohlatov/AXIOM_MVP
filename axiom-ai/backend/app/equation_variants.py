"""Small, deterministic practice variations of existing equation skills."""
from copy import deepcopy
from fractions import Fraction
import random
import re
import sympy as s
from .equation_math import polynomial,roots,equation

REVISION='equations-v1'
LINEAR=['3.1.1.s1','3.1.1.s3','3.1.1.s2','3.1.2.s1','3.1.1.s4','3.1.2.s2','3.1.2.s3','3.1.2.s4']
QUADRATIC=['3.2.1.s2','3.2.1.s4','3.2.1.s3','3.2.1.zero_product','3.2.2.s1','3.2.2.s3','3.2.2.s2','3.2.3.s2','3.2.2.s4']

def tex(v):return s.latex(s.Rational(v))
def tidy(v):return v.replace('+ -','- ').replace('- -','+ ')
def form(a,b,c):
    out=('x^{2}' if a==1 else '-x^{2}' if a==-1 else f'{a}x^{{2}}') if a else ''
    if b:out+=(' + ' if out and b>0 else ' - ' if b<0 else '')+('' if abs(b)==1 else str(abs(b)))+'x'
    if c:out+=(' + ' if out and c>0 else ' - ' if c<0 else '')+str(abs(c))
    return out or '0'

def build(sid,level,rng,index):
    r=rng.choice([i for i in range(-3-level,4+level) if i]);a=rng.randint(2,3+level);b=rng.choice([v for v in range(1,4+level) if v!=a])
    mode='roots';prefix='Реши уравнение';suffix='.'
    if sid=='3.1.1.s1':
        if level==1:eq=f'x + {b} = {r+b}' if index%2 else f'{a}x = {a*r}'
        else:eq=f'{-a if index%2 else a}x + {b} = {(-a if index%2 else a)*r+b}'
    elif sid=='3.1.1.s3':eq=f'{a+b}x + {b} = {b}x + {a*r+b}'
    elif sid=='3.1.1.s2':eq=f'{a}(x + {b}) = {a*(r+b)}' if level==1 else f'{a}(x - {b}) = {b}x + {(a-b)*r-a*b}' if a!=b else f'-{a}(x - {b}) = {-a*(r-b)}'
    elif sid=='3.1.2.s1':eq=f'{a}(x + {b}) + {b}x = {(a+b)*r+a*b}' if level==1 else f'{a}(x + {b}) - {b}(x - {a}) = {(a-b)*r+2*a*b}'
    elif sid in ('3.1.1.s4','3.1.2.s2'):
        d=rng.choice([2,3,4,5]);e=rng.choice([2,3,4])
        if sid=='3.1.1.s4':eq=rf'\frac{{{a}x}}{{{d}}} + {b} = {tex(Fraction(a*r,d)+b)}'
        elif level==1:eq=rf'\frac{{x + {b}}}{{{d}}} = {tex(Fraction(r+b,d))}'
        else:eq=rf'\frac{{x + {b}}}{{{d}}} + \frac{{x - {a}}}{{{e}}} = {tex(Fraction(r+b,d)+Fraction(r-a,e))}'
    elif sid=='3.1.2.s3':eq=f'{a}(x + {b}) = {a}x + {a*b+(index%2)}'
    elif sid=='3.1.2.s4':
        eq=f'{a}x + {b} = {a*r+b}';mode='check';candidate=r if index%2 else r+1
        prefix=f'Проверь, является ли число ${candidate}$ корнем уравнения';suffix=' Ответь «да» или «нет».'
    elif sid=='3.2.1.s1':eq=f'{a if index%2 else -a}x^2 = 0'
    elif sid in ('3.2.1.s2','3.2.1.s4'):
        k=abs(r);coef=1 if level==1 else a
        eq=f'{form(coef,0,-coef*k*k)} = 0'
        if sid=='3.2.1.s4' and index%3==0:eq=f'{form(coef,0,coef*k*k)} = 0'
    elif sid=='3.2.1.s3':eq=f'{form(1 if level==1 else a,r,0)} = 0'
    elif sid=='3.2.1.zero_product':eq=f'(x + {r})(x - {b}) = 0' if level==1 else f'({a}x + {r})(x - {b}) = 0'
    else:
        r2=rng.choice([i for i in range(-3-level,4+level) if i]);coef=1 if level==1 or sid=='3.2.3.s2' else rng.choice([1,2,3])
        eq=f'{form(coef,-coef*(r+r2),coef*r*r2)} = 0'
        if sid=='3.2.2.s1':mode='discriminant';prefix='Найди дискриминант уравнения'
        elif sid=='3.2.2.s3':
            mode='count';prefix='Сколько корней у уравнения';suffix='?'
            if index%3==0:eq=f'{form(coef,2*coef*b,coef*b*b+1)} = 0'
            elif index%3==1:eq=f'{form(coef,-2*coef*b,coef*b*b)} = 0'
        elif sid=='3.2.3.s2':prefix='Найди корни подбором'
        elif sid=='3.2.2.s4':
            mode='check';candidate=r if index%2 else r+Fraction(1,2)
            prefix=f'Проверь, является ли число ${tex(candidate)}$ корнем уравнения';suffix=' Ответь «да» или «нет».'
    eq=tidy(eq)
    p=polynomial(eq);values=roots(eq)
    if mode=='check':answer='да' if values=='all' or s.Rational(candidate) in values else 'нет'
    elif mode=='count':answer=str(len(values))
    elif mode=='discriminant':
        aa,bb,cc=p.all_coeffs();answer=str(bb*bb-4*aa*cc)
    else:answer='любое число' if values=='all' else 'корней нет' if not values else '; '.join(tex(v) for v in values)
    return {'statement':f'{prefix} ${eq}${suffix}','equation':eq,'answer':answer,'equation_mode':mode,'candidate':str(candidate) if mode=='check' else None}

def add_equation_variants(cards):
    templates={}
    for card in list(cards.values()):
        if 9 not in card['oge_task_numbers']:continue
        if not card['subtopic_id'].startswith(('3.1.','3.2.')):
            card['oge_task_numbers']=[n for n in card['oge_task_numbers'] if n!=9];continue
        card['practice_revision']=REVISION
        templates.setdefault(card['skill_id'],card)
        # Keep authored cards whose objective can be checked exactly. Complex
        # authored explanations stay in the knowledge bank for other lessons.
        eq=equation(card)
        enabled=False
        if eq and card['skill_id'] in LINEAR+QUADRATIC:
            try:
                p=polynomial(eq)
                enabled=all(abs(v)<=200 for v in p.all_coeffs()) and not re.search(r'объясн|исправ|ученик|докаж',card['statement'],re.I)
                from .equation_math import answer_values,text_class
                if text_class(card['answer']) not in ('all','none','да','нет'):answer_values(card['answer'])
            except (ValueError,TypeError,SyntaxError,ZeroDivisionError):enabled=False
        card['equation_practice_enabled']=enabled and (card['skill_id']!='3.2.1.s1' or card['difficulty']==1)
        card['equation_mode']='discriminant' if 'дискриминант' in card['statement'].lower() else 'count' if card['skill_id']=='3.2.2.s3' or re.search(r'число корней|сколько корней',card['statement'],re.I) else 'check' if 'является ли' in card['statement'].lower() else 'roots'
    for sid in LINEAR+['3.2.1.s1']+QUADRATIC:
        template=templates[sid]
        for level in ((1,) if sid=='3.2.1.s1' else (1,2,3)):
            seen=set();rng=random.Random(f'{REVISION}:{sid}:{level}');count=0
            for i in range(1000):
                values=build(sid,level,rng,i)
                if values['statement'] in seen:continue
                seen.add(values['statement']);count+=1
                card=deepcopy(template);ident=f'kb:equations-v1:{sid}:{level}:{count}'
                card.update(values);card.update(id=ident,bank_task_id=ident,difficulty=level,requires_solution=False,requires_graph=False,graph_spec=None,workspace_type='short',equation_variant=1,equation_practice_enabled=True,practice_revision=REVISION,answer_type='text' if values['equation_mode']=='check' else 'number_set',solution='',diagnostic={})
                cards[ident]=card
                if count>=18:break
