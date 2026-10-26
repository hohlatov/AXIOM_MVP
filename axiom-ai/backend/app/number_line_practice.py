"""Exact independent practice for OGE 7, with reproducible mathematical figures."""
from fractions import Fraction as F
import math
import re

REVISION='number-line-path-v3-point-comparison'
STAGES=[('coordinate_from_position','Координата точки'),('number_line_compare','Сравнение чисел'),('1.3.5.s4','Дроби на прямой'),('distance_to_zero','Расстояние до нуля'),('1.6.1.s2','Корни на прямой'),('number_line_intervals','Числа в промежутке'),('number_line_signs','Знак выражения'),('number_line_statements','Утверждения по рисунку')]
SUBTOPICS={'1.3.5.s4':'1.3.5','1.6.1.s2':'1.6.1'}


def fmt(value):
    value=F(value)
    if value.denominator==1:return str(value.numerator)
    if value.denominator in (2,5,10,20,25,50,100):return str(float(value)).rstrip('0').rstrip('.').replace('.',',')
    return rf'\dfrac{{{value.numerator}}}{{{value.denominator}}}'


def axis(lo,hi,step=1,points=(),labels=None,shading=()):
    lo,hi,step=map(F,(lo,hi,step));n=int((hi-lo)/step)
    assert 0<n<=60 and lo+n*step==hi
    ticks=[]
    for i in range(n+1):
        value=lo+i*step
        label=str(float(value)).rstrip('0').rstrip('.') if value.denominator!=1 else str(value.numerator)
        ticks.append({'x':float(value),'label':label.replace('.',',') if labels is None or value in labels else ''})
    return {'type':'number_line','x_range':[float(lo),float(hi)],'tick_step':float(step),'ticks':ticks,
            'points':[{'x':float(x),'label':name,'filled':filled} for x,name,filled in points],
            'shading':[{'from':float(a),'to':float(b)} for a,b in shading],
            'description':'Координатная прямая. Деления расположены на одинаковом расстоянии. Буквы обозначают отмеченные точки.'}


def choices(base,options,correct,i):
    shift=i%len(options);options=options[shift:]+options[:shift]
    return base+' В ответ запиши номер варианта.\n\n'+'\n\n'.join(f'{j}) {s}' for j,s in enumerate(options,1)),str(options.index(correct)+1)


