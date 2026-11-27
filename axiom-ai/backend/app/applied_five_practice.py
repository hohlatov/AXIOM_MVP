"""Graded price comparisons, fuel and tariffs based on OGE question 5."""
import json
import re
from fractions import Fraction
from pathlib import Path

from .applied_one_practice import table
from .applied_two_practice import fmt
from .practice_math import number

NUMBER = 5
REVISION = 'applied-five-v1'
TITLES = {
 'oge5.purchase':'Стоимость набора товаров',
 'oge5.shops':'Сравнение стоимости в магазинах',
 'oge5.fuel':'Расход топлива на участок',
 'oge5.equal_fuel':'Равный расход на двух маршрутах',
 'oge5.radius':'Радиус арки',
 'oge5.tariff_cost':'Расчёт стоимости тарифа',
 'oge5.tariff_compare':'Выбор самого дешёвого тарифа',
 'oge5.year_compare':'Сравнение расходов за период',
}
BRANCHES = {
 'guided':('От простого к сложному',list(TITLES)),
 'shops':('Покупки',['oge5.purchase','oge5.shops']),
 'fuel':('Расход топлива',['oge5.fuel','oge5.equal_fuel']),
 'stoves':('Арка печи',['oge5.radius']),
 'mobile':('Интернет и тарифы',['oge5.tariff_cost','oge5.tariff_compare','oge5.year_compare']),
}
ROUTE = dict(version=REVISION,
 branches={key:dict(title=title,learning_path=path) for key,(title,path) in BRANCHES.items()},
 difficulty_levels=[
  dict(level=1,title='Базовый расчёт',description='Вычисли стоимость, расход или длину по готовым данным.'),
  dict(level=2,title='Несколько действий',description='Объедини расчёты и прочитай данные таблицы.'),
  dict(level=3,title='Формат ОГЭ',description='Выбери решение по полному условию и сравни итоговые значения.'),
 ])
