"""Graded motion, percentages and side ratios for OGE question 4."""
import json
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from .applied_one_practice import table
from .applied_two_practice import fmt
from .practice_math import number

NUMBER = 4
REVISION = 'applied-four-v1'
TITLES = {
    'oge4.time':'Время по расстоянию и скорости',
    'oge4.journey':'Время составного маршрута',
    'oge4.percent':'Процент от числа',
    'oge4.discount':'Цена после скидки',
    'oge4.before_discount':'Цена до скидки',
    'oge4.growth':'На сколько процентов выросла величина',
    'oge4.before_growth':'Значение до увеличения',
    'oge4.side_ratio':'Отношение сторон',
    'oge4.diagonal_ratio':'Диагональ и отношение длин',
}
BRANCHES = {
    'guided':('От простого к сложному',list(TITLES)),
    'maps':('Поездки',['oge4.time','oge4.journey']),
    'stoves':('Печи и скидки',['oge4.percent','oge4.discount','oge4.before_discount']),
    'mobile':('Мобильная связь',['oge4.growth','oge4.before_growth']),
    'paper':('Форматы бумаги',['oge4.side_ratio','oge4.diagonal_ratio']),
}
ROUTE = dict(version=REVISION,
    branches={key:dict(title=title,learning_path=path) for key,(title,path) in BRANCHES.items()},
    difficulty_levels=[
        dict(level=1,title='Базовое действие',description='Примени одну формулу к готовым данным.'),
        dict(level=2,title='Несколько действий',description='Учти единицы, проценты или несколько участков.'),
        dict(level=3,title='Формат ОГЭ',description='Используй полное условие, таблицу, план или график.'),
    ])
PREREQUISITES = {
    'oge4.journey':['oge4.time'],
    'oge4.discount':['oge4.percent'],
    'oge4.before_discount':['oge4.discount'],
    'oge4.growth':['oge4.percent'],
    'oge4.before_growth':['oge4.growth'],
    'oge4.diagonal_ratio':['oge4.side_ratio'],
}
PLANS = {
 'oge4.time':[
     'Проверь единицы расстояния и скорости. При километрах и километрах в час время получится в часах.',
     r'Раздели расстояние на скорость: $t=s/v$.',
     'Если ответ нужен в минутах, умножь часы на 60.'],
 'oge4.journey':[
     'Раздели маршрут на участки с постоянной скоростью и найди их длины.',
     'Для каждого участка раздели расстояние на его скорость.',
     'Сложи времена участков, переведи в минуты и прибавь остановки, если они указаны.'],
 'oge4.percent':[
     'Определи величину, которая принята за 100%.',
     'Раздели число процентов на 100.',
     'Умножь исходную величину на полученную дробь.'],
 'oge4.discount':[
     'Найди исходную цену и процент скидки.',
     'Вычисли, какая доля цены остаётся после скидки: из 100% вычти скидку.',
     'Умножь исходную цену на оставшуюся долю. Доставку со скидкой учитывай только при соответствующем условии.'],
 'oge4.before_discount':[
     'Уточни, что дана цена после скидки, а найти нужно первоначальную.',
     'Оставшаяся доля цены равна 100% минус процент скидки.',
     'Раздели известную цену на оставшуюся долю, записанную десятичной дробью.'],
 'oge4.growth':[
     'Найди старое и новое значения. За 100% принимается старое.',
     'Из нового значения вычти старое.',
     'Раздели прибавку на старое значение и умножь на 100.'],
 'oge4.before_growth':[
     'Выдели значение после увеличения и процент роста.',
     'Новое значение составляет 100% плюс процент роста от старого.',
     'Раздели новое значение на соответствующий множитель.'],
 'oge4.side_ratio':[
     'Прочитай, какую длину нужно разделить на какую. Приведи длины к одной единице.',
     'Раздели меньшую сторону на большую, если в условии указан именно такой порядок.',
     'Округли полученное отношение до требуемого разряда только в конце расчёта.'],
 'oge4.diagonal_ratio':[
     'Диагональ прямоугольного листа — гипотенуза треугольника с катетами, равными сторонам листа.',
     r'Найди диагональ: $d=\sqrt{a^2+b^2}$. Сохрани точность промежуточного результата.',
     'Раздели диагональ на указанную сторону и округли окончательное отношение.'],
}
EXAMPLES = {
 'oge4.time':r'Расстояние 12 км, скорость 24 км/ч. $$t=12:24=0{,}5\text{ ч},\quad0{,}5\cdot60=30\text{ мин}.$$ Ответ — 30.',
 'oge4.journey':r'Первый участок 6 км при 12 км/ч, второй 4 км при 8 км/ч. $$t=6:12+4:8=1\text{ ч}=60\text{ мин}.$$ Ответ — 60.',
 'oge4.percent':r'Найди 15% от 2000 руб. $$2000\cdot\frac{15}{100}=300.$$ Ответ — 300 руб.',
 'oge4.discount':r'Цена 2000 руб., скидка 15%. Остаётся 85% цены. $$2000\cdot0{,}85=1700.$$ Ответ — 1700 руб.',
 'oge4.before_discount':r'После скидки 20% товар стоит 1600 руб. Это 80% старой цены. $$1600:0{,}8=2000.$$ Ответ — 2000 руб.',
 'oge4.growth':r'Плата выросла с 200 до 250 руб. Прибавка $250-200=50$ руб. $$50:200\cdot100=25.$$ Рост — 25%.',
 'oge4.before_growth':r'После роста на 25% плата равна 250 руб. Это 125% старой платы. $$250:1{,}25=200.$$ Ответ — 200 руб.',
 'oge4.side_ratio':r'Стороны 210 и 297 мм. $$210:297\approx0{,}707\ldots\approx0{,}7.$$ Ответ — 0,7.',
 'oge4.diagonal_ratio':r'Стороны 6 и 8 см. $$d=\sqrt{6^2+8^2}=10,\quad d:6=\frac{10}{6}\approx1{,}7.$$ Ответ — 1,7.',
}