def add_variants(cards):
    for c in cards.values():
        if 7 in c['oge_task_numbers']:c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=7]
    def add(sid,level,i,family,text,answer,steps,spec=None,kind='number',**extra):
        ident=f'kb:{SUBTOPICS.get(sid,"1.1.4")}:P7-{sid}-{level}-{i}'
        if any(c.get('number_line_plan') and c['skill_id']==sid and c['difficulty']==level and c['statement']==text and c.get('graph_spec')==spec for c in cards.values()):return
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',skill_id=sid,skill=dict(STAGES)[sid],subtopic_id=SUBTOPICS.get(sid,'1.1.4'),subtopic=dict(STAGES)[sid],topic='Координатная прямая и сравнение чисел',difficulty=level,statement=text,answer=str(answer),solution='; '.join(steps),answer_type='text' if kind in ('comparison','point') else 'number',requires_solution=False,requires_graph=False,workspace_type='short',graph_spec=spec,oge_task_numbers=[7],practice_revision=REVISION,number_line_plan=steps,number_line_kind=kind,number_line_family=family,**extra)
    for level in (1,2,3):
        for i in range(16):
            # Read a labelled point, using sparse anchors instead of printing its answer.
            if level==1:
                x=F(2+i%5)*(1 if i%2==0 else -1);lo,hi=(-1,7) if x>0 else (-7,1);step=F(1);labels={F(0),F(1)}
            elif level==2:
                step=F(2) if i%2==0 else F(1,2);x=step*(1+i%4)*(1 if i%3 else -1);lo,hi=(-10,10) if step==2 else (-3,3);labels={F(0),step*2}
            else:
                step=F(1,4) if i%2==0 else F(1,5);x=step*(1+i%7)*(1 if i%3 else -1);lo,hi=(-2,2);labels={F(-2),F(-1),F(0),F(1),F(2)}
            labels.discard(x)
            if len(labels)<2:labels.add(-x)
            spec=axis(lo,hi,step,[(x,'A',True)],labels)
            add('coordinate_from_position',level,i,'integer' if level==1 else 'scale' if step>=1 else 'fraction_scale','На координатной прямой отмечена точка $A$. Найди её координату. Деления расположены на одинаковом расстоянии.',x,[
                'Найди два деления с подписанными числами. Вычти меньшее число из большего и посчитай промежутки между ними.',
                'Раздели разность чисел на количество промежутков: это размер одного шага.',
                'От нуля посчитай шаги до точки A и умножь их количество на размер шага. Справа от нуля число положительное, слева — отрицательное.'],spec,coordinate_value=str(x))
            # Comparison, including negative numbers and equivalent forms.
            if level==1:a=F((i%7)+1)*(1 if i%3 else -1);b=F((i*3)%9+1)*(1 if i%2 else -1)
            elif level==2:a=F(3+i,10)*(1 if i%2 else -1);b=F(2+i%8,5)*(1 if i%3 else -1)
            else:a=F(2+i%5,4)*(1 if i%2 else -1);b=F(1+i%7,5)*(1 if i%3 else -1)
            result='<' if a<b else '>' if a>b else '='
            compare_spec=axis(-5,5,1,[(a,'A',True),(b,'B',True)],{F(-5),F(0),F(5)}) if level==1 and a!=b and max(abs(a),abs(b))<=5 else None
            comparison_text='Сравни координаты точек $A$ и $B$. В ответ запиши один знак: $<$, $>$ или $=$.' if compare_spec else f'Сравни числа ${fmt(a)}$ и ${fmt(b)}$. В ответ запиши один знак: $<$, $>$ или $=$.'
            comparison_steps=['Найди на прямой точки A и B. Сравни их положение: точка правее соответствует большему числу.','Поставь знак между координатами A и B именно в этом порядке. Острый конец знака направь к точке с меньшей координатой.'] if compare_spec else [
                f'Сначала посмотри на знаки чисел ${fmt(a)}$ и ${fmt(b)}$. Положительное число больше отрицательного, а ноль находится между ними.',
                'Если знаки одинаковые, сравни значения. Среди отрицательных больше число, которое ближе к нулю. Дроби можно привести к общему знаменателю или разделить числитель на знаменатель.',
                'Поставь знак в том порядке, в котором записаны числа: острый конец знака смотрит на меньшее число.']
            add('number_line_compare',level,i,'signs' if level==1 else 'decimals' if level==2 else 'fractions',comparison_text,result,comparison_steps,compare_spec,'comparison',comparison_values=[str(a),str(b)])
            # Exact fraction positions; never round 3/8 to a different coordinate.
            values=[F(1,5),F(2,5),F(3,5),F(4,5)] if level==1 else [F(1,8),F(3,8),F(5,8),F(7,8)] if level==2 else [F(-7,4),F(-3,4),F(1,4),F(5,4)]
            rotation=(i//4)%4;labels_order='ABCD'[rotation:]+'ABCD'[:rotation];target=i%4;value=values[target]
            lo,hi,st=(0,1,F(1,10)) if level==1 else (0,1,F(1,8)) if level==2 else (-2,2,F(1,4))
            spec=axis(lo,hi,st,[(x,name,True) for x,name in zip(values,labels_order)],{F(lo),F(hi),F(0),F(1)})
            add('1.3.5.s4',level,i,'decimal_points' if level==1 else 'fraction_points' if level==2 else 'negative_points',f'На прямой отмечены точки $A$, $B$, $C$ и $D$. Какая точка соответствует числу ${fmt(value)}$? В ответ запиши её букву.',labels_order[target],[
                f'Определи, где расположено число ${fmt(value)}$: справа или слева от нуля. Если дана дробь, раздели её числитель на знаменатель или посчитай доли единицы.',
                'По подписанным числам найди размер одного деления. Отсчитай нужное расстояние от нуля и прочитай букву у этой точки.'],spec,'point',point_values={name:str(x) for x,name in zip(values,labels_order)},target_value=str(value))
            # Absolute value is a distance, not a signed coordinate.
            x=F(2+i%7)*(1 if i%2 else -1) if level==1 else F(3+i%9,2)*(1 if i%2 else -1)
            if level<3:
                lo,hi=-9,9;spec=axis(lo,hi,F(1) if level==1 else F(1,2),[(x,'A',True)],{F(-8),F(-4),F(0),F(4),F(8)})
                add('distance_to_zero',level,i,'integer_distance' if level==1 else 'decimal_distance','На прямой отмечена точка $A$. Найди расстояние от неё до нуля.',abs(x),['Найди ноль и посмотри, сколько единиц отделяет от него точку A. Если шаг не равен единице, сначала найди размер шага.','Посчитай шаги и умножь на размер шага. Расстояние не бывает отрицательным: слева от нуля тоже считаем без минуса.'],spec,coordinate_value=str(x))
            else:
                xs=[F(-3-i%3),F(1+i%2,2),F(2+i%3)];names='ABC'[i%3:]+'ABC'[:i%3];near=i%2==0;correct=(min if near else max)(range(3),key=lambda k:abs(xs[k]));spec=axis(-7,7,F(1,2),[(x,name,True) for x,name in zip(xs,names)],{F(-6),F(-3),F(0),F(3),F(6)})
                add('distance_to_zero',level,i,'nearest' if near else 'farthest',f'Какая точка на рисунке расположена {"ближе всего к нулю" if near else "дальше всего от нуля"}? В ответ запиши букву.',names[correct],['Сравни расстояния от каждой точки до нуля. Учитывай обе стороны прямой: знак координаты не делает расстояние отрицательным.',f'Выбери {"самое короткое" if near else "самое длинное"} расстояние и прочитай букву у этой точки.'],spec,'point')
            # Estimate roots from squares, then locate exact plotted roots.
            k=2+i%6;n=k*k+1+i%(2*k-1)
            if level==1:
                opts=[f'между ${j}$ и ${j+1}$' for j in range(max(0,k-1),max(0,k-1)+4)];right=f'между ${k}$ и ${k+1}$';text,ans=choices(f'Между какими соседними целыми числами находится $\\sqrt{{{n}}}$?',opts,right,i)
                add('1.6.1.s2',level,i,'root_bounds',text,ans,[f'Найди два соседних целых числа, квадраты которых находятся по разные стороны от ${n}$.',f'Возведи эти числа в квадрат и сравни результаты с ${n}$. Сам корень будет между выбранными числами.','Проверь варианты и запиши номер подходящего промежутка.'])
            else:
                radicands=[5,13,22,33] if level==2 else [10,11,13,15]
                offset=i%4 if level==2 else 0;radicands=[v+offset for v in radicands]
                # Keep all candidates irrational and separated; squares do not
                # become disguised exact integer answers.
                radicands=[v+1 if math.isqrt(v)**2==v else v for v in radicands]
                xs=[math.sqrt(v) for v in radicands];rotation=(i//4)%4;names='ABCD'[rotation:]+'ABCD'[:rotation];target=i%4
                lo,hi,st=(2,7,F(1,2)) if level==2 else (3,4,F(1,10));spec=axis(lo,hi,st,[(x,name,True) for x,name in zip(xs,names)],{F(j) for j in range(lo,hi+1)})
                steps=[f'Подумай, между какими целыми числами находится $\\sqrt{{{radicands[target]}}}$. Для этого сравни ${radicands[target]}$ с квадратами соседних целых чисел.', 'Посмотри на точки между этими целыми числами.']
                steps[-1]='Если между ними несколько точек, оцени расстояния точнее: возведи в квадрат значения соседних делений и сравни с числом под корнем. Затем выбери букву.'
                add('1.6.1.s2',level,i,'roots_on_axis' if level==2 else 'close_roots',f'На прямой отмечены точки $A$, $B$, $C$, $D$. Какая соответствует числу $\\sqrt{{{radicands[target]}}}$? В ответ запиши букву.',names[target],steps,spec,'point',radicands={name:v for name,v in zip(names,radicands)},target_radicand=radicands[target])
            # Intervals with actual open/closed endpoints, not decorative circles.
            left=F(-3+i%5);right=left+2+(i%2);lc=True if level==1 else bool(i%2);rc=True if level==1 else False if level==2 else not lc
            mid=(left+right)/2;inside=lambda v:(v>left or lc and v==left) and (v<right or rc and v==right)
            chosen=left if lc and i%3==0 else right if rc and i%3==1 else mid
            outside=list(dict.fromkeys(v for v in [left,right,left-1,right+1,left-F(1,2),right+F(1,2)] if not inside(v)))[:3]
            values=[chosen,*outside];opts=[f'${fmt(v)}$' for v in values];interval=('[' if lc else '(')+fmt(left)+'; '+fmt(right)+(']' if rc else ')');text,ans=choices(f'Какое число принадлежит промежутку ${interval}$, показанному на прямой?',opts,opts[0],i)
            spec=axis(left-1,right+1,F(1,2) if level==3 else 1,[(left,'',lc),(right,'',rc)],shading=[(left,right)])
            add('number_line_intervals',level,i,'closed' if level==1 else 'open' if level==2 else 'half_open',text,ans,['Найди левую и правую границы выделенного промежутка. Числа внутри должны быть между ними.','Закрашенная точка включает саму границу, пустая — не включает. Это соответствует квадратной и круглой скобкам.','Проверь каждое число: оно должно удовлетворять обеим границам. Запиши номер варианта.'],spec,interval={'left':str(left),'right':str(right),'left_closed':lc,'right_closed':rc},option_values=[str(v) for v in values[i%4:]+values[:i%4]])
            # Sign-only reasoning comes before mixed exam assertions.
            a=F(-2-i%3);b=F(1+i%3);c=F(-1 if i%2 else 2);expr='a-b' if level==1 and i%2==0 else 'b-a' if level==1 else ('ab' if i%2==0 else 'a/b') if level==2 else '(a-b)c' if i%2==0 else 'a^2b'
            if level==2:
                a=abs(a)*(-1 if i%4 in (0,2) else 1);b=abs(b)*(-1 if i%4 in (2,3) else 1)
            elif level==3:
                b=abs(b)*(1 if i%4<2 else -1);c=F(-1 if i%4==0 else 2)
            value={'a-b':a-b,'b-a':b-a,'ab':a*b,'a/b':a/b,'(a-b)c':(a-b)*c,'a^2b':a*a*b}[expr]
            pts=[(a,'a',True),(b,'b',True)]+([(c,'c',True)] if level==3 and expr=='(a-b)c' else [])
            # Avoid a coincident c and a/b point.
            if len(pts)==3 and c in (a,b):c=F(-1);pts[-1]=(c,'c',True);value=(a-b)*c
            spec=axis(-6,5,1,pts,{F(-6),F(-3),F(0),F(3),F(5)})
            latex={'ab':r'a\times b','a/b':r'\dfrac{a}{b}','(a-b)c':r'(a-b)\times c','a^2b':r'a^2\times b'}.get(expr,expr)
            steps=([f'Чтобы узнать знак ${latex}$, сравни, какая из точек a и b правее. При вычитании меньшего из большего разность положительна, при обратном порядке — отрицательна.','Сравни выражение с нулём и запиши знак.'] if level==1 else [f'Для ${latex}$ найди знаки чисел по рисунку: справа от нуля плюс, слева минус.','При умножении и делении одинаковые знаки дают плюс, разные — минус. Сравни результат с нулём.'] if level==2 else [f'В ${latex}$ сначала определи знак каждой части. Для разности сравни точки; квадрат ненулевого числа положителен.','Затем примени правило знаков при умножении: одинаковые дают плюс, разные — минус. Точные координаты вычислять не нужно.'])
            add('number_line_signs',level,i,'difference' if level==1 else 'product' if i%2==0 else 'quotient' if level==2 else 'composite',f'По рисунку определи знак выражения ${latex}$. Сравни его с нулём. В ответ запиши $<$, $>$ или $=$.', '>' if value>0 else '<' if value<0 else '=',steps,spec,'comparison',sign_expression=expr,variable_values={'a':str(a),'b':str(b),'c':str(c)})
            # One true (or one false) assertion, checked independently from exact coordinates.
            a=F(-3-i%3,2);b=F(1+i%3,2)
            if level==1:options=[('$a<0$',a<0),('$a>b$',a>b),('$b<0$',b<0),('$a-b>0$',a-b>0)]
            elif level==2:options=[('$ab>0$',a*b>0),('$b-a<0$',b-a<0),('$a+b>3$',a+b>3),('$a^2b>0$',a*a*b>0)]
            else:options=[('$a^2>0$',a*a>0),('$ab<0$',a*b<0),('$b-a>0$',b-a>0),('$1/a>0$',1/a>0)]
            want_true=level<3;target=next(s for s,truth in options if truth==want_true);assert sum(truth==want_true for _,truth in options)==1
            text,ans=choices('На прямой отмечены числа $a$ и $b$. Какое утверждение '+('верно?' if want_true else 'неверно?'),[s for s,_ in options],target,i)
            add('number_line_statements',level,i,'true_assertion' if want_true else 'false_assertion',text,ans,['Сначала прочитай, что требуется: верное или неверное утверждение. По рисунку сравни a и b с нулём и между собой.','Проверь каждую запись. Для разности важен порядок чисел; при умножении и делении используй правило знаков; квадрат ненулевого числа положителен.','Оставь вариант с тем свойством, которое просит условие. Не вычисляй координаты, если достаточно расположения точек.'],axis(-4,3,F(1,2),[(a,'a',True),(b,'b',True)],{F(-4),F(-2),F(0),F(2)}),assertion_truths=[truth for _,truth in (options[i%4:]+options[:i%4])],want_true=want_true,variable_values={'a':str(a),'b':str(b)})

    from .number_line_root_variants import add as add_root_variants
    add_root_variants(cards)


def check(card,answer,solution=''):
    from .practice_math import number
    from .practice_hint_steps import first_error
    kind=card['number_line_kind'];raw=answer.strip().strip('$').lower()
    if kind=='comparison':
        for a,b in [(r'\lt','<'),(r'\gt','>'),('＜','<'),('＞','>'),('равно','=')]:raw=raw.replace(a,b)
        correct=raw.strip()==card['answer']
    elif kind=='point':
        raw=re.sub(r'^точк[аеи]\s*','',raw).strip(' .)')
        raw=raw.upper().translate(str.maketrans({'А':'A','В':'B','С':'C','Д':'D'}));correct=raw==card['answer']
    else:
        raw=re.sub(r'^(?:вариант|номер)\s*','',raw).strip(' .)')
        try:correct=number(raw)==number(card['answer'])
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    if correct and first_error(solution)[0]:return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в записи решения есть ошибка.'}
    return {'correct':correct,'assessment':'correct' if correct else 'incorrect','verdict':'Верно!' if correct else 'Пока неверно. Проверь рисунок и запись решения.'}


def rank(card,previous,pool):
    recent=[c for c in previous[-5:] if c.get('number_line_plan')]
    radicand=card.get('target_radicand')
    repeats=sum(c.get('target_radicand')==radicand for c in previous if c.get('number_line_plan')) if radicand is not None else 0
    return (repeats,sum(c['answer']==card['answer'] for c in recent),sum(c.get('number_line_family')==card['number_line_family'] for c in recent[-3:]))
