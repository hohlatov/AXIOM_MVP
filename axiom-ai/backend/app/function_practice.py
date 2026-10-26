"""Exact independent practice for OGE 11. Exam variants remain untouched."""
from copy import deepcopy
from fractions import Fraction as F
import math
import re

REVISION='function-path-v1'
STAGES=[('5.4.2.s1','Чтение координат'),('5.1.1.s1','Значение по формуле'),('graph_family','Узнаём графики'),('linear_slope_sign','Знак k'),('linear_intercept','Знак b'),('5.2.1.s1','Знаки k и b'),('5.2.2.s4','Формула прямой'),('5.3.1.s1','Ветви параболы'),('quadratic_signs','Знаки a и c'),('5.3.2.s4','Формула параболы'),('5.4.1.s4','Гипербола'),('graph_shift_formula','Корень и модуль'),('graph_formula_match','Смешанные графики')]
SUB={'5.4.2.s1':'5.4.2','5.1.1.s1':'5.1.1','graph_family':'5.4.2','linear_slope_sign':'5.2.1','linear_intercept':'5.2.1','5.2.1.s1':'5.2.1','5.2.2.s4':'5.2.2','5.3.1.s1':'5.3.1','quadratic_signs':'5.3.2','5.3.2.s4':'5.3.2','5.4.1.s4':'5.4.1','graph_shift_formula':'5.4.2','graph_formula_match':'5.4.2'}
FAMILIES={'linear':'прямая','quadratic':'парабола','inverse':'гипербола','sqrt':'график квадратного корня','abs':'график модуля'}


def fmt(value):
    value=F(value)
    if value.denominator==1:return str(value.numerator)
    return rf'\dfrac{{{value.numerator}}}{{{value.denominator}}}'


def model(family,a=1,h=0,v=0):return {'family':family,'a':F(a),'h':F(h),'v':F(v)}

def value(m,x):
    a,h,v=(m[k] for k in ('a','h','v'));x=F(x)
    if m['family']=='linear':return a*x+v
    if m['family']=='quadratic':return a*(x-h)**2+v
    if m['family']=='inverse':return a/x
    if m['family']=='abs':return a*abs(x-h)+v
    if x<h:raise ValueError('Корень вне области определения')
    return float(a)*math.sqrt(float(x-h))+float(v)


def formula(m,expanded=False):
    a,h,v=(m[k] for k in ('a','h','v'));family=m['family']
    shift='x' if h==0 else f'(x-{fmt(h)})' if h>0 else f'(x+{fmt(-h)})'
    coef='' if a==1 else '-' if a==-1 else fmt(a)
    tail='' if v==0 else '+'+fmt(v) if v>0 else '-'+fmt(-v)
    if family=='linear':return fmt(v) if a==0 else coef+'x'+tail
    if family=='quadratic':
        if expanded:
            b=-2*a*h;c=a*h*h+v
            middle='' if b==0 else ('+' if b>0 else '-')+('' if abs(b)==1 else fmt(abs(b)))+'x'
            end='' if c==0 else ('+' if c>0 else '-')+fmt(abs(c))
            return coef+'x^2'+middle+end
        return coef+shift+'^2'+tail
    if family=='inverse':return rf'\dfrac{{{a.numerator}}}{{{a.denominator}x}}' if a.denominator!=1 else rf'\dfrac{{{fmt(a)}}}{{x}}'
    if family=='abs':return coef+r'\left|'+shift+r'\right|'+tail
    inside='x' if h==0 else f'x-{fmt(h)}' if h>0 else f'x+{fmt(-h)}'
    return coef+rf'\sqrt{{{inside}}}'+tail


def spec(m=None,points=(),grid=True):
    elements=[]
    if m:
        a,h,v=(float(m[k]) for k in ('a','h','v'));family=m['family']
        core={'linear':f'{a}*x+{v}','quadratic':f'{a}*(x-({h}))**2+({v})','inverse':f'{a}/x','sqrt':f'{a}*sqrt(x-({h}))+({v})','abs':f'{a}*abs(x-({h}))+({v})'}[family]
        item={'kind':'function','expr':core}
        if family=='sqrt':item['domain']=[h,6]
        elements.append(item)
        if family in ('sqrt','abs'):elements.append({'kind':'point','x':h,'y':v,'label':''})
    elements += [{'kind':'point','x':float(x),'y':float(y),'label':name} for x,y,name in points]
    return {'type':'cartesian','x_range':[-6,6],'y_range':[-6,6],'square':True,'grid':grid,'elements':elements,'description':'Координатная плоскость. Оси x и y; одна клетка соответствует единице.'}


def choose(text,options,target,i):
    assert len(set(options))==len(options) and target in options
    j=i%len(options);options=options[j:]+options[:j]
    return text+' В ответ запиши номер варианта.\n\n'+'\n\n'.join(f'{k}) {s}' for k,s in enumerate(options,1)),str(options.index(target)+1),options


def signs(a):return '>' if a>0 else '<' if a<0 else '='


def serial(m):return {k:str(v) if k!='family' else v for k,v in m.items()}


