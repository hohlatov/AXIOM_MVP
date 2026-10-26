"""Independent OGE 12 training: exact formula models, never exam-bank mutations."""
import ast
import math
from fractions import Fraction as F

REVISION='formula-path-v6-unit-glossary'
STAGES=[('calc_product','Подстановка и умножение'),('calc_quotient','Деление в формуле'),('calc_brackets','Скобки и порядок действий'),('calc_powers','Степени и корни в формулах'),('calc_units','Единицы измерения'),('calc_unknown_product','Неизвестный множитель'),('calc_unknown_fraction','Неизвестное в дроби'),('calc_unknown_linear','Несколько обратных действий'),('calc_unknown_square','Неизвестное в квадрате'),('calc_percent','Формулы с процентами'),('calc_mixed','Смешанные расчёты')]
TITLES=dict(STAGES)
# name: (left side, right side, displayed formula, context, units, inverse rules)
FAMILIES={
'distance':('S','v*t',r'S=vt','Путь вычисляют по формуле',{'S':'км','v':'км/ч','t':'ч'},{'v':('S/t','Раздели путь S на время t.'),'t':('S/v','Раздели путь S на скорость v.')}),
'work':('A','F*s',r'A=Fs','Работу вычисляют по формуле',{'A':'Дж','F':'Н','s':'м'},{'F':('A/s','Раздели работу A на путь s.'),'s':('A/F','Раздели работу A на силу F.')}),
'mass':('m','rho*V',r'm=\rho V','Массу вычисляют по формуле',{'m':'г','rho':'г/см³','V':'см³'},{'rho':('m/V','Раздели массу m на объём V.'),'V':('m/rho','Раздели массу m на плотность.')}),
'volume':('V','a*b*c',r'V=abc','Объём прямоугольного параллелепипеда вычисляют по формуле',{'V':'см³','a':'см','b':'см','c':'см'},{'a':('V/(b*c)','Раздели объём V на произведение двух известных сторон.'),'b':('V/(a*c)','Раздели объём V на произведение двух известных сторон.'),'c':('V/(a*b)','Раздели объём V на произведение двух известных сторон.')}),
'pressure':('p','F/S',r'p=\dfrac{F}{S}','Давление вычисляют по формуле',{'p':'Па','F':'Н','S':'м²'},{'F':('p*S','Чтобы найти числитель F, умножь давление p на площадь S.'),'S':('F/p','Чтобы найти знаменатель S, раздели силу F на давление p.')}),
'current':('I','U/R',r'I=\dfrac{U}{R}','Силу тока вычисляют по формуле',{'I':'А','U':'В','R':'Ом'},{'U':('I*R','Чтобы найти числитель U, умножь силу тока I на сопротивление R.'),'R':('U/I','Чтобы найти знаменатель R, раздели напряжение U на силу тока I.')}),
'power':('P','A/t',r'P=\dfrac{A}{t}','Мощность вычисляют по формуле',{'P':'Вт','A':'Дж','t':'с'},{'A':('P*t','Чтобы найти числитель A, умножь мощность P на время t.'),'t':('A/P','Чтобы найти знаменатель t, раздели работу A на мощность P.')}),
'speed':('v','S/t',r'v=\dfrac{S}{t}','Среднюю скорость вычисляют по формуле',{'v':'км/ч','S':'км','t':'ч'},{'S':('v*t','Чтобы найти путь S, умножь скорость v на время t.'),'t':('S/v','Чтобы найти время t, раздели путь S на скорость v.')}),
'density':('rho','m/V',r'\rho=\dfrac{m}{V}','Плотность вычисляют по формуле',{'rho':'г/см³','m':'г','V':'см³'},{'m':('rho*V','Чтобы найти массу, умножь плотность на объём.'),'V':('m/rho','Чтобы найти объём, раздели массу на плотность.')}),
 'triangle':('S','a*h/2',r'S=\dfrac{ah}{2}','Площадь треугольника вычисляют по формуле',{'S':'см²','a':'см','h':'см'},{'a':('2*S/h','Умножь обе части на 2. Затем раздели удвоенную площадь S на высоту h.'),'h':('2*S/a','Умножь обе части на 2. Затем раздели удвоенную площадь S на основание a.')}),
 'rhombus':('S','d*e/2',r'S=\dfrac{d_1d_2}{2}','Площадь ромба вычисляют по формуле',{'S':'см²','d':'см','e':'см'},{'e':('2*S/d','Умножь площадь S на 2 и раздели на известную диагональ.')}),
 'trap':('S','(a+b)*h/2',r'S=\dfrac{(a+b)h}{2}','Площадь трапеции вычисляют по формуле',{'S':'см²','a':'см','b':'см','h':'см'},{'h':('2*S/(a+b)','Сложи основания a и b. Умножь площадь S на 2 и раздели на сумму оснований.'),'b':('2*S/h-a','Умножь площадь S на 2 и раздели на высоту h: получишь сумму оснований. Вычти известное основание a.')}),
 'perimeter':('P','2*(a+b)',r'P=2(a+b)','Периметр прямоугольника вычисляют по формуле',{'P':'см','a':'см','b':'см'},{'a':('P/2-b','Раздели периметр P на 2: получишь сумму сторон. Вычти известную сторону b.')}),
 'mean':('z','(a+b+c)/3',r'z=\dfrac{a+b+c}{3}','Среднее трёх чисел вычисляют по формуле',{}, {'c':('3*z-a-b','Умножь среднее z на 3: получишь сумму трёх чисел. Вычти оба известных числа.')}),
 'acceleration':('a','(v-v0)/t',r'a=\dfrac{v-v_0}{t}','Ускорение вычисляют по формуле',{'a':'м/с²','v':'м/с','v0':'м/с','t':'с'},{'v':('a*t+v0','Умножь ускорение a на время t. Прибавь начальную скорость.'),'v0':('v-a*t','Умножь ускорение a на время t. Вычти результат из конечной скорости v.')}),
 'spring':('l','l0+F/k',r'l=l_0+\dfrac{F}{k}','Длину пружины вычисляют по формуле',{'l':'см','l0':'см','F':'Н','k':'Н/см'},{'F':('(l-l0)*k','Вычти начальную длину из конечной. Умножь разность на k.'),'k':('F/(l-l0)','Вычти начальную длину из конечной. Раздели силу F на полученную разность.')}),
 'temperature':('F','9*C/5+32',r'F=1{,}8C+32','Температуры двух шкал связаны формулой',{}, {'C':('(F-32)*5/9','Вычти 32 из температуры F. Затем раздели разность на 1,8.')}),
 'energy':('E','m*v**2/2',r'E=\dfrac{mv^2}{2}','Кинетическую энергию вычисляют по формуле',{'E':'Дж','m':'кг','v':'м/с'},{'m':('2*E/v**2','Умножь энергию E на 2. Раздели на квадрат скорости v.'),'v':('sqrt(2*E/m)','Умножь энергию E на 2 и раздели на массу m: получишь квадрат скорости. Найди положительный квадратный корень.')}),
 'circle':('S','pi*r**2',r'S=\pi r^2','Площадь круга вычисляют по формуле',{'S':'см²','r':'см'},{'r':('sqrt(S/pi)','Раздели площадь S на данное значение пи: получишь квадрат радиуса. Найди положительный квадратный корень.')}),
 'cylinder':('V','pi*r**2*h',r'V=\pi r^2h','Объём цилиндра вычисляют по формуле',{'V':'см³','r':'см','h':'см'},{'h':('V/(pi*r**2)','Раздели объём V на произведение пи и квадрата радиуса.'),'r':('sqrt(V/(pi*h))','Раздели объём V на произведение пи и высоты h: получишь квадрат радиуса. Найди положительный квадратный корень.')}),
 'pendulum':('T','2*pi*sqrt(l/g)',r'T=2\pi\sqrt{\dfrac{l}{g}}','Период колебаний вычисляют по формуле',{'T':'с','l':'м','g':'м/с²'},{}),
 'fuel':('V','q*S/100',r'V=\dfrac{qS}{100}','Расход топлива на путь вычисляют по формуле',{'V':'л','q':'л на 100 км','S':'км'},{'q':('100*V/S','Умножь расход V на 100. Раздели на длину пути S.'),'S':('100*V/q','Умножь расход V на 100. Раздели на расход на 100 км.')}),
 'discount':('C','C0*(1-p/100)',r'C=C_0\left(1-\dfrac{p}{100}\right)','Цену после скидки вычисляют по формуле',{'C':'руб.','C0':'руб.','p':'%'},{'C0':('C/(1-p/100)','Раздели процент скидки на 100 и вычти из 1. Раздели новую цену C на результат в скобках.'),'p':('(1-C/C0)*100','Раздели новую цену C на исходную. Вычти эту долю из 1 и умножь на 100.')}),
 'growth':('B','B0*(1+p/100)',r'B=B_0\left(1+\dfrac{p}{100}\right)','Сумму после увеличения на p процентов вычисляют по формуле',{'B':'руб.','B0':'руб.','p':'%'},{'B0':('B/(1+p/100)','Раздели процент на 100 и прибавь к 1. Раздели итоговую сумму B на результат в скобках.'),'p':('(B/B0-1)*100','Раздели итоговую сумму B на исходную. Вычти 1 и умножь на 100.')}),
 'diagonals':('S','d*e*sine/2',r'S=\dfrac{d_1d_2\sin\alpha}{2}','Площадь четырёхугольника вычисляют по формуле',{'S':'см²','d':'см','e':'см'}, {'e':('2*S/(d*sine)','Умножь площадь на 2 и раздели на произведение известной диагонали и данного значения синуса.')})
}
# Short unit identities; known values already carry their units in the condition.
UNIT_NOTES={
 'distance':'1 км = (1 км/ч) · 1 ч.',
 'work':'1 Дж = 1 Н · 1 м.',
 'mass':'1 г = (1 г/см³) · 1 см³.',
 'volume':'1 см³ = 1 см · 1 см · 1 см.',
 'pressure':'1 Па = 1 Н / 1 м².',
 'current':'1 А = 1 В / 1 Ом.',
 'power':'1 Вт = 1 Дж / 1 с.',
 'speed':'1 км/ч = 1 км / 1 ч.',
 'density':'1 г/см³ = 1 г / 1 см³.',
 'triangle':'1 см² = 1 см · 1 см.',
 'rhombus':'1 см² = 1 см · 1 см.',
 'trap':'1 см² = 1 см · 1 см.',
 'perimeter':'Длины — в см.',
 'acceleration':'1 м/с² = (1 м/с) / 1 с.',
 'spring':'1 Н = (1 Н/см) · 1 см.',
 'energy':'1 Дж = 1 кг · (1 м/с)².',
 'circle':'1 см² = 1 см · 1 см.',
 'cylinder':'1 см³ = 1 см · 1 см · 1 см.',
 'pendulum':'l — м; g — м/с²; T — с.',
 'fuel':'q — л на 100 км; S — км; V — л.',
 'discount':'1% = 0,01.',
 'growth':'1% = 0,01.',
 'diagonals':'1 см² = 1 см · 1 см.',
}
UNIT_HELP={family:UNIT_NOTES[family] for family in ('work','energy','current','pressure','power','spring')}
LABELS={'rho':r'\rho','pi':r'\pi','v0':'v_0','l0':'l_0','C0':'C_0','B0':'B_0','d':'d_1','e':'d_2','sine':r'\sin\alpha'}

