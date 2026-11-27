"""Тренировка №22. Эталонные построения хранятся только на сервере."""
from fractions import Fraction
import json
import math
import re

from .arithmetic_progression_lessons import template
from .equation_math import answer_values
from .graph_grader import _student_values
from .inequality_math import parse_set

NUMBER = 22
REVISION = 'graph22-v1'
ROUTE_FILE = 'graph22_practice_routes.json'
CARD_FLAG = 'graph22_card'

GUIDES = {
    '13.1.3.s1': ('Вершина параболы и уровни', 'Найди вершину и направление ветвей.',
                   'Проверь уровни ниже вершины, через вершину и выше неё.'),
    '13.1.3.s2': ('Парабола с выколотой точкой', 'Сначала выпиши ОДЗ исходной дроби.',
                   'Сократи множитель и построй параболу с выколотой точкой. Проверь уровень вершины и уровень выколотой точки отдельно.'),
    '13.1.3.s4': ('Парабола и наклонная прямая', 'Приравняй формулу параболы к kx.',
                   'Проверь отдельно касание и прохождение прямой через выколотую точку. Учитывай ОДЗ при подсчёте корней.'),
    '13.1.2.s1': ('Гипербола и асимптоты', 'Определи, при каком x знаменатель обращается в ноль.',
                   'Найди горизонтальный уровень, которого гипербола не достигает.'),
    '13.1.2.s2': ('Гипербола с выколотой точкой', 'Выпиши все ограничения до сокращения.',
                   'Отличай вертикальную асимптоту от выколотой точки с конечной ординатой.'),
    '13.1.2.s4': ('Гипербола и прямая y=kx', 'Приравняй формулы и получи уравнение для x².',
                   'Проверь, в каком случае один из двух корней будет исключён из ОДЗ.'),
    '13.1.1.s1': ('Формулы и границы участков', 'Для каждого участка выпиши его условие на x.',
                   'Посмотри, какой участок включает границу. На другом участке отметь её незакрашенной точкой.'),
    '13.1.1.s2': ('Модуль и число пересечений', 'Найди, где выражение под модулем отрицательно.',
                   'Отрази этот участок относительно оси x. Проверь уровни через вершину отражённой дуги и через нули функции.'),
    '13.1.1.s4': ('Кусочная функция и прямая y=m', 'Найди диапазон значений каждой ветви с учётом её границ.',
                   'Разбей ось m по граничным уровням. На каждом промежутке посчитай пересечения со всеми ветвями.'),
}
TITLES = {sid: guide[0] for sid, guide in GUIDES.items()}


def signed(value):
    return f'{value:+}' if value else ''


def parabola(h=0,b=0, a=1, **domain):
    return dict(type='parabola',a=a,b=-2*a*h,c=a*h*h+b,**domain)


def hyperbola(a, h=0, k=0, **domain):
    return dict(type='hyperbola',a=a,h=h,k=k,**domain)


def line(a,b,**domain):
    return dict(type='line',a=a,b=b,**domain)


def draw(formula, parameter, count):
    verb = 'не имеет' if count.startswith('ни ') else 'имеет'
    return f'Построй график функции $y={formula}$. При каких значениях параметра прямая ${parameter}$ {verb} с графиком {count}?'


def tidy(text):
    """Единичный множитель и лишние скобки в сгенерированных формулах: 1(x-1) → (x-1), y=1x → y=x, (x)(…) → x(…)."""
    text = re.sub(r'(?<![\d.,}\w])1(?=x\b|\()', '', text)
    return re.sub(r'\(x\)\(', 'x(', text)


def fraction(a,b):
    return rf'\dfrac{{{a}}}{{{b}}}'


def shift(h):
    return 'x' if h==0 else f'(x{signed(-h)})'


def short(sid, level, family, statement, answer, solution, kind='values'):
    return sid,level,family,statement,str(answer),solution,kind,None


def full(sid, family, formula, parameter, count, answer, solution, curves, holes=(), kind='values'):
    return sid,3,family,draw(formula,parameter,count),answer,solution,kind,dict(curves=curves,holes=holes)