def add_variants(cards):
    for c in cards.values():
        if 11 in c['oge_task_numbers']:c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=11]
    seen=set()
    def add(sid,level,i,text,answer,graph=None,kind='number',m=None,**meta):
        key=(sid,level,text,str(graph))
        if key in seen:return
        seen.add(key);ident=f'kb:{SUB[sid]}:P11-{sid}-{level}-{i}'
        cards[ident]={'id':ident,'bank_task_id':ident,'source':'knowledge_bank','skill_id':sid,'skill':dict(STAGES)[sid],'subtopic_id':SUB[sid],'subtopic':dict(STAGES)[sid],
         'topic':'Функции и графики','difficulty':level,'statement':text,'answer':str(answer),'answer_type':'text' if kind=='sign' else 'number','requires_solution':False,'requires_graph':False,'workspace_type':'short','graph_spec':graph,'oge_task_numbers':[11],
         'practice_revision':REVISION,'function_practice':True,'function_kind':kind,'function_model':serial(m) if m else None,'solution':'','function_family':m['family'] if m else 'points',**meta}
    for level in (1,2,3):
        for i in range(24):
            # Read one coordinate; the point label does not print the answer.
            x=F(1+i%4)*(1 if level==1 or i%2 else -1);y=F(1+(i//2)%4)*(1 if level==1 or i%3 else -1)
            if level==3:x/=2;y/=2
            axis='x' if i%2==0 else 'y'
            add('5.4.2.s1',level,i,f'На рисунке отмечена точка $A$. Найди её координату по оси ${axis}$.',x if axis=='x' else y,spec(points=[(x,y,'A')]),coordinate_axis=axis,point=[str(x),str(y)])
            # Substitution, then membership, independent of exam tasks.
            a=F(1+i%3)*(1 if level==1 or i%2 else -1);v=F(i%5-2);x0=F(1+i%4) if level==1 else F(i%7-3)
            m=model('linear',a,v=v) if level<3 else model('quadratic',1 if i%2 else -1,v=v)
            result=value(m,x0)
            add('5.1.1.s1',level,i,f'Функция задана формулой $y={formula(m)}$. Найди $y$, если $x={fmt(x0)}$.',result,m=m,input_x=str(x0))
            # Recognise shapes before coefficients.
            family=list(FAMILIES)[i% (3 if level==1 else 5)]
            m=model(family,1 if i%2 else -1,h=0 if level==1 or family in ('linear','inverse') else i%3-1,v=0 if level==1 or family=='inverse' else i%3-1)
            text,ans,opts=choose('Как называется график на рисунке?',list(FAMILIES.values()),FAMILIES[family],i//3)
            add('graph_family',level,i,text,ans,spec(m),m=m,options=opts,target_option=FAMILIES[family])
            # k and b separately, then together.
            a=F(1+i%3)*(1 if i%2 else -1)
            if level==3:a/=2
            v=F(0 if level==1 else i%7-3);m=model('linear',0 if level>1 and i%12==0 else a,v=v)
            add('linear_slope_sign',level,i,'На рисунке график $y=kx+b$. Определи знак $k$. Запиши $>$, $<$ или $=$ для сравнения $k$ с нулём.',signs(m['a']),spec(m),kind='sign',m=m)
            m=model('linear',a,v=F(i%7-3))
            add('linear_intercept',level,i,'На рисунке график $y=kx+b$. Определи знак $b$. Запиши $>$, $<$ или $=$ для сравнения $b$ с нулём.',signs(m['v']),spec(m),kind='sign',m=m)
            combinations=[('>','>'),('>','<'),('<','>'),('<','<'),('>','='),('<','='),('=','>'),('=','<'),('=','=')]
            ks,bs=combinations[i%9]
            magnitude=F(1 if level==1 else 1+(i//9)%3,2 if level==3 else 1)
            k=0 if ks=='=' else magnitude*(1 if ks=='>' else -1)
            b=0 if bs=='=' else F(1+(i//3)%3)*(1 if bs=='>' else -1)
            m=model('linear',k,v=b)
            target=f'$k{ks}0,\\ b{bs}0$'
            distractors=[pair for pair in combinations if pair!=(ks,bs)]
            start=(i//9)%len(distractors)
            pairs=[(ks,bs)]+(distractors[start:]+distractors[:start])[:3]
            options=[f'$k{q}0,\\ b{r}0$' for q,r in pairs]
            text,ans,opts=choose('Определи знаки $k$ и $b$ у прямой $y=kx+b$.',options,target,i)
            add('5.2.1.s1',level,i,text,ans,spec(m),m=m,options=opts,target_option=target)
            def match(sid,m,idx,prompt):
                family=m['family'];aa,hh,vv=(m[k] for k in ('a','h','v'))
                if sid=='graph_formula_match':
                    alternatives=[model(f,aa if f!='sqrt' else 1,hh if f not in ('linear','inverse') else 0,vv if f!='inverse' else 0) for f in FAMILIES if f!=family][:3]
                else:
                    alternatives=[model(family,-aa,hh,vv),model(family,aa,hh,vv+1 if family!='inverse' else 0),model(family,aa*2,hh,vv)]
                    if family=='inverse':
                        alternatives[1]=model(family,aa+1 if aa>0 else aa-1)
                        alternatives[2]=model(family,aa+2 if aa>0 else aa-2)
                    if family in ('sqrt','abs') and level>1:alternatives[1]=model(family,aa,hh+1,vv)
                if family=='linear' and aa==0:
                    alternatives=[model('linear',1,v=vv),model('linear',-1,v=vv),model('linear',0,v=vv+1)]
                formulas=[formula(z,expanded=level==3) for z in [m,*alternatives]]
                if len(set(formulas))<4:return
                options=[f'$y={f}$' for f in formulas]
                text,ans,opts=choose(prompt,options,options[0],idx)
                add(sid,level,idx,text,ans,spec(m),m=m,options=opts,target_option=options[0],option_models=[serial(z) for z in ([m,*alternatives][idx%4:]+[m,*alternatives][:idx%4])])
            slopes={1:[1,-1,2,-2,0],2:[2,-2,3,-3,0,1,-1],3:[F(1,2),F(-1,2),F(3,2),F(-3,2),2,-3,0]}[level]
            m=model('linear',slopes[i%len(slopes)],v=[0,1,-1,2,-2,3,-3][(i//len(slopes)+i)%7])
            match('5.2.2.s4',m,i,'Какая формула задаёт прямую на рисунке?')
            a=F(1+(i//4)%2,2 if level==3 else 1)*(1 if i%2 else -1);h=F(0 if level==1 else i%3-1 if level==2 else [-2,-1,1,2][i%4]);v=F((1+(i//6)%2)*(1 if (i//2)%2 else -1));m=model('quadratic',a,h,v)
            add('5.3.1.s1',level,i,'На рисунке парабола $y=ax^2+bx+c$. Определи знак $a$. Запиши $>$ или $<$ для сравнения $a$ с нулём.',signs(m['a']),spec(m),kind='sign',m=m)
            c=value(m,0)
            if c!=0:
                options=[f'$a{s}0,\\ c{t}0$' for s,t in [('>','>'),('>','<'),('<','>'),('<','<')]]
                text,ans,opts=choose('Определи знаки $a$ и $c$ у параболы $y=ax^2+bx+c$.',options,f'$a{signs(a)}0,\\ c{signs(c)}0$',i//3)
                add('quadratic_signs',level,i,text,ans,spec(m),m=m,options=opts,target_option=opts[int(ans)-1])
            match('5.3.2.s4',m,i,'Какая формула задаёт параболу на рисунке?')
            m=model('inverse',F(1+(i//2)%4,2 if level==3 else 1)*(1 if i%2 else -1));match('5.4.1.s4',m,i,'Какая формула задаёт гиперболу на рисунке?')
            family='sqrt' if i%2 else 'abs';m=model(family,1 if i%3 else -1,h=0 if level==1 else i%5-2,v=0 if level==1 else i%3-1)
            match('graph_shift_formula',m,i,'Какая формула соответствует графику на рисунке?')
            family=list(FAMILIES)[i%5];m=model(family,1 if i%3 else -1,h=0 if level==1 or family in ('linear','inverse') else i%3-1,v=0 if family=='inverse' else i%3-1)
            match('graph_formula_match',m,i,'Выбери формулу функции по её графику.')


def check(card,answer,solution=''):
    from .practice_math import number
    raw=answer.strip().strip('$')
    if card['function_kind']=='sign':correct=raw.replace('＜','<').replace('＞','>').replace(r'\lt','<').replace(r'\gt','>')==card['answer']
    else:
        raw=re.sub(r'^(?:вариант|номер)\s*','',raw,flags=re.I)
        try:correct=number(raw)==number(card['answer'])
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    if correct and solution.strip():
        from .practice_hint_steps import first_error
        if first_error(solution)[0]:return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в записи решения есть ошибка.'}
    return {'correct':correct,'assessment':'correct' if correct else 'incorrect','verdict':'Верно!' if correct else 'Пока неверно. Проверь график и запись решения.'}


def rank(card,previous,pool):
    recent=[c for c in previous[-6:] if c.get('function_practice')]
    stage_recent=[c for c in previous if c.get('skill_id')==card['skill_id']]
    case_penalty=0
    if card['skill_id']=='5.2.1.s1':
        m=card['function_model'];zeros=sum(F(m[key])==0 for key in ('a','v'))
        case_penalty=zeros!=len(stage_recent)%3
    slope_repeats=0
    if card['skill_id']=='5.2.2.s4':
        slope_repeats=sum(F(c['function_model']['a'])==F(card['function_model']['a']) for c in stage_recent[-4:])
    return (case_penalty,slope_repeats,sum(c.get('function_model')==card.get('function_model') for c in recent) if card.get('function_model') else 0,sum(c['answer']==card['answer'] for c in recent),sum(c.get('function_family')==card.get('function_family') for c in recent[-3:]))
