"""Three independent, graded OGE 13 paths built on existing KB skills."""
from fractions import Fraction as F
import sympy as sp
from .number_line_practice import axis

REVISION='inequality-path-v2'
LINEAR=[('4.1.1.s3','Знак при умножении на минус'),('4.2.1.s3','Запись промежутков'),('4.2.1.s1','Простые неравенства'),('4.2.1.s2','Деление на отрицательное'),('4.2.1.brackets','Неравенства со скобками'),('4.2.1.both_sides','Переменная в обеих частях'),('4.2.1.s4','Решение на прямой'),('4.2.1.pick','Выбор рисунка, как в ОГЭ')]
QUADRATIC=[('11.2.1.s1','Нули трёхчлена'),('11.2.1.product_sign','Знаки произведения'),('11.2.1.s3','Знак старшего коэффициента'),('11.2.1.s2','Метод интервалов'),('11.2.1.s4','Включение корней'),('11.2.1.special','Один корень или нет корней'),('11.2.1.axis','Квадратное неравенство и прямая'),('11.2.1.pick','Выбор рисунка, как в ОГЭ')]
SYSTEMS=[('4.2.2.s2','Пересечение промежутков'),('4.2.2.s1','Решаем каждое неравенство'),('4.2.2.s3','Пустое множество и лучи'),('4.2.2.s4','Целые решения'),('4.2.2.mixed','Линейное и квадратное'),('4.2.2.axis','Система и координатная прямая'),('4.2.2.pick','Выбор рисунка, как в ОГЭ')]
BRANCHES={'linear':LINEAR,'quadratic':QUADRATIC,'systems':SYSTEMS}
TITLES=dict(LINEAR+QUADRATIC+SYSTEMS)
PICK_HELP='В ответ запиши номер рисунка: 1, 2, 3 или 4.'


def fmt(v):
    v=F(v)
    if v.denominator==1:return str(v.numerator)
    return ('-' if v<0 else '')+rf'\frac{{{abs(v.numerator)}}}{{{v.denominator}}}'


def lin(a,b):
    """ax+b без «0x», «1x» и скобок вокруг свободного члена."""
    a,b=F(a),F(b);text=''
    if a:text=('-' if a<0 else '')+('' if abs(a)==1 else fmt(abs(a)))+'x'
    if b:text+=(('+' if b>0 else '-') if text else ('-' if b<0 else ''))+fmt(abs(b))
    return text or '0'


def factor(r):
    """x−r записью школьника: x−3, x+1, x+\\frac{1}{2}, x."""
    r=F(r)
    return 'x' if r==0 else 'x'+('-' if r>0 else '+')+fmt(abs(r))


def raw(v):return str(F(v))
def op(sign):return {'<':'<','>':'>','<=':r'\le ','>=':r'\ge '}[sign]     # пробел: иначе \le и x склеиваются в \lex
def flip(sign):return {'<':'>','>':'<','<=':'>=','>=':'<='}[sign]
def loose(sign):return {'<':'<=','>':'>=','<=':'<','>=':'>'}[sign]

def ray(t,sign):
    t=sp.Rational(F(t).numerator,F(t).denominator)
    return sp.Interval(t,sp.oo,left_open=sign=='>') if sign in ('>','>=') else sp.Interval(-sp.oo,t,right_open=sign=='<')


def encode(value):
    if value==sp.EmptySet:return '∅'
    if value==sp.S.Reals:return '(-∞; +∞)'
    if isinstance(value,sp.Union):return ' ∪ '.join(encode(v) for v in value.args)
    if isinstance(value,sp.FiniteSet):return '{'+'; '.join(str(v) for v in sorted(value))+'}'
    def e(v):return '-∞' if v==-sp.oo else '+∞' if v==sp.oo else str(v)
    return ('(' if value.left_open else '[')+e(value.start)+'; '+e(value.end)+(')' if value.right_open else ']')


def parts(value):
    return list(value.args) if isinstance(value,sp.Union) else [value]


def finite(value):
    return [F(v) for interval in parts(value) for v in (interval.start,interval.end) if v not in (-sp.oo,sp.oo)]


