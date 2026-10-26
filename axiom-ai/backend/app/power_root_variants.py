"""Knowledge-card variants for the separate powers, roots and mixed routes."""
from copy import deepcopy
from fractions import Fraction
from random import Random
from math import isqrt
import sympy as s
from .practice_variants import frac,decimal


def pow_(a,n):return f'({a})^{{{n}}}'
def root(a):return rf'\sqrt{{{a}}}'
def rational(v):
    v=Fraction(v);return str(v.numerator) if v.denominator==1 else frac(v.numerator,v.denominator)
def scientific(v):
    v=Fraction(v);exp=0
    while abs(v)>=10:v/=10;exp+=1
    while abs(v)<1:v*=10;exp-=1
    return decimal(v)+r'\cdot '+pow_(10,exp)


def build_legacy(sid,level,rng):
    a=rng.randint(2,19) if level==1 else rng.randint(20*(level-1),20*level+9);b=rng.randint(2,12)
    m=rng.randint(2,4+level);n=rng.randint(1,4)
    meta={};form='scalar';statement=None
    if sid=='1.5.1.s1':f=pow_(a,m);value=a**m
    elif sid=='1.5.1.s2':
        f=r'\cdot '.join([str(a)]*m);statement=f'Запиши произведение ${f}$ в виде степени.';value=pow_(a,m);form='power'
    elif sid=='1.5.1.s3':f=pow_(-a,m);value=(-a)**m
    elif sid in ('1.5.1.s4','1.5.3.s4','1.6.1.s3'):
        if sid=='1.6.1.s3':
            f,g=root(a),root(b);left,right=s.sqrt(a),s.sqrt(b)
        else:
            e=-m if sid=='1.5.3.s4' else m;q=-n if sid=='1.5.3.s4' else n
            f,g=pow_(a,e),pow_(b,q);left,right=s.Rational(a)**e,s.Rational(b)**q
        value='=' if left==right else '<' if left<right else '>'
        return f'Сравни ${f}$ и ${g}$. Напиши знак <, > или =.',value,{'answer_kind':'comparison','comparison_left':f,'comparison_right':g,'required_form':'comparison'}
    elif sid=='1.5.2.s1':
        base=str(a) if level==1 else rng.choice(['a','b','c','x']);f=pow_(base,m)+r'\cdot '+pow_(base,n);value=pow_(base,m+n);form='power';statement=f'Запиши в виде степени: ${f}$.'
    elif sid=='1.5.2.s2':
        base=str(a) if level==1 else rng.choice(['a','b','c','x']);f=frac(pow_(base,m+n),pow_(base,n));value=pow_(base,m);form='power';statement=f'Запиши в виде степени: ${f}$.'+(f' Считай ${base}\\ne0$.' if not base.isdigit() else '')
    elif sid=='1.5.2.s3':
        base=str(a) if level==1 else rng.choice(['a','b','c','x']);f=pow_(pow_(base,m),n);value=pow_(base,m*n);form='power';statement=f'Запиши в виде степени: ${f}$.'
    elif sid=='1.5.2.s4':f=pow_(frac(a,b),n)+r'\cdot '+pow_(b,n);value=a**n
    elif sid in ('1.5.3.s1','1.5.3.s2'):
        base=str(a) if sid.endswith('s1') or level==1 else rng.choice(['a','b'] if level==2 else ['c','x']);m=rng.randint(1,6 if base.isdigit() else 24);f=pow_(base,-m);value=frac(1,pow_(base,m));form='no_negative_power'
        statement=f'Запиши без отрицательного показателя: ${f}$.'+(f' Считай ${base}\\ne0$.' if not base.isdigit() else '')
    elif sid=='1.5.3.s3':
        base=Fraction(rng.randint(11,99),10**level);f=pow_(decimal(base),-n);value=base**(-n)
    elif sid in ('1.5.4.s1','1.5.4.s2','1.5.4.s3'):
        coefficient=Fraction(rng.randint(11,99),10);exp=rng.choice([-1,1])*rng.randint(1,level+3);v=coefficient*Fraction(10)**exp
        if sid=='1.5.4.s1':statement=f'Запиши ${decimal(v)}$ в стандартном виде.';value=scientific(v);form='standard'
        elif sid=='1.5.4.s2':f=scientific(v);statement=f'Запиши ${f}$ в обычной записи.';value=v
        else:
            coefficient2=Fraction(rng.randint(11,50),10);exp2=rng.randint(1,4)
            f='('+scientific(v)+r')\cdot ('+scientific(coefficient2*Fraction(10)**exp2)+')'
            statement=f'Вычисли ${f}$. Ответ запиши в стандартном виде.';value=scientific(v*coefficient2*Fraction(10)**exp2);form='standard'
    elif sid=='1.6.1.s1':
        v=Fraction(rng.randint(2,40 if level==1 else 1000),rng.choice([1,10]) if level==1 else 10**level);f=root(decimal(v*v));value=v
    elif sid=='1.6.1.s4':
        v=Fraction(rng.randint(2,40 if level==1 else 1000),rng.choice([1,10]) if level==1 else 10**level);statement=f'Найди x, если $\\sqrt{{x}}={rational(v)}$.';value=v*v
    elif sid=='1.6.1.s2':
        k=rng.randint(1,10+level*10);rad=k*k+rng.randint(1,2*k)
        return f'Между какими соседними целыми числами находится ${root(rad)}$? Запиши два числа через точку с запятой.',f'{k};{k+1}',{'answer_kind':'integer_interval','interval':[k,k+1]}
    elif sid=='1.6.2.s1':f=root(str(a*a)+r'\cdot '+str(b*b));value=a*b
    elif sid=='1.6.2.s2':f=root(frac(a*a,b*b));value=Fraction(a,b)
    elif sid in ('1.6.2.s4','1.6.2.s3','1.6.3.s2','1.6.3.s1','1.6.3.s3'):
        rad=rng.choice([2,3,5,6,7,10,11,13]);c=rng.randint(1,a+b-1)
        if sid=='1.6.2.s4':f=root(a*a*rad);value=str(a)+root(rad);form='radical_out';statement=f'Полностью вынеси множитель из-под корня: ${f}$.'
        elif sid=='1.6.2.s3':f=str(a)+root(rad);value=root(a*a*rad);form='radical_in';statement=f'Внеси множитель под корень: ${f}$.'
        elif sid=='1.6.3.s2':f=str(a)+root(rad)+'+'+str(b)+root(rad)+'-'+str(c)+root(rad);value=str(a+b-c)+root(rad);form='radical_out'
        elif sid=='1.6.3.s1':f=root(a*a*rad)+'+'+root(b*b*rad);value=str(a+b)+root(rad);form='radical_out'
        else:f=frac(a,root(rad));value=frac(str(a)+root(rad),rad);form='rationalized';statement=f'Освободись от иррациональности в знаменателе: ${f}$.'
        if statement is None:statement=f'Упрости ${f}$.'
    elif sid=='1.6.3.s4':
        if level==1:f=root(a*a)+'+'+pow_(b,2);value=a+b*b
        elif level==2:
            rad=rng.choice([2,3,5,7]);f=pow_(str(a)+root(rad),2)+'-'+pow_(b,2);value=a*a*rad-b*b
        else:
            f=frac(pow_('('+root(a*a)+'+'+str(b)+')',2),a+b)+'-'+pow_(2,-n);value=Fraction(a+b)-Fraction(1,2**n)
    else:return None
    if statement is None:statement=f'Вычисли ${f}$.'
    if isinstance(value,(int,Fraction)):value=rational(value)
    return statement,str(value),{'required_form':form,**meta}