PREREQUISITES = {
 'oge5.shops':['oge5.purchase'],
 'oge5.equal_fuel':['oge5.fuel'],
 'oge5.tariff_compare':['oge5.tariff_cost'],
 'oge5.year_compare':['oge5.tariff_compare'],
}
PLANS = {
 'oge5.purchase':['Найди цену за единицу товара и требуемое количество.',
                  'Для каждого товара умножь цену на количество.',
                  'Сложи стоимости всех товаров. Проверь, что количество указано в тех же единицах, что цена.'],
 'oge5.shops':['Рассчитай стоимость всего набора отдельно в каждом магазине.',
               'Сравни полные суммы. Все товары набора покупают в одном магазине.',
               'Запиши минимальную стоимость, если вопрос просит именно стоимость, а не номер магазина.'],
 'oge5.fuel':['Выпиши длину участка и расход в литрах на 100 км.',
              'Раздели расстояние на 100, чтобы узнать долю от 100 км.',
              'Умножь эту долю на расход. Для разных дорог вычисли расход отдельно и сложи. Если спрашивают, сколько долить, вычти остаток в баке из нужного топлива.'],
 'oge5.equal_fuel':['Обозначь неизвестный расход на 100 км буквой $x$.',
                    'Вырази количество топлива на каждом маршруте: расстояние умножается на расход и делится на 100.',
                    'Приравняй два количества топлива и реши уравнение. Ответ — расход на 100 км, а не топливо за всю поездку.'],
 'oge5.radius':['Найди центр окружности и точку, где арка соединяется с вертикальным краем.',
                'Проведи радиус к этой точке. Горизонтальный катет — половина ширины кожуха, вертикальный — высота края.',
                r'По теореме Пифагора $R=\sqrt{(w/2)^2+h^2}$. Полную ширину перед подстановкой раздели пополам.'],
 'oge5.tariff_cost':['Выпиши абонентскую плату, включённый трафик и цену сверх лимита.',
                     'Вычисли превышение. Если расход не больше включённого пакета, доплата равна нулю.',
                     'Прибавь доплату к абонентской плате. Для тарифа без абонентской платы оплачивается весь трафик.'],
 'oge5.tariff_compare':['По одному и тому же расходу вычисли стоимость каждого тарифа.',
                        'Учти абонентскую плату и доплату только за превышение включённого лимита.',
                        'Сравни итоговые стоимости и запиши наименьшую сумму.'],
 'oge5.year_compare':['Рассчитай стоимость каждого месяца по каждому тарифу.',
                      'Сложи месяцы отдельно для старого и нового тарифа. Условия перехода могут требовать строго меньших расходов.',
                      'После выбора тарифа запиши величину, которую спрашивают: месячную абонентскую плату, годовую сумму или экономию.'],
}
EXAMPLES = {
 'oge5.purchase':r'Нужно 2 л молока по 50 руб. и 3 кг картофеля по 20 руб. $$2\cdot50+3\cdot20=100+60=160.$$ Набор стоит 160 руб.',
 'oge5.shops':r'В первом магазине набор стоит $2\cdot50+3\cdot20=160$ руб., во втором — $2\cdot45+3\cdot30=180$ руб. Минимальная стоимость — 160 руб.',
 'oge5.fuel':r'Путь 50 км, расход 8 л на 100 км. $$50:100\cdot8=4.$$ На поездку уйдёт 4 л.',
 'oge5.equal_fuel':r'Первый путь — 40 км шоссе, второй — 20 км шоссе и 15 км просёлка. На просёлке расход 8 л на 100 км. $$40x=20x+15\cdot8,\quad20x=120,\quad x=6.$$ На шоссе расход — 6 л на 100 км.',
 'oge5.radius':r'Ширина кожуха 12 см, высота вертикального края 8 см. Половина ширины $12:2=6$ см. $$R=\sqrt{6^2+8^2}=\sqrt{100}=10.$$ Радиус — 10 см.',
 'oge5.tariff_cost':r'Плата 200 руб., включено 100 МБ, расход 150 МБ, сверх лимита — 2 руб./МБ. $$200+(150-100)\cdot2=300.$$ Стоимость — 300 руб.',
 'oge5.tariff_compare':r'При расходе 150 МБ тариф без абонентской платы по 3 руб./МБ стоит $150\cdot3=450$ руб. Тариф за 300 руб. с включёнными 200 МБ стоит 300 руб. Минимальная стоимость — 300 руб.',
 'oge5.year_compare':r'За год старый тариф стоил 4200 руб. плюс 900 руб. доплат, новый стоил бы 400 руб. в месяц без доплат. $$4200+900=5100,\quad400\cdot12=4800.$$ Новый дешевле. Если спрашивают его месячную плату, ответ — 400 руб.',
}


def fee(base, included, extra_rate, usage):
    return base + max(Fraction(0), usage-included)*extra_rate