def evaluate(expression,values):
    def visit(n):
        if isinstance(n,ast.Constant):return F(str(n.value))
        if isinstance(n,ast.Name):return F(values[n.id])
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return -visit(n.operand)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='sqrt' and len(n.args)==1:
            v=visit(n.args[0]);a,b=math.isqrt(v.numerator),math.isqrt(v.denominator)
            if a*a!=v.numerator or b*b!=v.denominator:raise ValueError('Non-exact root')
            return F(a,b)
        if isinstance(n,ast.BinOp):
            a,b=visit(n.left),visit(n.right)
            if isinstance(n.op,ast.Add):return a+b
            if isinstance(n.op,ast.Sub):return a-b
            if isinstance(n.op,ast.Mult):return a*b
            if isinstance(n.op,ast.Div):return a/b
            if isinstance(n.op,ast.Pow) and b.denominator==1:return a**int(b)
        raise ValueError('Unsupported formula')
    return visit(ast.parse(expression,mode='eval').body)

def fmt(v):
    v=F(v)
    if v.denominator==1:return str(v.numerator)
    q=v.denominator
    for p in (2,5):
        while q%p==0:q//=p
    if q==1:return format(float(v),'.8f').rstrip('0').rstrip('.').replace('.',r'{,}')
    return rf'\dfrac{{{v.numerator}}}{{{v.denominator}}}'