def add_legacy_variants(cards,per_level=48):
    bases={}
    for card in cards.values():
        if card['topic'] in ('Степени','Квадратные корни'):
            card['practice_branch']='mixed' if card['skill_id']=='1.6.3.s4' else 'powers' if card['topic']=='Степени' else 'roots'
            bases.setdefault((card['skill_id'],card['difficulty']),card)
    seen={c['statement'] for c in cards.values()}
    for (sid,level),base in bases.items():
        if sid=='1.5.4.s4':continue
        rng=Random(f'power-root-v1:{sid}:{level}');count=0
        for _ in range(per_level*120):
            value=build_legacy(sid,level,rng)
            if not value or value[0] in seen:continue
            statement,result,meta=value;count+=1;ident=f'kb:power-root-v1:{sid}:{level}:{count}'
            card=deepcopy(base);card.update(id=ident,bank_task_id=ident,statement=statement,answer=result,solution='',requires_solution=False,workspace_type='short',graph_spec=None,requires_graph=False,oge_task_numbers=[8],derived_from=base['id'],power_root_variant=1,**meta)
            cards[ident]=card;seen.add(statement)
            if count==per_level:break


def build(sid,level,rng):
    """Complexity grows through operations, not through unwieldy integers."""
    a=rng.randint(2,4+level);b=rng.randint(2,5+level)
    m=rng.randint(2,2+level);n=rng.randint(1,3)
    form='scalar';statement=None;meta={}
    if sid=='1.5.1.s1':
        if level<3:a=rng.randint(2,10) if level==1 else rng.randint(11,15);m=2
        else:a=rng.randint(2,10);m=rng.choice([3,4])
        f=pow_(a,m);value=a**m
    elif sid=='1.5.1.s2':f=r'\cdot '.join([str(a)]*(2 if level==1 else level+1));value=pow_(a,2 if level==1 else level+1);form='power';statement=f'Запиши произведение ${f}$ в виде степени.'
    elif sid=='1.5.1.s3':f=pow_(-a,m);value=(-a)**m
    elif sid in ('1.5.1.s4','1.5.3.s4','1.6.1.s3'):
        if sid=='1.6.1.s3':f,g=root(rng.randint(2,30)),root(rng.randint(2,30))
        else:f,g=pow_(a,-m if sid=='1.5.3.s4' else m),pow_(b,-n if sid=='1.5.3.s4' else n)
        from .power_root_math import parse
        left,right=parse(f)[0],parse(g)[0];value='=' if left==right else '<' if left<right else '>'
        return f'Сравни ${f}$ и ${g}$. Напиши знак <, > или =.',value,{'answer_kind':'comparison','comparison_left':f,'comparison_right':g,'required_form':'comparison'}
    elif sid in ('1.5.2.s1','1.5.2.s2','1.5.2.s3'):
        if level==3:m=rng.randint(4,6);n=rng.randint(2,4)
        base=str(a) if level==1 else rng.choice(['a','b','c','x'])
        if sid.endswith('s1'):f=pow_(base,m)+r'\cdot '+pow_(base,n);value=pow_(base,m+n)
        elif sid.endswith('s2'):f=frac(pow_(base,m+n),pow_(base,n));value=pow_(base,m)
        else:f=pow_(pow_(base,m),n);value=pow_(base,m*n)
        form='power';statement=f'Запиши в виде степени: ${f}$.'+(f' Считай ${base}\\ne0$.' if sid.endswith('s2') and not base.isdigit() else '')
    elif sid=='1.5.2.s4':f=pow_(frac(a,b),n)+r'\cdot '+pow_(b,n);value=a**n
    elif sid in ('1.5.3.s1','1.5.3.s2'):
        base=str(a) if sid.endswith('s1') or level==1 else rng.choice(['a','b','c','x']);m=rng.randint(1,3+level)
        f=pow_(base,-m)
        if sid=='1.5.3.s1':value=Fraction(1,int(base)**m);statement=f'Вычисли ${f}$.'
        else:value=frac(1,pow_(base,m));form='no_negative_power';statement=f'Запиши без отрицательного показателя: ${f}$.'+(f' Считай ${base}\\ne0$.' if not base.isdigit() else '')
    elif sid=='1.5.3.s3':
        choices=([Fraction(1,2),Fraction(1,5),Fraction(1,10)] if level==1 else [Fraction(1,4),Fraction(2,5),Fraction(3,4),Fraction(4,5),Fraction(3,2),Fraction(5,2)]);base=rng.choice(choices);n=rng.randint(1,2) if level<3 else 3;f=pow_(decimal(base),-n);value=base**(-n)
    elif sid.startswith('1.5.4.'):
        coefficient=Fraction(rng.randint(11,95),10);exp=rng.choice([-1,1])*rng.randint(1,min(5,level+2));v=coefficient*Fraction(10)**exp
        if sid.endswith('s1'):statement=f'Запиши ${decimal(v)}$ в стандартном виде.';value=scientific(v);form='standard'
        elif sid.endswith('s2'):f=scientific(v);statement=f'Запиши ${f}$ в обычной записи.';value=v
        elif sid.endswith('s3'):
            c=Fraction(rng.randint(11,40),10);e=rng.randint(1,2)
            f='('+scientific(v)+r')\cdot ('+scientific(c*Fraction(10)**e)+')';value=scientific(v*c*Fraction(10)**e);form='standard';statement=f'Вычисли ${f}$. Ответ запиши в стандартном виде.'
        else:return None
    elif sid=='1.6.1.s1':
        v=Fraction(rng.randint(2,10)) if level==1 else Fraction(rng.randint(11,15)) if level==2 else Fraction(rng.randint(1,15),10)
        f=root(decimal(v*v));value=v
    elif sid=='1.6.1.s4':
        v=Fraction(rng.randint(2,10)) if level==1 else Fraction(rng.randint(11,15)) if level==2 else Fraction(rng.randint(1,15),10);statement=f'Найди x, если $\\sqrt{{x}}={rational(v)}$.';value=v*v
    elif sid=='1.6.1.s2':
        k=rng.randint(1,6+level*2);rad=k*k+rng.randint(1,2*k)
        return f'Между какими соседними целыми числами находится ${root(rad)}$? Запиши два числа через точку с запятой.',f'{k};{k+1}',{'answer_kind':'integer_interval','interval':[k,k+1]}
    elif sid=='1.6.2.s1':f=root(str(a*a)+r'\cdot '+str(b*b));value=a*b
    elif sid=='1.6.2.s2':f=root(frac(a*a,b*b));value=Fraction(a,b)
    elif sid in ('1.6.2.s4','1.6.2.s3','1.6.3.s2','1.6.3.s1','1.6.3.s3'):
        rad=rng.choice([2,3,5,6,7]);c=rng.randint(1,a+b-1)
        if sid=='1.6.2.s4':f=root(a*a*rad);value=str(a)+root(rad);form='radical_out';statement=f'Полностью вынеси множитель из-под корня: ${f}$.'
        elif sid=='1.6.2.s3':f=str(a)+root(rad);value=root(a*a*rad);form='radical_in';statement=f'Внеси множитель под корень: ${f}$.'
        elif sid=='1.6.3.s2':f=str(a)+root(rad)+'+'+str(b)+root(rad)+'-'+str(c)+root(rad);value=str(a+b-c)+root(rad);form='radical_out'
        elif sid=='1.6.3.s1':f=root(a*a*rad)+'+'+root(b*b*rad);value=str(a+b)+root(rad);form='radical_out'
        else:f=frac(a,root(rad));value=frac(str(a)+root(rad),rad);form='rationalized';statement=f'Освободись от иррациональности в знаменателе: ${f}$.'
        if statement is None:statement=f'Упрости ${f}$.'
    elif sid=='1.6.3.s4':
        if level==1:f=root(a*a)+'+'+pow_(b,2);value=a+b*b
        elif level==2:
            rad=rng.choice([2,3,5]);f=pow_(str(a)+root(rad),2)+'-'+pow_(b,2);value=a*a*rad-b*b
        else:f=frac(pow_('('+root(a*a)+'+'+str(b)+')',2),a+b)+'-'+pow_(2,-n);value=Fraction(a+b)-Fraction(1,2**n)
    else:return None
    if statement is None:statement=f'Вычисли ${f}$.'
    if isinstance(value,(int,Fraction)):value=rational(value)
    return statement,str(value),{'required_form':form,**meta}


