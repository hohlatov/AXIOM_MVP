"""Deterministic arithmetic variants of knowledge-bank skills; never exam-bank tasks."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from math import gcd
from random import Random


def frac(a,b):return rf'\frac{{{a}}}{{{b}}}'
def mixed(w,a,b):return str(w)+frac(a,b)
def decimal(value):return format(Decimal(value.numerator)/Decimal(value.denominator),'f').replace('.',',')
def answer(value):return str(value.numerator) if value.denominator==1 else f'{value.numerator}/{value.denominator}'


def example(sid,level,rng):
    den=rng.randint(3,10 if level==1 else 24 if level==2 else 48)
    if sid=='fraction_meaning' and level==1:den=rng.randint(3,12)
    a=rng.randint(1,den-1);b=rng.randint(1,den-1)
    den2=den*rng.randint(2,3) if level==1 else rng.randint(3,24)
    c=rng.randint(1,den2-1)
    x,y=Fraction(a,den),Fraction(c,den2)
    left,right=frac(a,den),frac(c,den2)
    if sid=='fraction_meaning':
        if level==1:
            statement=f'Целое разделили на {den} равных частей и взяли {a}. Какую часть целого взяли?'
            total=den;taken=a
        elif level==2:
            left=den-a
            statement=f'Ленту разделили на {den} равных частей. Осталось {left} частей. Какую часть ленты использовали?'
            total=den;taken=a
        else:
            boxes=rng.randint(2,6);total=boxes*den;taken=rng.randint(1,total-1)
            statement=f'Всего коробок: {boxes}, в каждой по {den} одинаковых деталей. Взяли {taken} деталей. Какую часть всех деталей взяли?'
        return statement,answer(Fraction(taken,total)),{'answer_type':'number','variant_spec':{'kind':'part_whole','taken':taken,'total':total}}
    if sid in ('common_denominator','equivalent_fractions'):
        factor=rng.randint(2,4+level*3);new_den=den*factor;new_top=a*factor
        if sid=='common_denominator':
            return f'Приведи дробь ${frac(a,den)}$ к знаменателю {new_den}.',f'{new_top}/{new_den}',{'answer_type':'number','answer_kind':'target_denominator','target_denominator':new_den,'variant_spec':{'kind':'same_value','numerator':a,'denominator':den}}
        missing_top=bool(rng.randrange(2))
        if missing_top:formula=frac(a,den)+'='+frac('x',new_den);result=new_top
        else:formula=frac(a,den)+'='+frac(new_top,'x');result=new_den
        return f'Найди x, чтобы дроби были равны: ${formula}$.',str(result),{'answer_type':'number','variant_spec':{'kind':'missing_fraction_component','numerator':a,'denominator':den,'factor':factor,'missing_top':missing_top}}
    if sid=='proper_improper':
        if level==1:
            top=rng.randint(1,den*2)
            label='правильная' if top<den else 'неправильная'
            return f'Дробь ${frac(top,den)}$ правильная или неправильная? Напиши «правильная» или «неправильная».',label,{'answer_kind':'fraction_classification','answer_type':'text','variant_spec':{'numerator':top,'denominator':den}}
        if level==2:
            pairs=[(rng.randint(1,den*2),rng.randint(2,24)) for _ in range(4)]
            if len(set(pairs))!=4:return None
            proper=bool(rng.randrange(2));count=sum((n<d)==proper for n,d in pairs)
            listing=', '.join('$'+frac(n,d)+'$' for n,d in pairs)
            return ('Сколько '+('правильных' if proper else 'неправильных')+' дробей в списке '+listing+'?'),str(count),{'answer_type':'number','variant_spec':{'pairs':pairs,'count_proper':proper}}
        shift=rng.randint(1,den-2)
        count=bool(rng.randrange(2))
        formula=frac('n+'+str(shift),den)
        if count:
            statement=f'Сколько натуральных значений n делают дробь ${formula}$ правильной? Натуральные числа начинаются с 1.'
            result=den-shift-1
        else:
            statement=f'Найди наименьшее натуральное n, при котором дробь ${formula}$ неправильная.'
            result=den-shift
        return statement,str(result),{'answer_type':'number','variant_spec':{'shift':shift,'denominator':den,'count_proper':count}}
    if sid.startswith('1.3.'):
        scale=10**level
        x=Fraction(rng.randint(1,200),scale);y=Fraction(rng.randint(1,99),scale)
        left,right=decimal(x),decimal(y)
        if sid=='1.3.5.s1':return f'Запиши ${left}$ обыкновенной несократимой дробью.',answer(x)
        if sid=='1.3.5.s2':return f'Запиши ${frac(x.numerator,x.denominator)}$ десятичной дробью.',left
        if sid=='1.3.3.s1':formula=left+'+'+right;value=x+y
        elif sid=='1.3.3.s2':
            x,y=max(x,y),min(x,y);formula=decimal(x)+'-'+decimal(y);value=x-y
        elif sid=='1.3.4.s1':formula=left+r'\cdot '+right;value=x*y
        elif sid=='1.3.4.s2':formula=decimal(x*y)+r'\div '+right;value=x
        elif sid=='1.3.6.s1':formula=left+'+'+right+r'\cdot '+left;value=x+y*x
        elif sid=='1.3.6.s2':formula='('+left+'+'+right+r')\cdot '+left;value=(x+y)*x
        elif sid in ('1.3.4.s4','1.3.6.s3'):formula=decimal(x*y)+r'\div '+right+'+'+left+r'\cdot '+right;value=x+x*y
        elif sid=='1.3.3.s3':formula='('+left+'+'+right+')-'+right;value=x
        else:return None
        return f'Вычисли ${formula}$.',decimal(value)
    if sid=='fraction_reduction':
        factor=rng.randint(2,5+level*3)
        return f'Сократи дробь ${frac(a*factor,den*factor)}$.',answer(Fraction(a,den))
    if sid=='same_denominator':
        op=rng.choice(('+','-'))
        if op=='-':a,b=max(a,b),min(a,b)
        if a==b:return None
        formula=frac(a,den)+op+frac(b,den)
        value=Fraction(a+b if op=='+' else a-b,den)
        if level==3:
            extra=rng.randint(1,max(1,a-1))
            formula=frac(a,den)+'+'+frac(b,den)+'-'+frac(extra,den)
            value=Fraction(a+b-extra,den)
    elif sid=='different_denominators':
        if den==den2:return None
        op=rng.choice(('+','-'))
        if op=='-' and x<y:left,right=right,left;x,y=y,x
        formula=left+op+right;value=x+y if op=='+' else x-y
    elif sid in ('fraction_multiplication','fraction_division'):
        division=sid=='fraction_division'
        formula=left+(r'\div ' if division else r'\cdot ')+right
        value=x/y if division else x*y
    elif sid=='mixed_conversion':
        whole=rng.randint(1,4+level*3)
        if gcd(a,den)!=1:return None
        value=whole+Fraction(a,den)
        if rng.randrange(2):
            return f'Представь ${frac(value.numerator,value.denominator)}$ смешанным числом с правильной несократимой дробной частью.',f'{whole} {a}/{den}'
        return f'Переведи ${mixed(whole,a,den)}$ в неправильную дробь.',answer(value)
    elif sid in ('mixed_addition','mixed_subtraction','mixed_multiplication','mixed_division'):
        w,z=rng.randint(1,3+level),rng.randint(1,3+level)
        left,right=mixed(w,a,den),mixed(z,c,den2);x,y=w+x,z+y
        if sid=='mixed_subtraction' and x<y:left,right=right,left;x,y=y,x
        op={'mixed_addition':'+','mixed_subtraction':'-','mixed_multiplication':r'\cdot ','mixed_division':r'\div '}[sid]
        formula=left+op+right
        value={'mixed_addition':lambda:x+y,'mixed_subtraction':lambda:x-y,'mixed_multiplication':lambda:x*y,'mixed_division':lambda:x/y}[sid]()
    elif sid in ('order_of_operations','mixed_operations','fraction_expression_parentheses','complex_fraction_expression'):
        z=Fraction(b,den);third=frac(b,den)
        families={
            'order_of_operations':[
                (left+'+'+right+r'\cdot '+third,x+y*z),
                (left+r'\cdot '+right+'+'+third,x*y+z),
                (left+'+'+right+r'\div '+third,x+y/z),
                (left+r'\div '+right+r'\cdot '+third,x/y*z),
                (left+r'\cdot '+right+r'\div '+third,x*y/z),
                (left+'-'+right+r'\cdot '+third,x-y*z)],
            'fraction_expression_parentheses':[
                ('('+left+'+'+right+r')\div '+third,(x+y)/z),
                ('('+left+'-'+right+r')\cdot '+third,(x-y)*z),
                (left+r'\div ('+right+'+'+third+')',x/(y+z)),
                ('1-('+left+'-'+right+')',1-(x-y)),
                (left+r'\cdot (1-'+right+')',x*(1-y))],
            'mixed_operations':[
                ('('+left+'+'+right+r')\div ('+third+'+'+left+')',(x+y)/(z+x)),
                (left+'+'+right+r'\div '+third+'-'+left,y/z),
                ('('+left+'+'+right+r')\cdot '+third+'+'+right,(x+y)*z+y),
                (left+r'\div '+right+'-'+third+r'\cdot '+left,x/y-z*x),
                ('('+left+'+'+right+r')\cdot ('+third+'+'+left+')',(x+y)*(z+x))],
            'complex_fraction_expression':[
                (r'\frac{'+left+'+'+right+'}{'+third+'}',(x+y)/z),
                (r'\frac{'+left+'}{'+right+'+'+third+'}',x/(y+z)),
                ('2'+left+'-('+right+'+'+third+')',2+x-y-z),
                ('(1-'+left+r')\cdot ('+right+'+'+third+')',(1-x)*(y+z)),
                ('('+left+r'\div '+right+'+'+third+r')\cdot '+left,(x/y+z)*x)]}
        choices=[(i,f,v) for i,(f,v) in enumerate(families[sid]) if v>=0]
        family,formula,value=rng.choice(choices)
        return f'Вычисли ${formula}$.',answer(value),{'expression_family':f'{sid}:{family}'}
    else:return None
    return f'Вычисли ${formula}$.',answer(value)


def add_variants(cards,per_level=48):
    supported={'fraction_meaning','common_denominator','equivalent_fractions','proper_improper','fraction_reduction','1.3.3.s1','1.3.3.s2','1.3.3.s3','1.3.4.s1','1.3.4.s2','1.3.4.s4','1.3.5.s1','1.3.5.s2','1.3.6.s1','1.3.6.s2','1.3.6.s3','same_denominator','different_denominators','fraction_multiplication','fraction_division','mixed_conversion','mixed_addition','mixed_subtraction','mixed_multiplication','mixed_division','order_of_operations','mixed_operations','fraction_expression_parentheses','complex_fraction_expression'}
    bases={}
    seen={c['statement'] for c in cards.values()}
    for card in cards.values():
        if 6 in card['oge_task_numbers'] and card['skill_id'] in supported:
            bases.setdefault((card['skill_id'],card['difficulty']),card)
    for (sid,level),base in bases.items():
        rng=Random(f'knowledge-variants-v1:{sid}:{level}');count=0
        for _ in range(per_level*30):
            built=example(sid,level,rng)
            if not built or built[0] in seen:continue
            statement,result=built[:2];extra=built[2] if len(built)>2 else {};count+=1
            ident=f'kb:variant-v1:{sid}:{level}:{count}'
            card=deepcopy(base)
            card.update(id=ident,bank_task_id=ident,statement=statement,answer=result,solution='',requires_solution=False,
                        workspace_type='short',graph_spec=None,requires_graph=False,oge_task_numbers=[6],
                        derived_from=base['id'],variant_version=1)
            card.update(extra)
            cards[ident]=card;seen.add(statement)
            if count==per_level:break