def tenth(value):
    return (Decimal(value.numerator)/Decimal(value.denominator)).quantize(Decimal('0.1'),rounding=ROUND_HALF_UP)


def add_variants(cards):
    def add(sid,level,index,text,value,context=None,graph=None,solution=None):
        ident=f'kb:oge4:{sid}:{level}:{index}'
        cards[ident]=dict(
            id=ident,bank_task_id=ident,source='knowledge_bank',topic='Прикладные задачи',
            subtopic=TITLES[sid],subtopic_id='oge4',skill=TITLES[sid],skill_id=sid,
            difficulty=level,statement=text,answer=str(value),answer_type='number',
            solution=solution or ' '.join(PLANS[sid]),requires_solution=False,requires_graph=False,
            graph_spec=graph,practice_context=context,workspace_type='short',
            oge_task_numbers=[4],practice_revision=REVISION,
            unit_help='Введи число без единиц измерения. Округляй только тогда, когда этого требует условие.')
    for i in range(12):
        for level in (1,2,3):
            distance=6+2*i;speed=12+4*(i%3)
            if level==1:
                text=f'За какое время в часах можно проехать {distance} км со скоростью {speed} км/ч?'
                value=Fraction(distance,speed)
            else:
                text=f'Расстояние {distance} км, скорость {speed} км/ч. Найди время в минутах.'
                value=Fraction(distance*60,speed)
                if level==3:
                    text=f'Дорога занимает {distance} клеток на плане, сторона клетки — 2 км. Скорость — {speed} км/ч. Найди время в минутах.'
                    value*=2
            add('oge4.time',level,i,text,value)
            parts=[(6+2*i,12),(4+i,8)]
            if level==1:
                parts=[(6+2*i,12),(4+i,12)]
            if level==3:
                parts.append((3+i,10))
            ctx=table(['Участок','Расстояние, км','Скорость, км/ч'],
                      [[f'{j+1}',s,v] for j,(s,v) in enumerate(parts)])
            stop=10 if level==3 else 0
            text='Найди общее время движения по всем участкам в минутах.'
            if stop:text='Найди общее время в пути в минутах, включая одну остановку на 10 минут.'
            add('oge4.journey',level,i,text,sum(Fraction(s*60,v) for s,v in parts)+stop,ctx)
            price=10000+1000*i;percent=[10,15,20,25][i%4]
            if level==1:
                text=f'Найди {percent}% от {price} рублей.'
            elif level==2:
                text=f'Печь стоит {price} руб. Скидка составляет {percent}%. Сколько рублей составляет скидка?'
            else:
                text=f'Скидка на печь №2 составляет {percent}%. Найди размер скидки в рублях по таблице.'
            ctx=table(['№ печи','Цена, руб.'],[[1,price+1000],[2,price],[3,price-2000]]) if level==3 else None
            add('oge4.percent',level,i,text,Fraction(price*percent,100),ctx)
            discounted=Fraction(price*(100-percent),100)
            text=f'Печь стоила {price} руб. После скидки {percent}% сколько рублей стоит сама печь?'
            ctx=None
            if level==2:
                text+= ' Стоимость доставки 800 руб. в цену самой печи не включай.'
            elif level==3:
                ctx=table(['Масса, кг','Цена, руб.'],[[40,price+1000],[48,price],[15,price-1000]])
                text=f'На печь массой 48 кг сделали скидку {percent}%. Найди новую цену печи по таблице.'
            add('oge4.discount',level,i,text,discounted,ctx)
            text=f'После скидки {percent}% печь стоит {fmt(discounted)} руб. Найди цену до скидки.'
            ctx=None
            if level>=2:
                ctx=table(['Печь','Скидка','Цена после скидки, руб.'],[[1,f'{percent}%',fmt(discounted)],[2,'20%',8000]])
                text='Найди цену печи №1 до скидки по таблице.'
                if level==3:text+=' Покупатель оплатил ещё 700 руб. за доставку. В исходную цену самой печи доставка не входит.'
            add('oge4.before_discount',level,i,text,price,ctx)
            old=200+20*i;growth=[10,20,25,50][i%4];new=Fraction(old*(100+growth),100)
            text=f'Плата выросла с {old} до {fmt(new)} руб. На сколько процентов она увеличилась?'
            ctx=None
            if level==2:
                old=Fraction(20+i,10);new=old*Fraction(100+growth,100)
                text=f'Трафик вырос с {fmt(old)} до {fmt(new)} ГБ. На сколько процентов он увеличился?'
            if level==3:
                ctx=table(['Год','Плата за месяц, руб.'],[[2023,old],[2024,fmt(new)]])
                text='На сколько процентов плата в 2024 году больше платы в 2023 году?'
            add('oge4.growth',level,i,text,growth,ctx)
            old_price=200+20*i;new_price=Fraction(old_price*(100+growth),100)
            text=f'После увеличения на {growth}% месячная плата равна {fmt(new_price)} руб. Сколько рублей составляла плата раньше?'
            ctx=None
            if level>=2:
                ctx=table(['Тариф','Рост','Новая плата, руб.'],[['Первый',f'{growth}%',fmt(new_price)],['Второй','15%',460]])
                text='Найди прежнюю месячную плату по первому тарифу.'
                if level==3:text+=' Разовая плата за подключение 100 руб. не входит в месячную плату.'
            add('oge4.before_growth',level,i,text,old_price,ctx)
            short=140+7*i;long=200+11*i
            text=f'Стороны листа {short} и {long} мм. Найди отношение меньшей стороны к большей. Округли до десятых.'
            ctx=None
            if level==2:
                text=f'Меньшая сторона листа {fmt(Fraction(short,10))} см, большая {long} мм. Найди отношение меньшей стороны к большей. Округли до десятых.'
            elif level==3:
                ctx=table(['Лист','Длина, мм','Ширина, мм'],[['Первый',long,short],['Второй',long+100,short+60]])
                text='Найди отношение меньшей стороны первого листа к большей. Округли до десятых.'
            add('oge4.side_ratio',level,i,text,tenth(Fraction(short,long)),ctx)
            a,b,c=[(3,4,5),(5,12,13),(8,15,17)][i%3]
            scale=i+1
            a,b,c=a*scale,b*scale,c*scale
            target=Fraction(c,a if i%2 else b)
            side='меньшей' if i%2 else 'большей'
            ctx=None
            text=f'Диагональ листа равна {c} см, {side} сторона равна {a if i%2 else b} см. Найди отношение диагонали к этой стороне. Округли до десятых.'
            if level==2:
                text=f'Стороны прямоугольного листа равны {a} и {b} см. Найди отношение диагонали к {side} стороне. Округли до десятых.'
            elif level==3:
                ctx=table(['Лист','Длина, мм','Ширина, мм'],[['Первый',b*10,a*10],['Второй',(b+5)*10,(a+3)*10]])
                text=f'По размерам первого листа найди отношение его диагонали к {side} стороне. Округли до десятых.'
            add('oge4.diagonal_ratio',level,i,text,tenth(target),ctx)
    for gi,group in enumerate(json.loads((Path(__file__).resolve().parents[1]/'data/tasks_1-25.json').read_text())):
        for ti,task in enumerate(group.get('tasks',[])):
            if task['task_number']!=4:continue
            topic=group['subtopic'];text=task['condition']
            if topic=='Путешествия':sid='oge4.journey'
            elif topic=='Печи':sid='oge4.before_discount' if 'прошлом году' in text else 'oge4.discount'
            elif topic=='Мобильная связь':sid='oge4.before_growth' if 'составляла' in text and '2018 году?' in text else 'oge4.growth'
            else:sid='oge4.diagonal_ratio' if 'диагонали' in text else 'oge4.side_ratio'
            context={**group['context']}
            context['images']=[{**image,'url':'/task-assets/'+Path(image['url']).name} for image in context.get('images',[])]
            context['text']=context['text'].replace('[TABLE]','[PRICE_TABLE]')
            add(sid,3,f'exam-{gi}-{ti}',text,task['answer'],context,solution=task.get('solution'))


def lesson(card):
    sid=card['skill_id']
    if sid not in TITLES:return None
    return dict(title=TITLES[sid],steps=[dict(action=s) for s in PLANS[sid]],
                example=[EXAMPLES[sid]],example_label='Пример на других данных',rule=PLANS[sid][-1])


def check(card,answer):
    try:correct=number(answer)==number(card['answer'])
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    return dict(correct=correct,assessment='correct' if correct else 'incorrect',
                verdict='Верно!' if correct else 'Проверь исходную величину, единицы и округление.')