def quadratic(i):
    h=i%4-1
    b=i//2-2
    p=f'{shift(h)}^2{signed(b)}'
    sid='13.1.3.s1'
    yield short(sid,1,'Ордината вершины',f'Найди ординату вершины параболы $y={p}$.',b,f'Квадрат равен нулю при $x={h}$, поэтому ордината вершины равна {b}.')
    yield short(sid,2,'Горизонтальный уровень',f'Сколько общих точек у $y={p}$ и $y={b+1+i%2}$?',2,'Уровень выше вершины и пересекает обе ветви.')
    yield full(sid,'Уровень касания',p,'y=m','ровно одну общую точку',str(b),f'Парабола направлена вверх, вершина ({h}; {b}). Уровень через вершину имеет одну общую точку. Ниже нет пересечений, выше их два.',[parabola(h,b)])

    c=h+1+i%2
    y=b+(c-h)**2
    q=fraction(f'({shift(c)})({p})',shift(c))
    sid='13.1.3.s2'
    yield short(sid,1,'Исключённая абсцисса',f'Какое значение x исключено из области определения $y={q}$?',c,f'Исходный знаменатель равен нулю при $x={c}$.')
    yield short(sid,2,'Уровень выколотой точки',f'При какой ординате выколота точка у $y={q}$?',y,f'Подставляем {c} в упрощённую формулу и получаем {y}.')
    yield full(sid,'Вершина и выколотая точка',q,'y=m','ровно одну общую точку',f'{b}; {y}',f'После сокращения остаётся парабола с вершиной ({h}; {b}) и выколотой точкой ({c}; {y}). Уровень вершины даёт одну точку. На уровне выколотой точки из двух пересечений остаётся одно.',[parabola(h,b)],[(c,y)])

    a=2+i//2
    c=(-1)**i
    base=f'x^2+{a*a}'
    q=fraction(f'{shift(c)}({base})',shift(c))
    sid='13.1.3.s4'
    yield short(sid,1,'Коэффициент по точке',f'Какой коэффициент k нужен, чтобы $y=kx$ прошла через точку $({c}; {a*a+1})$?',(a*a+1)*c,'Подставь координаты точки в y=kx и раздели ординату на абсциссу.')
    k=(a*a+1)*c
    yield short(sid,2,'Прямая через выколотую точку',f'При каком k прямая $y=kx$ проходит через выколотую точку графика $y={q}$?',k,f'При x={c} ордината выколотой точки равна {a*a+1}. Делим её на x и получаем {k}.')
    yield full(sid,'Касание или потеря пересечения',q,'y=kx','ровно одну общую точку',f'{-2*a}; {2*a}; {k}',f'Приравниваем формулы и получаем x²−kx+{a*a}=0 при x≠{c}. При k=±{2*a} дискриминант нулевой, корень допустим. При k={k} один из двух корней равен {c} и выколот. При остальных k остаётся ноль или две точки.',[parabola(0,a*a)],[(c,a*a+1)])


