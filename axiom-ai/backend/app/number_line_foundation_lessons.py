"""Structured introductory number-line lessons with self-contained diagrams."""
import math
from fractions import Fraction as F


def step(action,detail='',items=()):return {'action':action,'detail':detail,'items':list(items)}

def for_card(card):
    if not card.get('number_line_plan'):return None
    from .number_line_practice import axis
    sid=card['skill_id'];common={'important':'','supplementary':False,'example_label':'Учебный пример — отдельная ситуация'}
    def guide(ident,title,steps,example,rule,spec=None):
        return common|{'id':ident,'title':title,'steps':steps,'example':example,'rule':rule,'example_graph_spec':spec}
    if sid=='coordinate_from_position':
        assigned=F(card.get('coordinate_value','0'));value=2 if assigned>=0 else -2
        if assigned==value:value=3 if value>0 else -3
        anchor=value-1 if value>0 else value+1
        direction='правее' if value>0 else 'левее';op='+' if value>0 else '-'
        spec=axis(min(-1,value-1),max(2,value+1),1,[(value,'E',True)],{F(0),F(1),F(anchor)})
        return guide('number_line_coordinate','Как найти координату точки на числовой прямой',[
            step('Найди два числа, подписанных на прямой.'),step('Посчитай деления между ними.','Одно деление — промежуток между двумя соседними рисками.'),
            step('Найди цену одного деления.','Из большего числа вычти меньшее и раздели разность на количество делений.'),
            step('Посчитай деления от известного числа до нужной точки.'),
            step('Определи координату точки.','Вправо прибавляй цену деления, влево — вычитай.')],
            ['В этом учебном примере между 0 и 1 одно деление. Цена деления — 1.',f'Точка E находится на одно деление {direction} числа {anchor}.',f'$$E={anchor}{op}1={value}$$'],
            'Вправо числа увеличиваются, влево — уменьшаются. Сначала найди цену деления, затем координату точки.',spec)
    if sid=='number_line_compare':
        a,b=(3,5) if card.get('comparison_values')==['2','4'] else (2,4)
        return guide('number_line_comparison','Как сравнивать числа',[
            step('Найди точки A и B на прямой.' if card.get('graph_spec') else 'Посмотри на оба числа.'),step('Определи, какое число больше.',items=['На числовой прямой число правее — больше.','Число левее — меньше.','Из двух отрицательных больше то, которое ближе к нулю.']),
            step('Выбери нужный знак:',items=[r'$>$ — первое число больше второго.',r'$<$ — первое число меньше второго.',r'$=$ — числа равны.'])],
            [f'В учебном примере {a} левее {b}: $${a}<{b}$$',r'Между этими числами ставим знак $<$.'],
            'Чем правее число на числовой прямой, тем оно больше.',axis(0,6,1,[(a,'P',True),(b,'Q',True)]))
    if sid=='1.3.5.s4':
        value=F(1,5) if F(card.get('target_value','0'))!=F(1,5) else F(3,5)
        num=int(value*10)
        spec=axis(0,1,F(1,10),[(value,'E',True)],{F(0),F(1)})
        return guide('number_line_fraction_point','Как найти точку, соответствующую числу на прямой',[
            step('Найди числа 0 и 1 на координатной прямой.'),step('Посчитай равные деления между 0 и 1.','Считай промежутки между рисками, а не сами риски.'),
            step('Найди цену одного деления.','Раздели 1 на количество делений.'),step('Отсчитай нужное расстояние от нуля.','Для отрицательного числа двигайся влево, для положительного — вправо. Обыкновенную дробь можно перевести в десятичную или отсчитывать доли единицы.'),
            step('Запиши букву точки на этом месте.')],
            ['В учебном примере между 0 и 1 — 10 делений.',r'$$1:10=0{,}1$$',f'Число $0{{,}}{num}$ находится на делении №{num} справа от нуля. На этом рисунке это точка E.'],
            'Сначала найди цену деления, затем отсчитай расстояние от нуля.',spec)
    if sid=='distance_to_zero':
        family=card.get('number_line_family')
        if family in ('nearest','farthest'):
            near=family=='nearest';word='ближайшую' if near else 'самую далёкую';rule='наименьшим' if near else 'наибольшим'
            return guide('number_line_nearest' if near else 'number_line_farthest',f'Как найти {word} к нулю точку' if near else 'Как найти самую далёкую от нуля точку',[
                step('Найди ноль на числовой прямой.'),step('Посмотри на все отмеченные точки.'),step('Сравни расстояния от каждой точки до нуля.','Можно посчитать деления. Учитывай точки с обеих сторон от нуля.'),
                step(f'Выбери точку с {rule} расстоянием до нуля.')],
                ['В учебном примере P имеет координату −3, Q — 2, R — 0,5.', 'Ближе всего к нулю точка R: её расстояние до нуля — 0,5.' if near else 'Дальше всего от нуля точка P: её расстояние до нуля — 3.'],
                f'Выбирай точку с {rule} модулем координаты. Неважно, справа она или слева от нуля.',axis(-4,3,F(1,2),[(-3,'P',True),(2,'Q',True),(F(1,2),'R',True)],{F(-4),F(-2),F(0),F(2)}))
        distance=2 if str(card.get('answer'))!='2' else 3
        return guide('number_line_distance','Как найти расстояние от точки до нуля',[
            step('Найди ноль и нужную точку на прямой.'),step('Определи цену одного деления по подписанным числам.'),step('Посчитай деления от точки до нуля.'),
            step('Умножь количество делений на цену одного деления.'),step('Запиши неотрицательное число.','Если точка левее нуля, минус в ответе не нужен.')],
            [f'В учебном примере цена деления — 1. От точки E до нуля — {distance} деления.',f'$${distance}\\cdot1={distance}$$'],
            'Расстояние до нуля равно модулю координаты. Оно не бывает отрицательным.',axis(-4,2,1,[(-distance,'E',True)],{F(-distance),F(0),F(1)}))
    if sid=='1.6.1.s2':
        examples=[5,6,7,8,10,11,12,13,14,15,17,18,19,20,21,22,23,24,26,27,28,29,30,31,32,33,34,35]
        assigned=card.get('target_radicand',5);index=(assigned*7+card['difficulty'])%len(examples)
        n=examples[index] if examples[index]!=assigned else examples[(index+1)%len(examples)];k=math.isqrt(n);nextk=k+1
        if card.get('number_line_kind')=='point':
            others=[v for v in range(k*k+1,nextk*nextk) if v!=n]
            nums=[n,others[0],others[len(others)//2],others[-1]]
            spec=axis(k,nextk,F(1,10),[(math.sqrt(v),name,True) for v,name in zip(nums,'PQRS')],{F(k),F(nextk)})
            return guide('number_line_root_point','Как найти точку, соответствующую квадратному корню',[
                step('Найди ближайшие полные квадраты по обе стороны от числа под корнем.'),step('Извлеки корни из этих квадратов.','Так определишь, между какими целыми числами находится нужный корень.'),
                step('Найди этот промежуток на числовой прямой.'),step('Уточни положение корня, если точек несколько.','Сравни число под корнем с квадратами соседних делений.'),step('Запиши букву нужной точки.')],
                [f'В отдельном примере ищем $\\sqrt{{{n}}}$.',f'$${k*k}<{n}<{nextk*nextk}$$',f'$${k}<\\sqrt{{{n}}}<{nextk}$$',f'$\\sqrt{{{n}}}\\approx {math.sqrt(n):.2f}$'.replace('.','{,}')+' — на этом учебном рисунке это точка P.'],
                'Сначала найди целые границы корня, затем уточни его место на прямой.',spec)
        return guide('number_line_root_bounds','Как определить целые границы квадратного корня',[
            step('Посмотри на число под корнем.'),step('Найди ближайшие полные квадраты по обе стороны от него.'),step('Извлеки корни из найденных квадратов.'),
            step('Запиши, между какими целыми числами находится корень.','Если задание просит номер варианта, выбери вариант с этими границами.')],
            [f'В учебном примере ищем $\\sqrt{{{n}}}$.',f'$${k*k}<{n}<{nextk*nextk}$$',f'$$\\sqrt{{{k*k}}}<\\sqrt{{{n}}}<\\sqrt{{{nextk*nextk}}}$$',f'$${k}<\\sqrt{{{n}}}<{nextk}$$'],
            'Найди полные квадраты по обе стороны от числа под корнем и извлеки из них корни.')
    if sid=='number_line_intervals':
        left,right=(1,4) if card.get('interval',{}).get('left')!='1' else (-2,1)
        return guide('number_line_interval','Как определить, принадлежит ли число промежутку',[
            step('Найди границы промежутка.','Это числа в скобках.'),step('Посмотри на скобку у каждой границы:',items=['Квадратная скобка — граница входит в промежуток.','Круглая скобка — граница не входит в промежуток.']),
            step('Проверь каждый вариант.','Число должно быть между границами с учётом того, входят ли сами границы.'),step('Выбери подходящий вариант.')],
            [f'Учебный промежуток: $$[{left};{right})$$',f'$${left}\\le x<{right}$$',f'Число {left} входит в этот промежуток, а число {right} — нет.'],
            'Закрашенная точка и квадратная скобка включают границу. Пустая точка и круглая скобка её исключают.',axis(left-1,right+1,1,[(left,'',True),(right,'',False)],shading=[(left,right)]))
    return None