def add_power_root_variants(cards,per_level=48):
    from .power_root_limits import allowed,REVISION
    # Keep old IDs/answers for checks and signed progress, but never select them.
    add_legacy_variants(cards,per_level)
    bases={}
    for card in cards.values():
        if card['topic'] not in ('Степени','Квадратные корни'):continue
        card['practice_revision']=REVISION
        card['practice_enabled']=not card.get('power_root_variant') and allowed(card)
        if not card.get('power_root_variant'):bases.setdefault((card['skill_id'],card['difficulty']),card)
    seen={c['statement'] for c in cards.values() if c.get('practice_enabled')}
    for (sid,level),base in sorted(bases.items()):
        if sid=='1.5.4.s4':continue
        rng=Random(f'power-root-v2:{sid}:{level}');count=0
        for _ in range(1600):
            spec=build(sid,level,rng)
            if not spec or spec[0] in seen:continue
            statement,result,meta=spec
            card=deepcopy(base);card.update(statement=statement,answer=result,solution='',requires_solution=False,workspace_type='short',graph_spec=None,requires_graph=False,oge_task_numbers=[8],power_root_variant=2,practice_enabled=True,**meta)
            if not allowed(card):continue
            count+=1;ident=f'kb:power-root-v2:{sid}:{level}:{count}'
            card.update(id=ident,bank_task_id=ident,derived_from=base['id']);cards[ident]=card;seen.add(statement)
            if count==per_level:break
    # Recognise the two parts before practising computation. Preserve older
    # cards for saved checks, but select only these unambiguous pair questions.
    parts_base=next(c for c in cards.values() if c['skill_id']=='1.5.1.s2')
    for c in cards.values():
        if c['skill_id']=='1.5.1.s2':c['practice_enabled']=False
    for level in (1,2,3):
        for i in range(9 if level==3 else 18):
            base=str(2+i%6) if level==1 else str(-(2+i%6)) if level==2 else frac(1+i%3,4+i%3)
            exponent=2+i//3 if level==3 else 2+i//6
            f=pow_(base,exponent)
            ident=f'kb:power-parts-v3:{level}:{i}'
            card=deepcopy(parts_base)
            card.update(id=ident,bank_task_id=ident,statement=f'В записи ${f}$ определи число, которое возводят в степень, и его степень. Запиши число и степень через точку с запятой. Вычислять значение не нужно.',
                answer=base+';'+str(exponent),answer_kind='power_parts',power_base=base,power_exponent=exponent,skill='Определять число и степень',difficulty=level,
                required_form='power_parts',solution='',requires_solution=False,workspace_type='short',graph_spec=None,requires_graph=False,oge_task_numbers=[8],power_root_variant=3,practice_enabled=True,practice_revision=REVISION)
            if allowed(card):cards[ident]=card