def rational(i):
    a=(2+i%4)*(-1)**(i//4)
    h=i%3-1
    b=i//3-1
    q=fraction(a,shift(h))+signed(b)
    sid='13.1.2.s1'
    yield short(sid,1,'Абсцисса асимптоты',f'При каком x находится вертикальная асимптота $y={q}$?',h,f'Знаменатель обращается в ноль при x={h}.')
    yield short(sid,2,'Уровень асимптоты',f'Какое значение y не принимает функция $y={q}$?',b,f'Дробь с ненулевым числителем никогда не равна нулю, значит y≠{b}.')
    yield full(sid,'Уровень без пересечений',q,'y=m','ни одной общей точки',str(b),f'Вертикальная асимптота x={h}, горизонтальная y={b}. При любом другом m уравнение имеет ровно один допустимый корень.',[hyperbola(a,h,b)])

    c=(-1)**(i//4)*(1+i%2)
    a=c*c*(1+i%4)
    y=a//c
    q=fraction(f'{a}{shift(c)}',f'x{shift(c)}')
    sid='13.1.2.s2'
    yield short(sid,1,'Два ограничения',f'Перечисли запрещённые значения x для $y={q}$.','0; '+str(c),f'Знаменатель обращается в ноль при 0 и {c}.')
    yield short(sid,2,'Ордината выколотой точки',f'Найди ординату выколотой точки графика $y={q}$.',y,f'После сокращения подставляем {c} в {a}/x и получаем {y}.')
    yield full(sid,'Два уровня без пересечений',q,'y=m','ни одной общей точки',f'0; {y}',f'Сокращаем до {a}/x при x≠0 и x≠{c}. Уровень 0 не достигается. Уровень {y} достигался бы только при выколотом x={c}.',[hyperbola(a)],[(c,y)])

    a*=(-1)**(i//2)
    y=a//c
    q=fraction(f'{a}{shift(c)}',f'x{shift(c)}')
    sid='13.1.2.s4'
    yield short(sid,1,'Прямая через исключённую точку',f'При каком k прямая $y=kx$ проходит через выколотую точку графика $y={q}$?',a//(c*c),f'Точка ({c}; {y}) лежит на прямой при k={y}/{c}.')
    yield short(sid,2,'Два корня и одна точка',f'Сколько пересечений у графика $y={q}$ с прямой $y={a//(c*c)}x$?',1,f'Уравнение даёт x=±{abs(c)}. Значение {c} исключено, остаётся один корень.')
    yield full(sid,'Наклонная прямая и выколотая точка',q,'y=kx','ровно одну общую точку',str(a//(c*c)),f'При k=0 пересечений нет. При k≠0 получаем x²={a}/k, и при положительной правой части есть два кандидата. Ровно один остаётся при исключении x={c}, то есть при k={a//(c*c)}.',[hyperbola(a)],[(c,y)])


def piecewise(i):
    h=i%4-1
    b=i//2-2
    delta=2+i%2
    left=f'x{signed(b+delta-h)}'
    right=f'{shift(h)}^2{signed(b)}'
    q=rf'\begin{{cases}}{left},&x<{h},\\{right},&x\ge {h}.\end{{cases}}'
    curves=[line(1,b+delta-h,xMax=h,rightClosed=False),parabola(h,b,xMin=h)]
    sid='13.1.1.s1'
    yield short(sid,1,'Значение на границе',f'Найди значение при $x={h}$ функции $y={q}$',b,'Граница входит в правую ветвь. Подставляем x в правую формулу.')
    yield short(sid,2,'Значение слева от границы',f'Найди значение при $x={h-1}$ функции $y={q}$',b+delta-1,'Точка левее границы. Подставляем x в левую формулу.')
    yield full(sid,'Граничный уровень двух участков',q,'y=m','ровно две общие точки',f'[{b}; {b+delta})',f'Левая ветвь принимает y<{b+delta}, правая — y≥{b}. Каждая ветвь даёт по одному пересечению на своих уровнях. Два пересечения получаются на их общем диапазоне.',curves,kind='interval')

    a=1+i%2
    h=i//2-1
    b=a*a
    q=rf'\left|{shift(h)}^2-{b}\right|'
    curves=[parabola(h,-b,xMax=h-a,rightClosed=False),parabola(h,b,a=-1,xMin=h-a,xMax=h+a),parabola(h,-b,xMin=h+a,leftClosed=False)]
    sid='13.1.1.s2'
    yield short(sid,1,'Нули под модулем',f'Перечисли нули функции $y={q}$.',f'{h-a}; {h+a}',f'Модуль равен нулю, когда квадрат равен {b}.')
    yield short(sid,2,'Пересечения на промежуточном уровне',f'Сколько общих точек у графика $y={q}$ и $y={Fraction(b,2)}$?',4,'Уровень строго между нулём и вершиной отражённой дуги пересекает четыре части графика.')
    yield full(sid,'Четыре пересечения с графиком модуля',q,'y=m','ровно четыре общие точки',f'(0; {b})',f'Участок между {h-a} и {h+a} отражается вверх. На уровнях между 0 и {b} есть два пересечения с дугой и два с внешними ветвями. На самих граничных уровнях пересечений меньше.',curves,kind='interval')

    h=i%4-1
    b=i//2-2
    delta=2+i%2
    # This time the parabola contains its vertex and parts of both arms.
    q=rf'\begin{{cases}}x{signed(b+delta-h+1)},&x<{h-1},\\{shift(h)}^2{signed(b)},&x\ge {h-1}.\end{{cases}}'
    curves=[line(1,b+delta-h+1,xMax=h-1,rightClosed=False),parabola(h,b,xMin=h-1)]
    sid='13.1.1.s4'
    yield short(sid,1,'Уровень стыка правой ветви',f'Найди ординату закрашенной граничной точки правой ветви $y={q}$',b+1,'Подставляем граничное x в правую формулу. Правая ветвь включает границу.')
    yield short(sid,2,'Сумма пересечений ветвей',f'Сколько пересечений у графика $y={q}$ и $y={b+1}$?',3,'Две точки лежат на параболе, включая граничную. Ещё одна лежит на левой прямой.')
    yield full(sid,'Уровни с одним пересечением',q,'y=m','ровно одну общую точку',rf'(-\infty; {b})\cup[{b+delta}; +\infty)',f'Левая ветвь даёт одну точку при m<{b+delta}. Правая даёт 0 точек при m<{b}, одну при m={b} и m>{b+1}, две при {b}<m≤{b+1}. Складываем числа точек на каждом диапазоне.',curves,kind='interval')


def add_variants(cards):
    for build in (quadratic,rational,piecewise):
        for i in range(8):
            for sid,level,family,statement,answer,solution,kind,graph in build(i):
                sub,skill=sid.rsplit('.',1)
                ident=f'kb:{sub}:P22-{skill}-{level}-{i:02}'
                cards[ident]=dict(
                    id=ident,bank_task_id=ident,source='knowledge_bank',subtopic_id=sub,
                    topic='Графики второй части ОГЭ',subtopic=TITLES[sid],skill_id=sid,skill=TITLES[sid],
                    statement=tidy(statement),answer=answer,solution=tidy(solution),answer_type=kind,
                    workspace_type='graph' if graph else 'short',requires_graph=bool(graph),
                    requires_solution=False,graph_spec=None,graph22_reference=graph,
                    oge_task_numbers=[NUMBER],difficulty=level,practice_revision=REVISION,graph22_card=True,
                    unit_help='Запиши промежутки через «или» или знак объединения.' if kind=='interval'
                    else 'Если значений несколько, перечисли их через точку с запятой.',
                    expression_family=family,
                )


def answer_matches(card,answer):
    try:
        parameter='k' if 'y=kx' in card['statement'] else 'm'
        answer=answer.strip().strip('$')
        if card['answer_type']=='interval':
            answer=re.sub(rf'^{parameter}\s*(?:\\in\b|∈)\s*','',answer)
            return parse_set(answer)==parse_set(card['answer'])
        variables='my' if parameter=='m' and card['graph22_reference'] else parameter
        answer=re.sub(rf'\b[{variables}]\s*=\s*','',answer)
        return answer_values(answer)==answer_values(card['answer'])
    except (ValueError,TypeError,SyntaxError,ZeroDivisionError,OverflowError,RecursionError):
        return False


def lesson(card):
    if not card.get(CARD_FLAG):
        return None
    title,first,second=GUIDES[card['skill_id']]
    return dict(template(title,[first,second],'',[],second),id=card['skill_id'])


def _coordinates(point):
    return float(point['x']),float(point['y'])


def _close(a,b,tolerance=1e-6):
    return abs(a-b)<=tolerance


def _values(curves,x):
    values=[]
    for curve in curves:
        lo=curve.get('xMin')
        hi=curve.get('xMax')
        if lo is not None and (x<float(lo) or (_close(x,float(lo)) and curve.get('leftClosed') is False)):
            continue
        if hi is not None and (x>float(hi) or (_close(x,float(hi)) and curve.get('rightClosed') is False)):
            continue
        if curve.get('type')=='piecewise':
            branches=[]
            for branch in curve.get('branches',[]):
                if branch.get('vertical'):
                    raise ValueError('Вертикальный участок не задаёт функцию.')
                if branch.get('kind')=='ray':
                    if branch.get('originClosed') is False and _close(x,float(branch['originX'])):
                        continue
                elif ((branch.get('leftClosed') is False and _close(x,float(branch['xMin'])))
                      or (branch.get('rightClosed') is False and _close(x,float(branch['xMax'])))):
                    continue
                branches.append(branch)
            curve={**curve,'branches':branches}
        values.extend(_student_values({'curves':[curve]},x))
    return values


def _auxiliary_line(curve,diagonal):
    return (curve.get('type')=='line' and not curve.get('vertical') and curve.get('x') is None
            and _close(float(curve['b' if diagonal else 'a']),0))


def _matches_graph(reference,graph,diagonal=False):
    solid=[c for c in graph.get('curves',[]) if c.get('line_style',c.get('lineStyle'))!='dashed']
    if len(solid)>16:
        return False
    auxiliary=[c for c in solid if _auxiliary_line(c,diagonal)]
    curves=[c for c in solid if not _auxiliary_line(c,diagonal)]
    points=[p for p in graph.get('points',[]) if p.get('closed') is False]
    closed_points=[p for p in graph.get('points',[]) if p.get('closed') is not False]
    if (not curves or len(curves)>16 or len(points)+len(closed_points)>40
            or any(c.get('vertical') or c.get('type') not in {'line','parabola','hyperbola','cubic','sqrt','piecewise'} for c in curves)):
        return False
    ref_curves=reference['curves']
    holes=reference['holes']
    critical={-32,32}
    for curve in [*ref_curves,*curves]:
        for key in ('xMin','xMax','h'):
            if curve.get(key) is not None:
                critical.add(float(curve[key]))
        for branch in curve.get('branches',[]):
            for key in ('xMin','xMax','originX'):
                if branch.get(key) is not None:
                    critical.add(float(branch[key]))
        for gap in curve.get('gaps',[]):
            critical.update(map(float,gap))
    critical.update(x for x,_ in holes)
    critical.update(_coordinates(p)[0] for p in points)
    if not all(math.isfinite(x) and abs(x)<=1e4 for x in critical):
        return False

    for x,y in holes:
        if not any(_close(x,px) and _close(y,py,.04) for px,py in map(_coordinates,points)):
            return False
    for point in closed_points:
        x,y=_coordinates(point)
        if any(_close(x,hx) and _close(y,hy,.04) for hx,hy in holes):
            return False
        if not any(_close(y,value,.04) for value in _values([*ref_curves,*auxiliary],x)):
            return False
    samples=set(critical)
    samples.update({min(critical)-1,max(critical)+1})
    ordered=sorted(critical)
    for lo,hi in zip(ordered,ordered[1:]):
        samples.update(lo+(hi-lo)*i/6 for i in range(1,6))
    samples.update(range(-12,13))
    for x in samples:
        expected=[y for y in _values(ref_curves,x) if not any(_close(x,hx) and _close(y,hy) for hx,hy in holes)]
        actual=[y for y in _values(curves,x) if not any(
            _close(x,px) and _close(y,py,.04) for px,py in map(_coordinates,points))]
        if not all(math.isfinite(y) for y in actual):
            return False
        if any(not any(_close(a,b,.04) for b in actual) for a in expected):
            return False
        if any(not any(_close(a,b,.04) for b in expected) for a in actual):
            return False
    return True


def _answer_from_solution(workspace,diagonal):
    steps=(workspace.get('solution') or {}).get('steps') or []
    last=next((step.get('latex','').strip() for step in reversed(steps) if step.get('latex','').strip()),'')
    # Read an explicit final assignment, including the horizontal test line y=m.
    variables='k' if diagonal else 'my'
    last=re.sub(r'\\(?:text|mathrm)\{[^{}]*\}', ' ',last)
    last=re.sub(r'\\[,;!]|\\quad\b',' ',last).strip().strip('$').strip()
    match=re.fullmatch(rf'[{variables}]\s*=\s*([+−-]?\d+(?:[.,]\d+|/\d+)?)(?:\s+[А-Яа-яЁё].*)?',last)
    return match[1] if match else ''


def _answer_from_graph_labels(graph):
    values=set()
    for curve in graph.get('curves',[]):
        if not _auxiliary_line(curve,False):
            continue
        label=(curve.get('label') or '').strip().strip('$')
        match=re.fullmatch(r'y\s*=\s*([+−-]?\d+(?:[.,]\d+|/\d+)?)',label)
        if not match:
            continue
        value=Fraction(match[1].replace('−','-').replace(',','.'))
        if _close(float(value),float(curve['b'])):
            values.add(value)
    return str(next(iter(values))) if len(values)==1 else ''


def check(card,answer,solution):
    reference=card['graph22_reference']
    if not reference:
        return {'assessment':'correct' if answer_matches(card,answer) else 'incorrect'}
    diagonal='y=kx' in card['statement']
    try:
        workspace=json.loads(solution)
        graph=workspace.get('graph') or {}
        if not answer.strip() and card['answer_type']!='interval':
            answer=_answer_from_solution(workspace,diagonal)
            if not answer and not diagonal:
                answer=_answer_from_graph_labels(graph)
        correct_graph=_matches_graph(reference,graph,diagonal)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,ZeroDivisionError):
        correct_graph=False
    correct_answer=answer_matches(card,answer)
    if correct_graph and correct_answer:
        return {'assessment':'correct'}
    if correct_graph:
        return {'assessment':'partial','verdict':'График верный. Укажи значения параметра в поле ответа и проверь количество пересечений.'}
    if correct_answer:
        return {'assessment':'partial','verdict':'Значения параметра верны. Проверь построение, границы участков и выколотые точки.'}
    return {'assessment':'incorrect'}