def draw(value,span=None):
    """Множество на прямой. span=(lo, hi) — общая шкала для рисунков-вариантов одного задания."""
    intervals=parts(value)
    lo,hi=span if span else (min(finite(value))-2,max(finite(value))+2)
    # All authored drawings fit this grid; rational boundaries retain their positions.
    lo=F(lo.numerator//lo.denominator);hi=F(-(-hi.numerator//hi.denominator))
    points={};shading=[]
    for interval in intervals:
        a,b=interval.start,interval.end
        if a!=-sp.oo:points[F(a)]=not interval.left_open
        if b!=sp.oo:points[F(b)]=not interval.right_open
        shading.append((lo if a==-sp.oo else F(a),hi if b==sp.oo else F(b)))
    spec=axis(lo,hi,1,[(v,raw(v),closed) for v,closed in points.items()],shading=shading)
    spec['description']='Решение неравенства. Закрашенная точка включает границу, пустая не включает. Выделение до края оси продолжается бесконечно.'
    return spec


def shift(value,d):
    """То же множество, сдвинутое на d (запасной неверный рисунок)."""
    d=sp.Rational(d)
    return sp.Union(*(sp.Interval(p.start+d if p.start!=-sp.oo else -sp.oo,p.end+d if p.end!=sp.oo else sp.oo,left_open=p.left_open,right_open=p.right_open) for p in parts(value)))


def pictures(correct,wrong,i):
    """Четыре различных множества на общей шкале; верное — на позиции i % 4. Возвращает (рисунки, номер)."""
    options=[correct]
    for w in [*wrong,*(shift(correct,d) for d in (1,-1,2,-2,3))]:      # сдвиги — запас, если ошибки совпали
        if all(w!=o for o in options) and w not in (sp.EmptySet,sp.S.Reals) and not isinstance(w,sp.FiniteSet):options.append(w)
        if len(options)==4:break
    pos=i%4;options=options[1:pos+1]+[correct]+options[pos+1:]
    ends=[v for o in options for v in finite(o)]
    span=(min(ends)-2,max(ends)+2)
    return [draw(o,span) for o in options],str(pos+1)


def quadratic_set(r1,r2,a,sign):
    inside=(sign.startswith('<') and a>0) or (sign.startswith('>') and a<0)
    closed='=' in sign;r1=sp.Rational(r1);r2=sp.Rational(r2)
    if inside:return sp.Interval(r1,r2,left_open=not closed,right_open=not closed)
    return sp.Union(sp.Interval(-sp.oo,r1,right_open=not closed),sp.Interval(r2,sp.oo,left_open=not closed))


def polynomial(r1,r2,a):
    b=-a*(r1+r2);c=a*r1*r2
    def term(coef,tail):
        if coef==0:return ''
        return ('+' if coef>0 else '-')+('' if abs(coef)==1 and tail else fmt(abs(coef)))+tail
    lead=('-' if a<0 else '')+('' if abs(a)==1 else fmt(abs(a)))+'x^2'
    return lead+term(b,'x')+term(c,'')


def add_variants(cards):
    for card in cards.values():card['oge_task_numbers']=[n for n in card['oge_task_numbers'] if n!=13]
    def add(branch,sid,level,i,text,value,plan,family,kind='set',spec=None,graph=None,options=None):
        sub='.'.join(sid.split('.')[:3]);ident=f'kb:{sub}:P13-{sid.rsplit(".",1)[-1]}-{level}-{i:02}'
        answer=encode(value) if kind=='set' else str(value)
        instruction=('Ответ запиши промежутком или объединением промежутков. Если решений нет, напиши «нет решений»; если подходят все числа — «все числа». Одно решение записывай в фигурных скобках, например {2}.' if kind=='set'
                     else 'Ответ запиши числами через точку с запятой.' if kind=='roots' else 'В ответ запиши знак < или >.' if kind=='sign' else PICK_HELP if kind=='pick' else 'В ответ запиши одно число.')
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic={'linear':'Линейные неравенства','quadratic':'Квадратные неравенства','systems':'Системы неравенств'}[branch],
            subtopic=TITLES[sid],subtopic_id=sub,skill_id=sid,skill=TITLES[sid],difficulty=level,
            statement=text,answer=answer,solution='; '.join(plan)+f' Ответ: {answer}.',
            requires_solution=False,requires_graph=False,graph_spec=graph,workspace_type='short',answer_type='interval' if kind=='set' else 'number_set' if kind=='roots' else 'expression' if kind=='sign' else 'choice' if kind=='pick' else 'number',
            oge_task_numbers=[13],practice_revision=REVISION,inequality_practice=True,inequality_branch=branch,inequality_plan=plan,inequality_family=family,inequality_kind=kind,inequality_spec=spec or {},unit_help=instruction,
            **({'option_graphs':options,'options':[f'Рисунок {j}' for j in range(1,len(options)+1)]} if options else {}))
    pick_text='Реши неравенство ${}$ и укажи номер рисунка, на котором изображено множество его решений.'
    for level in (1,2,3):
        for i in range(12):
            bound=F((i-5)*level,2 if level==3 else 1);positive=2+i%4;sign=['<','>','<=','>='][i%4]
            # Linear foundations and progressively longer equivalent inequalities.
            left=i+1+level;right=left+2+i%3;mult=-(1+i%4);given='<' if i%2 else '>'
            if given=='>':left,right=right,left
            add('linear','4.1.1.s3',level,i,rf'Известно, что ${left}{given}{right}$. Обе части умножили на $({mult})$. Какой знак должен стоять между $({mult})\cdot {left}$ и $({mult})\cdot {right}$?', flip(given),
                ['При умножении обеих частей на отрицательное число знак неравенства меняется на противоположный.','Посмотри на исходный знак и замени его на противоположный. Не путай это с прибавлением одинакового числа.'],'flip','sign',spec={'left':left,'right':right,'multiplier':mult})
            value=ray(bound,sign)
            add('linear','4.2.1.s3',level,i,rf'Запиши множество решений неравенства $x{op(sign)}{fmt(bound)}$ промежутком.',value,
                ['Определи, какие числа подходят: левее или правее границы.','Строгий знак не включает границу: круглая скобка. Нестрогий включает: квадратная. У бесконечности всегда круглая скобка.'],'interval',spec={'bound':raw(bound),'sign':sign})
            for sid,a,family in [('4.2.1.s1',positive,'linear_positive'),('4.2.1.s2',-positive,'linear_negative')]:
                b=i+level;finalsign=sign if a>0 else flip(sign)
                text=rf'Реши неравенство ${lin(a,b)}{op(sign)}{fmt(a*bound+b)}$.'
                if level==2:text=rf'Реши неравенство ${lin(a,-b)}{op(sign)}{fmt(a*bound-b)}$.'
                if level==3:text=rf'Реши неравенство ${"-" if a<0 else ""}\frac{{{abs(a)}x}}{{2}}+{b}{op(sign)}{fmt(a*bound/2+b)}$.'
                add('linear',sid,level,i,text,ray(bound,finalsign),['Убери свободное слагаемое: выполни одно и то же действие с обеими частями.','Оставь x, разделив обе части на его коэффициент. '+('Коэффициент отрицательный, поэтому обязательно поменяй знак неравенства.' if a<0 else 'Коэффициент положительный, поэтому знак сохраняется.'),'Запиши полученное множество промежутком и проверь включение границы.'],family,spec={'a':a,'bound':raw(bound),'sign':sign})
            a=positive*(-1 if level==3 else 1);shift=1+i;rhs=a*(bound+shift)
            add('linear','4.2.1.brackets',level,i,rf'Реши неравенство ${a}(x+{shift}){op(sign)}{fmt(rhs)}$.',ray(bound,sign if a>0 else flip(sign)),
                ['Раскрой скобки: множитель относится к каждому слагаемому. Можно сначала разделить обе части на общий ненулевой множитель.','Собери слагаемые с x и числа отдельно. При делении на отрицательное число поменяй знак.','Запиши ответ промежутком, учитывая строгий или нестрогий знак.'],'brackets',spec={'a':a,'shift':shift,'rhs':raw(rhs),'sign':sign})
            # x в обеих частях: коэффициент справа не равен нулю и не равен коэффициенту слева.
            a=positive;bcoef=a+1+level if i%2 else a-1-level
            if bcoef==0:bcoef=-1
            c=i+1;rhs=c+(a-bcoef)*bound
            add('linear','4.2.1.both_sides',level,i,rf'Реши неравенство ${lin(a,c)}{op(sign)}{lin(bcoef,rhs)}$.',ray(bound,sign if a-bcoef>0 else flip(sign)),
                ['Перенеси слагаемые с x в одну часть, числа — в другую. При переносе слагаемое меняет знак.','Приведи подобные. Раздели на коэффициент при x: если он отрицательный, поменяй знак неравенства.','Запиши ответ промежутком.'],'both_sides',spec={'a':a,'b':bcoef,'c':c,'rhs':raw(rhs),'sign':sign})
            add('linear','4.2.1.s4',level,i,'На рисунке показано множество решений линейного неравенства. Запиши его промежутком.',value,
                ['Найди координату граничной точки.','Посмотри, в какую сторону выделен луч. Закрашенная точка входит в ответ, пустая не входит.','Запиши луч промежутком; у бесконечности ставь круглую скобку.'],'linear_axis',graph=draw(value),spec={'bound':raw(bound),'sign':sign})
            # ОГЭ: решить неравенство и выбрать рисунок. Неверные рисунки — типичные ошибки:
            # не сменили знак при делении на отрицательное, перепутали включение границы, ошиблись в границе.
            a=-positive if i%2 else positive;b=i+level;rhs=a*bound+b;finalsign=sign if a>0 else flip(sign)
            options,picked=pictures(ray(bound,finalsign),[ray(bound,flip(finalsign)),ray(bound,loose(finalsign)),ray(-bound if bound else bound+2,finalsign),ray(bound+1,finalsign)],i)
            add('linear','4.2.1.pick',level,i,pick_text.format(f'{lin(a,b)}{op(sign)}{fmt(rhs)}'),picked,
                ['Реши неравенство: перенеси свободный член, затем раздели на коэффициент при x. '+('Он отрицательный — поменяй знак неравенства.' if a<0 else 'Он положительный — знак сохраняется.'),
                 'Сверь с рисунками границу, направление луча и вид точки: закрашенная — граница входит, пустая — не входит.','Запиши номер рисунка, где совпали все три признака.'],'linear_pick','pick',
                spec={'a':a,'bound':raw(bound),'sign':sign},options=options)
            # Two different rational roots with known exact factorization.
            r1=F(-level-i%5,2 if level==3 else 1);r2=F(level+i//3,2 if level==3 else 1);coef=(-1 if i%2 else 1)*(level if level<3 else 4)
            poly=polynomial(r1,r2,coef);qset=quadratic_set(r1,r2,coef,sign)
            add('quadratic','11.2.1.s1',level,i,rf'Найди нули трёхчлена ${poly}$.',f'{raw(r1)}; {raw(r2)}',
                ['Приравняй трёхчлен к нулю. Реши квадратное уравнение: через дискриминант или разложение на множители.','Выпиши все различные корни. Для проверки подставь каждый корень в исходный трёхчлен.'],'roots','roots',spec={'r1':raw(r1),'r2':raw(r2),'a':coef})
            add('quadratic','11.2.1.product_sign',level,i,rf'Реши неравенство $({factor(r1)})({factor(r2)}){op(sign)}0$.',quadratic_set(r1,r2,1,sign),
                ['Найди нули каждого множителя и расположи их на прямой.','На каждом промежутке определи знаки множителей: одинаковые дают плюс, разные — минус.','Выбери промежутки нужного знака. Корни включаются только при нестрогом знаке.'],'product',spec={'r1':raw(r1),'r2':raw(r2),'a':1,'sign':sign})
            for sid,family in [('11.2.1.s3','coefficient'),('11.2.1.s2','quadratic'),('11.2.1.s4','closed_roots')]:
                qs=sign if sid!='11.2.1.s4' else ('<=' if i%2 else '>=')
                text=(rf'Нули трёхчлена — ${fmt(r1)}$ и ${fmt(r2)}$. Реши неравенство ${poly}{op(qs)}0$.' if sid=='11.2.1.s3' else rf'Реши неравенство ${poly}{op(qs)}0$.')
                add('quadratic',sid,level,i,text,quadratic_set(r1,r2,coef,qs),['Найди нули трёхчлена или возьми их из условия. Отметь их на прямой.','Определи знак на каждом промежутке. При положительном старшем коэффициенте снаружи двух различных корней плюс, между ними минус; при отрицательном — наоборот.','Выбери промежутки нужного знака. При строгом знаке корни исключи, при нестрогом включи.'],family,spec={'r1':raw(r1),'r2':raw(r2),'a':coef,'sign':qs})
            h=i-5+20*(level-1);a=-1 if (i//4)%2 else 1;offset=0 if i%3 else level
            expr=rf'{"-" if a<0 else ""}({factor(h)})^2'+(f'+{offset}' if offset else '')
            # For offset>0 use positive leading coefficient, so no real zeros.
            if offset:a=1;expr=rf'({factor(h)})^2+{offset}'
            xs=sp.Symbol('x',real=True);term=a*(xs-h)**2+offset
            special=sp.solve_univariate_inequality({'<':term<0,'>':term>0,'<=':term<=0,'>=':term>=0}[sign],xs,relational=False)
            add('quadratic','11.2.1.special',level,i,rf'Реши неравенство ${expr}{op(sign)}0$.',special,
                ['Квадрат любого действительного числа неотрицателен. Он равен нулю только тогда, когда выражение в скобках равно нулю.','Учти знак перед квадратом и прибавленное число. Проверь, возможно ли равенство нулю.','Сравни со знаком условия: могут подойти все числа, ни одного, одно число или все, кроме одной точки.'],'special',spec={'h':h,'a':a,'offset':offset,'sign':sign})
            add('quadratic','11.2.1.axis',level,i,'На рисунке показано множество решений квадратного неравенства. Запиши его промежутком или объединением промежутков.',qset,
                ['Прочитай обе границы и отметь, какие участки прямой выделены.','Если выделены два луча, объедини их знаком объединения. Если участок между корнями — запиши один промежуток.','Сохрани включение или исключение каждой граничной точки.'],'quadratic_axis',graph=draw(qset),spec={'r1':raw(r1),'r2':raw(r2),'a':coef,'sign':sign})
            # ОГЭ: квадратное неравенство и четыре рисунка. Ошибки: «между корнями» вместо «снаружи»,
            # включение корней, корни с неверными знаками (теорема Виета).
            options,picked=pictures(qset,[quadratic_set(r1,r2,-coef,sign),quadratic_set(r1,r2,coef,loose(sign)),quadratic_set(-r2,-r1,coef,sign),quadratic_set(r1,r2+1,coef,sign)],i)
            add('quadratic','11.2.1.pick',level,i,pick_text.format(f'{poly}{op(sign)}0'),picked,
                ['Найди нули трёхчлена и отметь их на прямой.','Определи знак трёхчлена на промежутках: при положительном старшем коэффициенте он отрицателен между корнями, при отрицательном — снаружи.',
                 'Выбери рисунок с нужными участками и правильным видом точек: при строгом знаке корни не входят.'],'quadratic_pick','pick',
                spec={'r1':raw(r1),'r2':raw(r2),'a':coef,'sign':sign},options=options)
            # Systems ask for conjunction (intersection), never a union of constraints.
            lo=F((i-6)*level,2 if level==3 else 1);hi=lo+2+level;s1='>' if i%2 else '>=';s2='<' if i%3 else '<='
            common=sp.Intersection(ray(lo,s1),ray(hi,s2))
            add('systems','4.2.2.s2',level,i,rf'Найди пересечение множеств $x{op(s1)}{fmt(lo)}$ и $x{op(s2)}{fmt(hi)}$.',common,
                ['Нарисуй каждое множество отдельно. В системе должны выполняться оба условия одновременно.','Выбери общую часть двух промежутков. Граница входит только тогда, когда удовлетворяет обоим условиям.'],'intersection',spec={'constraints':[[raw(lo),s1],[raw(hi),s2]]})
            a1=2+i%3;a2=-(2+level);b1=i+1;b2=i+2
            first=rf'{lin(a1,b1)}{op(s1)}{fmt(a1*lo+b1)}'
            second=rf'{lin(a2,b2)}{op(flip(s2))}{fmt(a2*hi+b2)}'
            add('systems','4.2.2.s1',level,i,rf'Реши систему $\begin{{cases}}{first},\\{second}.\end{{cases}}$',common,
                ['Реши каждое неравенство отдельно. При делении на отрицательное число меняй знак.','Отметь два множества решений на одной прямой и найди их пересечение.','Запиши общую часть, проверив включение границ.'],'system',spec={'constraints':[[raw(lo),s1],[raw(hi),s2]],'coefficients':[a1,a2]})
            mode=i%4
            constraints=[(lo,'>'),(hi,'<')] if mode==0 else [(hi,'>'),(lo,'<')] if mode==1 else [(lo,'>='),(hi,'>')] if mode==2 else [(lo,'<='),(lo,'>=')]
            specialset=sp.Intersection(*(ray(t,s) for t,s in constraints))
            text=rf'Реши систему $\begin{{cases}}x{op(constraints[0][1])}{fmt(constraints[0][0])},\\x{op(constraints[1][1])}{fmt(constraints[1][0])}.\end{{cases}}$'
            add('systems','4.2.2.s3',level,i,text,specialset,['Каждое неравенство задаёт свой промежуток. Найди числа, которые подходят обоим одновременно.','Если общей части нет, решений нет. Если лучи направлены в одну сторону, выбери более строгое ограничение. Совпавшие включённые границы могут дать ровно одно число.'],'system_cases',spec={'constraints':[[raw(t),s] for t,s in constraints]})
            integers=[j for j in range(int(lo)-2,int(hi)+3) if common.contains(j)]
            add('systems','4.2.2.s4',level,i,rf'Сколько целых решений имеет система $\begin{{cases}}x{op(s1)}{fmt(lo)},\\x{op(s2)}{fmt(hi)}?\end{{cases}}$',len(integers),
                ['Найди пересечение двух множеств решений.','Выпиши целые числа в общей части. Строгие границы не включай; дробные границы сами не являются целыми решениями.','Посчитай выписанные числа. В ответе нужно количество, а не список.'],'integer_count','number',spec={'constraints':[[raw(lo),s1],[raw(hi),s2]]})
            cutoff=F(i%3);restriction=ray(cutoff,'>=' if i%2 else '<=');mix=sp.Intersection(qset,restriction)
            add('systems','4.2.2.mixed',level,i,rf'Реши систему $\begin{{cases}}{poly}{op(sign)}0,\\x{op(">=" if i%2 else "<=")}{fmt(cutoff)}.\end{{cases}}$',mix,
                ['Реши квадратное неравенство: найди корни, знаки промежутков и включение границ.','Реши линейное неравенство.','Оставь только общую часть двух множеств, даже если квадратное неравенство дало два луча.'],'mixed_system',spec={'r1':raw(r1),'r2':raw(r2),'a':coef,'sign':sign,'cutoff':raw(cutoff),'cutoff_sign':'>=' if i%2 else '<='})
            add('systems','4.2.2.axis',level,i,'На рисунке показана общая часть решений двух неравенств. Запиши множество решений системы.',common,
                ['Найди участок, который выделен как общая часть решений.','Прочитай границы и вид каждой точки.','Запиши промежуток: круглая скобка для пустой точки, квадратная для закрашенной.'],'system_axis',graph=draw(common),spec={'constraints':[[raw(lo),s1],[raw(hi),s2]]})
            # ОГЭ: система и четыре рисунка. Ошибки: взяли одно неравенство вместо общей части,
            # не сменили знак во втором неравенстве, перепутали включение границ.
            options,picked=pictures(common,[ray(lo,s1),ray(hi,s2),sp.Intersection(ray(lo,loose(s1)),ray(hi,loose(s2))),sp.Intersection(ray(lo,s1),ray(hi+1,s2))],i)
            add('systems','4.2.2.pick',level,i,(r'Реши систему неравенств $\begin{{cases}}{},\\{}.\end{{cases}}$ и укажи номер рисунка, на котором изображено множество её решений.').format(first,second),picked,
                ['Реши каждое неравенство отдельно; при делении на отрицательное число поменяй знак.','Найди общую часть двух множеств — числа, которые подходят обоим неравенствам сразу.',
                 'Выбери рисунок, где выделена именно общая часть и верно показаны концы.'],'system_pick','pick',
                spec={'constraints':[[raw(lo),s1],[raw(hi),s2]]},options=options)


def rank(card,previous,pool):
    return (sum(c.get('inequality_family')==card['inequality_family'] for c in previous[-4:]),
            sum(c['answer']==card['answer'] for c in previous[-6:]))