def add_variants(cards):
    def add(sid,level,index,text,value,context=None,graph=None,solution=None):
        ident=f'kb:oge5:{sid}:{level}:{index}'
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',
            topic='Прикладные задачи',subtopic=TITLES[sid],subtopic_id='oge5',
            skill=TITLES[sid],skill_id=sid,difficulty=level,statement=text,
            answer=str(value),answer_type='number',solution=solution or ' '.join(PLANS[sid]),
            requires_solution=False,requires_graph=False,graph_spec=graph,practice_context=context,
            workspace_type='short',oge_task_numbers=[5],practice_revision=REVISION,
            unit_help='Введи число без единиц измерения. Округляй только по условию.')
    for i in range(12):
        for level in (1,2,3):
            quantities=[2+i%3,3,2]
            prices=[45+i,25+2*i,70+3*i]
            n=level
            rows=[['Молоко, л',prices[0]],['Картофель, кг',prices[1]],['Яблоки, кг',prices[2]]][:n]
            ctx=table(['Товар и единица','Цена за единицу, руб.'],rows)
            names=['л молока','кг картофеля','кг яблок']
            order=', '.join(f'{quantities[j]} {names[j]}' for j in range(n))
            add('oge5.purchase',level,i,'Сколько стоит набор: '+order+'?',sum(quantities[j]*prices[j] for j in range(n)),ctx)
            count=2 if level==1 else 3 if level==2 else 4
            shop_prices=[[45+i+5*j,25+2*i+3*(count-j),70+i+2*j] for j in range(count)]
            ctx=table(['Товар','Количество']+[f'Магазин {j+1}' for j in range(count)],
                      [['Молоко, л',quantities[0]]+[row[0] for row in shop_prices],
                       ['Картофель, кг',quantities[1]]+[row[1] for row in shop_prices],
                       ['Яблоки, кг',quantities[2]]+[row[2] for row in shop_prices]] if level>=2 else
                      [['Молоко, л',quantities[0]]+[row[0] for row in shop_prices]],
                      'Во всех магазинах указаны цены за единицу товара. Весь набор покупают в одном магазине.')
            totals=[sum(q*p for q,p in zip(quantities[:(3 if level>=2 else 1)],row)) for row in shop_prices]
            add('oge5.shops',level,i,'Найди наименьшую стоимость покупки указанного в таблице количества товаров.',min(totals),ctx)
            distance=20+5*i;rate=Fraction(80+i,10)
            text=f'Расход машины {fmt(rate)} л на 100 км. Сколько литров потребуется на {distance} км?'
            value=Fraction(distance,100)*rate
            if level>=2:
                second=10+2*i;second_rate=rate+2
                text=f'Машина проедет {distance} км по шоссе с расходом {fmt(rate)} л на 100 км и {second} км по просёлку с расходом {fmt(second_rate)} л на 100 км. Сколько литров топлива уйдёт на весь путь?'
                value+=Fraction(second,100)*second_rate
                if level==3:
                    text=text.replace('Сколько литров топлива уйдёт на весь путь?', 'В баке уже есть 1 л. Сколько литров нужно долить для поездки без запаса?')
                    value=max(Fraction(0),value-1)
            add('oge5.fuel',level,i,text,value)
            delta=20+i;country=15+i;country_rate=8
            first=delta if level==1 else delta+10
            highway=0 if level==1 else 10
            ctx=table(['Маршрут','По шоссе, км','По просёлку, км'],[['Первый',first,0],['Второй',highway,country]])
            text='На оба маршрута машина тратит одинаковое количество топлива. Расход на просёлке 8 л на 100 км. Найди расход на шоссе в литрах на 100 км.'
            if level==3:
                text+=' Первый маршрут длиннее, но проходит целиком по шоссе.'
            add('oge5.equal_fuel',level,i,text,Fraction(country*country_rate,delta),ctx)
            a,b,c=[(3,4,5),(5,12,13),(8,15,17)][i%3]
            k=i+1;a*=k;b*=k;c*=k
            text=f'Арка — дуга окружности. Центр O расположен посередине основания. Точка A края арки находится на {a} см в сторону и на {b} см вверх от O. Найди радиус OA в сантиметрах.'
            if level>=2:
                width=2*a
                text=f'Ширина симметричного кожуха {width} см, высота вертикальных краёв {b} см. Арка — дуга окружности с центром O в середине нижнего основания. Найди радиус арки в сантиметрах.'
                if level==3:
                    text=f'Ширина симметричного кожуха {fmt(Fraction(width,100))} м, высота вертикальных краёв {b} см. Арка — дуга окружности с центром O в середине нижнего основания. Найди радиус в сантиметрах.'
            graph=dict(type='figure',points={'O':[0,0],'H':[a,0],'A':[a,b],'L':[-a,0],'B':[-a,b]},
                elements=[dict(kind='segment',**{'from':u,'to':v}) for u,v in [('L','H'),('H','A'),('L','B'),('O','A')]]
                +[dict(kind='angle_mark',vertex='H',right=True,label='90°')])
            add('oge5.radius',level,i,text,c,graph=graph)
            usage=100+25*i
            included=100
            rate=Fraction(12+i%3,10)
            base=150+10*i
            if level==1:base,included=0,0
            text=f'Абонентская плата {base} руб., включено {included} МБ. Сверх лимита каждый МБ стоит {fmt(rate)} руб. Расход — {usage} МБ. Сколько стоит месяц?'
            ctx=None
            if level==3:
                ctx=table(['Тариф','Абонентская плата, руб.','Включено, МБ','Сверх лимита, руб./МБ'],
                          [['Первый',base,included,fmt(rate)],['Второй',base+100,300,'1']])
                text=f'Расход {usage} МБ. Найди стоимость месяца на первом тарифе.'
            add('oge5.tariff_cost',level,i,text,fee(base,included,rate,usage),ctx)
            plans=[(0,0,Fraction(3,2)),(200+5*i,200,Fraction(6,5)),(450+5*i,500,Fraction(1,2))][:2 if level==1 else 3]
            ctx=table(['Тариф','Абонентская плата, руб.','Включено, МБ','Сверх лимита, руб./МБ'],
                      [[f'{j+1}',b,n,fmt(r)] for j,(b,n,r) in enumerate(plans)],
                      'Трафик до включённого лимита отдельно не оплачивается. Плата за превышение начисляется за каждый МБ.')
            add('oge5.tariff_compare',level,i,f'Предполагаемый расход {usage} МБ за месяц. Найди наименьшую месячную стоимость среди тарифов.',min(fee(b,n,r,usage) for b,n,r in plans),ctx)
            months=3 if level==1 else 6 if level==2 else 12
            old_base=300;new_base=350+i*5
            overages=[20+10*((j+i)%5) for j in range(months)]
            old_total=old_base*months+sum(overages);new_total=new_base*months
            ctx=table(['Месяц','Доплата по старому тарифу, руб.'],[[j+1,v] for j,v in enumerate(overages)],
                      f'Старая абонентская плата 300 руб./мес. Новая — {new_base} руб./мес. По новому тарифу доплат нет. Переход бесплатный.')
            if level<3:
                text=f'Сколько рублей будет потрачено за все {months} месяца по старому тарифу?'
                value=old_total
            else:
                text='Абонент перейдёт на новый тариф, только если суммарные затраты за показанные 12 месяцев окажутся меньше. Запиши месячную абонентскую плату тарифа, который он выберет.'
                value=new_base if new_total<old_total else old_base
            add('oge5.year_compare',level,i,text,value,ctx)
    source=Path(__file__).resolve().parents[1]/'data/tasks_1-25.json'
    for gi,group in enumerate(json.loads(source.read_text())):
        for ti,task in enumerate(group.get('tasks',[])):
            if task['task_number']!=5:continue
            text=task['condition'];topic=group['subtopic']
            if topic=='Путешествия':sid='oge5.equal_fuel' if 'бензина' in text else 'oge5.shops'
            elif topic=='Печи':sid='oge5.radius'
            else:sid='oge5.tariff_compare' if task.get('table') else 'oge5.year_compare'
            context={**group['context']}
            context['images']=[{**image,'url':'/task-assets/'+Path(image['url']).name} for image in context.get('images',[])]
            context['text']=context['text'].replace('[TABLE]','[PRICE_TABLE]')
            if sid=='oge5.shops':
                context=table(group['context']['table']['headers'],group['context']['table']['rows'])
            if task.get('table'):
                context=table(task['table']['headers'],task['table']['rows'])
                text=text.replace('[TABLE]','')
            elif '|' in text:
                lines=[]
                for line in text.splitlines():
                    if line.startswith('|'):
                        parts=[p.strip().replace('**','') for p in line.strip('|').split('|')]
                        if all(set(p)<=set('-: ') for p in parts):continue
                        lines.append(' — '.join(p for p in parts if p))
                    else:lines.append(line)
                text='\n'.join(lines)
            if sid=='oge5.radius':
                text=text.replace('[IMAGE]','')
                context=dict(text='Чертёж кожуха печи:\n[IMAGE]',images=context['images'])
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
                verdict='Верно!' if correct else 'Проверь состав расходов и величину, которую нужно записать в ответ.')