def base_values(i,level):
    return {k:F(v) for k,v in dict(v=3+i%6,t=2+i%5,F=12+2*i,s=2+i%7,rho=2+i%4,V=4+i%6,a=3+i%8,b=2+(3*i)%7,c=2+i%5,S=2+i%4,U=(3+i%6)*(2+i%4),R=2+i%4,A=(15+i)*(2+i%5),m=2+i%5,h=2+i%6,d=4+i%6,e=3+i%7,v0=1+i%4,l0=5+i%4,k=2+i%3,C=5+2*i,r=1+i%4,pi='3.14',l=F(10)*(F(1+i%3,10)**2),g=10,q=5+i%6,C0=1000+100*i,B0=1200+100*i,p=[5,10,15,20,25,30][i%6],sine=[F(1,2),F(3,5),F(4,5)][i%3]).items()}

DIRECT=['distance','work','mass','volume']
QUOTIENT=['pressure','current','power','speed','density','triangle','rhombus','fuel']
BRACKETS=['perimeter','trap','mean','acceleration','spring','temperature']
POWERS=['energy','circle','cylinder','pendulum']
GROUPS={'calc_product':DIRECT,'calc_quotient':QUOTIENT,'calc_brackets':BRACKETS,'calc_powers':POWERS,'calc_decimals':DIRECT+QUOTIENT+['energy'],'calc_units':['distance','triangle','work'],'calc_unknown_product':DIRECT,'calc_unknown_fraction':QUOTIENT,'calc_unknown_linear':BRACKETS+['cylinder'],'calc_unknown_square':['energy','circle','cylinder'],'calc_percent':['discount','growth'],'calc_mixed':list(FAMILIES)}

def add_variants(cards):
    for c in cards.values():
        if 12 in c['oge_task_numbers']:c['oge_task_numbers']=[n for n in c['oge_task_numbers'] if n!=12]
    for sid,title in STAGES:
        for level in (1,2,3):
            families=GROUPS[sid]
            if sid=='calc_product' and level==1:families=DIRECT[:3]
            if sid=='calc_powers' and level==1:families=POWERS[:2]
            for i in range(36 if sid=='calc_mixed' else 24):
                family=families[i%len(families)];left,expr,latex,context,units,inverses=FAMILIES[family];values=base_values(i,level)
                variables=list(dict.fromkeys(n.id for n in ast.walk(ast.parse(expr,mode='eval')) if isinstance(n,ast.Name) and n.id!='sqrt'))
                target=left
                if sid=='calc_decimals' or (level>=2 and sid in ('calc_product','calc_quotient','calc_brackets')):
                    k=next(k for k in variables if k not in ('pi','sine','g'))
                    values[k]/=2 if level==2 else 5
                if sid.startswith('calc_unknown_') or (sid=='calc_percent' and level>1) or (sid=='calc_mixed' and level>1 and inverses):
                    targets=list(inverses)
                    if sid=='calc_unknown_linear' and family=='cylinder':targets=['h']
                    if sid=='calc_unknown_square':targets=['v' if family=='energy' else 'r']
                    if sid=='calc_percent':targets=['C0' if family=='discount' else 'B0'] if level==2 else ['p']
                    target=targets[(i//len(families))%len(targets)]
                values[left]=evaluate(expr,values)
                answer=values[target]
                known={k:values[k] for k in ([left]+variables if target!=left else variables) if k!=target}
                conversion=None
                if sid=='calc_units':
                    variable='t' if family=='distance' else 'h' if family=='triangle' else 's'
                    scale=60 if family=='distance' else 100
                    old_unit='мин' if family=='distance' else 'мм' if family=='triangle' else 'см'
                    # Triangle sides are in cm, so mm -> cm needs 10, not 100.
                    if family=='triangle':scale=10
                    conversion={'variable':variable,'given':str(known[variable]*scale),'scale':scale,'source_unit':old_unit,'unit':units[variable]}
                known_text=[]
                for k,v in known.items():
                    display=F(conversion['given']) if conversion and k==conversion['variable'] else v
                    unit=conversion['source_unit'] if conversion and k==conversion['variable'] else units.get(k,'')
                    known_text.append(f'${LABELS.get(k,k)}={fmt(display)}$'+(' '+unit if unit else ''))
                label=LABELS.get(target,target);unit=units.get(target,'')
                text=f'{context} ${latex}$. Известно: '+', '.join(known_text)+f'. Найди ${label}$'+(' в '+unit if unit else '')+'.'
                unit_note=UNIT_NOTES.get(family,'')
                unit_help=UNIT_HELP.get(family,'')
                if conversion:
                    unit_help+=((' ' if unit_help else '')+f"${LABELS.get(conversion['variable'],conversion['variable'])}$ подставляй в {conversion['unit']}: 1 {conversion['unit']} = {conversion['scale']} {conversion['source_unit']}.")
                if sid=='calc_unknown_square':text+=' Искомая величина положительна.'
                ident=f'kb:2.1.1:P12-{sid}-{level}-{i}'
                plan=[f'Найди в условии, какую величину нужно вычислить: ${label}$. Сопоставь каждое данное число с его буквой в формуле.']
                if conversion:plan.append(f"Сначала переведи ${LABELS.get(conversion['variable'],conversion['variable'])}$ из {conversion['source_unit']} в {conversion['unit']}: раздели данное значение на {conversion['scale']}. Затем подставляй его в формулу.")
                if unit_note:plan.append(unit_note)
                plan.append('Подставь известные значения вместо соответствующих букв. '+('Неизвестную букву пока оставь.' if target!=left else 'Запиши умножение между соседними числами.'))
                if target!=left:plan.append(inverses[target][1])
                else:
                    method='Сначала выполни действия в скобках, затем умножение и деление, потом сложение и вычитание.'
                    method={
                        'distance':'Умножь скорость v на время t: так найдёшь путь S.',
                        'work':'Умножь силу F на путь s: так найдёшь работу A.',
                        'mass':'Умножь плотность на объём V: так найдёшь массу m.',
                        'volume':'Умножь три размера a, b и c. Соседние буквы в этой формуле означают умножение.',
                        'pressure':'Раздели силу F на площадь S. Дробная черта означает деление.',
                        'current':'Раздели напряжение U на сопротивление R. Дробная черта означает деление.',
                        'power':'Раздели работу A на время t. Дробная черта означает деление.',
                        'speed':'Раздели путь S на время t: так найдёшь скорость v.',
                        'density':'Раздели массу m на объём V: так найдёшь плотность.',
                        'triangle':'Умножь основание a на высоту h. Раздели произведение на 2: это площадь треугольника.',
                        'rhombus':'Перемножь обе диагонали. Раздели произведение на 2: это площадь ромба.',
                        'trap':'Сначала сложи основания a и b в скобках. Умножь сумму на высоту h. Раздели произведение на 2.',
                        'perimeter':'Сначала сложи стороны a и b в скобках. Умножь сумму на 2.',
                        'mean':'Сначала сложи все три числа в числителе. Раздели сумму на 3.',
                        'acceleration':'Вычти начальную скорость из конечной: сначала вычисли весь числитель. Затем раздели разность на время t.',
                        'spring':'Сначала раздели силу F на k. Затем прибавь начальную длину пружины.',
                        'temperature':'Сначала умножь температуру C на 1,8. Затем прибавь 32.',
                        'energy':'Сначала возведи скорость v в квадрат: умножь её саму на себя. Умножь квадрат на массу m, затем раздели на 2.',
                        'circle':'Сначала возведи радиус r в квадрат: умножь его самого на себя. Затем умножь на данное значение пи.',
                        'cylinder':'Сначала возведи радиус r в квадрат. Умножь полученный квадрат на данное значение пи и высоту h.',
                        'pendulum':'Сначала раздели l на g под корнем. Найди квадратный корень из результата. Затем умножь на 2 и данное значение пи.',
                        'fuel':'Умножь расход на 100 км на длину пути S. Раздели произведение на 100.',
                        'discount':'Раздели процент скидки на 100. Вычти эту долю из 1: получишь долю цены после скидки. Умножь на исходную цену.',
                        'growth':'Раздели процент увеличения на 100. Прибавь эту долю к 1. Умножь результат на исходную сумму.',
                        'diagonals':'Перемножь обе диагонали и данное значение синуса. Раздели произведение на 2. Сам синус искать не нужно: его значение дано.'
                    }[family]
                    plan.append(method)
                plan.append('Проверь вычисления'+(' подстановкой найденного числа в исходную формулу' if target!=left else '')+'. Запиши ответ'+(' в указанных единицах' if unit else '')+'.')
                cards[ident]={'id':ident,'bank_task_id':ident,'source':'knowledge_bank','skill_id':sid,'skill':title,'subtopic_id':'2.1.1','subtopic':'Расчёты по формулам','topic':'Расчёты по формулам','difficulty':level,'statement':text,'answer':str(answer),'answer_type':'number','requires_solution':False,'requires_graph':False,'workspace_type':'short','graph_spec':None,'oge_task_numbers':[12],'practice_revision':REVISION,'formula_practice':True,'formula_family':family,'formula_target':target,'formula_left':left,'formula_expression':expr,'formula_values':{k:str(v) for k,v in values.items() if k in set(variables+[left])},'formula_known':{k:str(v) for k,v in known.items()},'formula_conversion':conversion,'formula_units_note':unit_note,'unit_help':unit_help,'formula_plan':plan,'solution':''}

def check(card,answer,solution=''):
    from .practice_math import number
    text=answer.strip()
    unit=FAMILIES[card['formula_family']][4].get(card['formula_target'],'')
    if unit:
        import re
        aliases={unit,unit.replace('²','^2').replace('³','^3'),unit.replace('²','2').replace('³','3')}
        if unit=='руб.':aliases.update(('руб','₽'))
        for alias in sorted(aliases,key=len,reverse=True):
            match=re.search(r'\s*'+r'\s*'.join(re.escape(c) for c in alias)+r'\s*$',text,re.I)
            if match:
                text=text[:match.start()].strip();break
    try:correct=number(text)==F(card['answer'])
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    if correct and solution.strip():
        from .practice_hint_steps import first_error
        if first_error(solution)[0]:return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в записи решения есть ошибка.'}
    return {'correct':correct,'assessment':'correct' if correct else 'incorrect','verdict':'Верно!' if correct else 'Пока неверно.'}

def rank(card,previous,pool):
    recent=[c for c in previous[-8:] if c.get('formula_practice')]
    return (sum(c['formula_family']==card['formula_family'] for c in recent[-3:]),sum(c['answer']==card['answer'] for c in recent),sum(c['formula_target']==card['formula_target'] for c in recent[-2:]))
