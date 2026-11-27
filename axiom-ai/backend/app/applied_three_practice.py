"""Graded applied calculations and graph reading for OGE question 3."""
import json
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from .applied_one_practice import table
from .applied_two_practice import fmt
from .practice_math import number

NUMBER = 3
REVISION = 'applied-three-v1'
TITLES = {
    'oge3.pythagoras':'Расстояние по прямой',
    'oge3.cost':'Покупка, доставка и установка',
    'oge3.floor':'Площадь прямоугольника',
    'oge3.walls':'Площадь стен без двери',
    'oge3.choice':'Выбор подходящей печи и сравнение цен',
    'oge3.minimum':'Наименьшее значение на графике',
    'oge3.limits':'Подсчёт месяцев по условиям',
    'oge3.trends':'Изменение двух величин',
    'oge3.paper_area':'Площадь листа и единицы',
    'oge3.rounding':'Округление до десятков',
}
BRANCHES = {
    'guided':('От простого к сложному',list(TITLES)),
    'maps':('Поездки',['oge3.pythagoras']),
    'stoves':('Баня и печи',['oge3.cost','oge3.floor','oge3.walls','oge3.choice']),
    'mobile':('Мобильная связь',['oge3.minimum','oge3.limits','oge3.trends']),
    'paper':('Форматы бумаги',['oge3.paper_area','oge3.rounding']),
}
ROUTE = dict(version=REVISION,
    branches={key:dict(title=title,learning_path=skills) for key,(title,skills) in BRANCHES.items()},
    difficulty_levels=[
        dict(level=1,title='Базовый навык',description='Прочитай данные и примени одно правило.'),
        dict(level=2,title='Несколько действий',description='Объедини действия и учти единицы или ограничения.'),
        dict(level=3,title='Формат ОГЭ',description='Используй полное условие, план, таблицу или график.'),
    ])
PREREQUISITES = {'oge3.walls':['oge3.floor'],'oge3.paper_area':['oge3.floor'],
                 'oge3.choice':['oge3.cost'],'oge3.limits':['oge3.minimum']}
PLANS = {
 'oge3.pythagoras':[
     'Найди прямоугольный треугольник. Дороги под прямым углом — его катеты, прямой путь — гипотенуза.',
     'Приведи длины катетов к одной единице. Если они заданы в клетках, используй масштаб.',
     r'Сложи квадраты катетов и извлеки корень: $c=\sqrt{a^2+b^2}$.'],
 'oge3.cost':['Выпиши цену покупки, доставки и установки.','Сложи только те расходы, которые указаны в вопросе.','Если указана скидка, сначала найди новую цену товара, затем прибавь доставку и установку.'],
 'oge3.floor':['Определи длину и ширину прямоугольника.','Приведи размеры к одной единице.','Умножь длину на ширину. Квадратные единицы соответствуют единицам длины.'],
 'oge3.walls':['Найди две пары стен: длина × высота и ширина × высота.','Сложи площади четырёх стен или умножь периметр пола на высоту.','Найди площадь двери и вычти её. Пол и потолок в площадь стен не входят.'],
 'oge3.choice':['Найди объём помещения, если он ещё не указан.','Оставь печи, в диапазон которых входит этот объём. Проверь обе границы.','Из подходящих печей выбери нужный тип, затем вычисли разность цен в порядке вопроса.'],
 'oge3.minimum':['Уточни, какая величина нужна. На графике выбери линию по легенде.','Найди самую низкую точку нужной линии. В таблице сравни значения одного столбца.','Если спрашивают количество минут — запиши значение, если месяц — его номер.'],
 'oge3.limits':['Прочитай включённые лимиты и фактический расход каждого месяца.','«Не превышал» означает меньше или равно. Для отсутствия доплат все условия должны выполняться одновременно.','Отметь подходящие месяцы и посчитай их. Не складывай значения расхода.'],
 'oge3.trends':['Сравни значения в начале и конце указанного периода.','Увеличение минут и увеличение гигабайтов проверяй отдельно.','Выбери характеристику, описывающую обе величины. Для нескольких периодов запиши номера в порядке букв.'],
 'oge3.paper_area':['Определи нужный формат и прочитай его длину и ширину.','Из миллиметров в сантиметры каждую длину дели на 10. Квадратные миллиметры в квадратные сантиметры переводи делением на 100.','Умножь длину на ширину и запиши точную площадь в требуемых единицах.'],
 'oge3.rounding':['Прочитай размер нужного листа.','Для округления до десятков посмотри на цифру единиц.','При единицах 0–4 округляй вниз, при 5–9 — вверх. Единицы в ответе замени нулём.'],
}
EXAMPLES = {
 'oge3.pythagoras':r'Два участка дороги под прямым углом равны 6 и 8 км. Прямой путь — гипотенуза. $$c=\sqrt{6^2+8^2}=\sqrt{100}=10.$$ Ответ — 10 км.',
 'oge3.cost':r'Печь стоит 12000 руб., доставка — 700 руб., установка — 2500 руб. $$12000+700+2500=15200.$$ Ответ — 15200 руб.',
 'oge3.floor':r'Длина пола 3 м, ширина 2,5 м. $$S=3\cdot2{,}5=7{,}5.$$ Ответ — 7,5 м².',
 'oge3.walls':r'Размеры комнаты 3 × 2 м, высота 2 м. Дверь 1 × 2 м. $$S=2(3+2)\cdot2-1\cdot2=20-2=18.$$ Ответ — 18 м².',
 'oge3.choice':r'Объём 14 м³. Дровяная печь для 10–16 м³ стоит 19000 руб., электрическая для 9–15 м³ — 16000 руб. Обе подходят. $$19000-16000=3000.$$ Дровяная дороже на 3000 руб.',
 'oge3.minimum':r'За три месяца потрачено 180, 150 и 220 минут. Наименьшее значение — 150 минут. Если спрашивают количество, ответ — 150.',
 'oge3.limits':r'Лимит — 300 минут. Расход по месяцам — 280, 300 и 325 минут. Первые два значения не больше 300, поэтому ответ — 2 месяца.',
 'oge3.trends':r'В январе потрачено 200 минут и 2 ГБ, в феврале — 250 минут и 1,5 ГБ. Минуты увеличились, интернет уменьшился.',
 'oge3.paper_area':r'Лист имеет размеры 200 × 150 мм. $$200:10=20,\quad150:10=15,\quad S=20\cdot15=300.$$ Ответ — 300 см².',
 'oge3.rounding':r'Размер 267 мм. В единицах 7, поэтому округляем к большему десятку. $$267\approx270.$$ Ответ — 270 мм.',
}
TREND_OPTIONS = ['Минуты увеличились, гигабайты увеличились.',
                 'Минуты увеличились, гигабайты уменьшились.',
                 'Минуты уменьшились, гигабайты увеличились.',
                 'Минуты уменьшились, гигабайты уменьшились.']


def trend_code(old,new):
    return 1+(0 if new[0]>old[0] else 2)+(0 if new[1]>old[1] else 1)


def add_variants(cards):
    def add(sid,level,index,text,value,context=None,graph=None,solution=None,sequence=False):
        ident=f'kb:oge3:{sid}:{level}:{index}'
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',
            topic='Прикладные задачи',subtopic=TITLES[sid],subtopic_id='oge3',
            skill=TITLES[sid],skill_id=sid,difficulty=level,statement=text,
            answer=str(value),answer_type='text' if sequence else 'number',
            solution=solution or ' '.join(PLANS[sid]),requires_solution=False,
            requires_graph=False,graph_spec=graph,practice_context=context,
            workspace_type='short',oge_task_numbers=[3],practice_revision=REVISION,
            unit_help='Запиши цифры слитно, в порядке вопроса.' if sequence else 'Введи число без единиц измерения. Десятичную дробь можно записать через запятую.',
            exact_sequence=sequence)
    triples=[(3,4,5),(5,12,13),(8,15,17)]
    for i in range(12):
        for level in (1,2,3):
            a,b,c=triples[i%3]
            scale=1 if level==1 else 2+i%3
            if level==3:
                ctx=table(['Участок','Число клеток'],[['AB',a],['BC',b]],
                    f'Из A едут по шоссе в B, затем под прямым углом в C. Сторона клетки соответствует {scale} км.')
                text='Найди расстояние от A до C по прямой в километрах.'
            else:
                ctx=None
                text=f'Два шоссе под прямым углом образуют катеты {a*scale} и {b*scale} км. Найди длину прямого пути между их дальними концами в километрах.'
            graph=dict(type='figure',points={'A':[0,0],'B':[a,0],'C':[a,b]},
                elements=[dict(kind='segment',**{'from':u,'to':v}) for u,v in [('A','B'),('B','C'),('A','C')]]
                +[dict(kind='angle_mark',vertex='B',right=True,label='90°')])
            add('oge3.pythagoras',level,i,text,c*scale,ctx,graph)
            price=12000+500*i;delivery=500+50*i;install=2000+100*i
            value=price+delivery+(install if level>=2 else 0)
            text=f'Печь стоит {price} руб., доставка — {delivery} руб.'
            if level>=2:text+=f' Установка стоит {install} руб.'
            if level==3:
                price=price*9//10
                text+=' Магазин снижает только цену печи на 10%.'
                value=price+delivery+install
            add('oge3.cost',level,i,text+' Сколько стоит покупка со всеми указанными услугами?',value)
            length=Fraction(30+i,10);width=Fraction(20+i%4,10);height=Fraction(20+i%3,10)
            if level==1:length,width=3+i,2
            text=f'Длина прямоугольного пола {fmt(length)} м, ширина {fmt(width*100) if level==3 else fmt(width)} '+('см.' if level==3 else 'м.')
            add('oge3.floor',level,i,text+' Найди площадь пола в м².',length*width)
            door_w=Fraction(8,10);door_h=Fraction(18,10)
            if level==1:
                text=f'Прямоугольная стена имеет размеры {3+i} × 2 м. Дверь имеет размеры 1 × 2 м. Найди площадь этой стены без двери в м².'
                value=(3+i)*2-2
            else:
                text=f'Комната прямоугольная, длина {fmt(length)} м, ширина {fmt(width)} м, высота {fmt(height)} м.'
                text+=f' Дверь имеет размеры {fmt(door_w*100) if level==3 else fmt(door_w)} '+('см' if level==3 else 'м')+f' × {fmt(door_h)} м. Найди площадь четырёх стен без двери в м².'
                value=2*(length+width)*height-door_w*door_h
            add('oge3.walls',level,i,text,value)
            volume=Fraction(140+i,10)
            wood=18000+i*100;electric=15000+i*50
            ctx=table(['№','Тип','Объём, м³','Цена, руб.'],[
                [1,'Дровяная','8–12',12000],[2,'Дровяная','10–18',wood],[3,'Электрическая','9–17',electric]])
            text=f'Объём парной {fmt(volume)} м³.'
            if level>=2:text=f'Парная имеет размеры 2 × 2 × {fmt(volume/4)} м.'
            text+=' На сколько дровяная печь, подходящая по объёму, дороже подходящей электрической без установки?'
            add('oge3.choice',level,i,text,wood-electric,ctx)
            minutes=[180+5*i,150+5*i,250+5*i,300+5*i,200+5*i,325+5*i]
            internet=[Fraction(2),Fraction(7,2),Fraction(5,2),Fraction(3),Fraction(4),Fraction(1)]
            n=3 if level==1 else 6
            ctx=table(['Месяц','Минуты','ГБ'],[[j+1,minutes[j],fmt(internet[j])] for j in range(n)])
            if level==1:
                graph=None;text='Найди наименьшее количество минут по таблице.'
            else:
                graph=dict(type='cartesian',x_range=[0,7],y_range=[0,5],grid=False,
                    description='По горизонтали — номер месяца, по вертикали — сотни минут звонков (1 соответствует 100 минутам).',
                    elements=[dict(kind='polyline',points=[[j+1,v/100] for j,v in enumerate(minutes)])])
                text='На графике по вертикали указаны сотни минут (1 — это 100 минут). Найди наименьшее количество минут.'
                if level==3:text='По вертикали указаны сотни минут (1 — это 100 минут). На сколько минут наименьший расход меньше наибольшего?'
            add('oge3.minimum',level,i,text,min(minutes[:n]) if level<3 else max(minutes)-min(minutes),ctx if level==1 else None,graph)
            limit=300
            condition=(lambda j:minutes[j]<=limit) if level<3 else (lambda j:minutes[j]<=limit and internet[j]<=3)
            text='В тариф включено 300 минут. Сколько из показанных месяцев расход минут не превышал лимит?'
            if level==3:text='Включено 300 минут и 3 ГБ, СМС не отправляли. Сколько из показанных месяцев связь обойдётся только в абонентскую плату?'
            add('oge3.limits',level,i,text,sum(condition(j) for j in range(n)),ctx)
            old=(200+10*i,Fraction(2));up_minutes=i%2==0;up_gb=i%3==0
            new=(old[0]+(50 if up_minutes else -50),old[1]+(Fraction(1,2) if up_gb else -Fraction(1,2)))
            rows=[['Январь',old[0],fmt(old[1])],['Февраль',new[0],fmt(new[1])]]
            ctx=table(['Месяц','Минуты','ГБ'],rows)
            choices='\n'.join(f'{j+1}) {text}' for j,text in enumerate(TREND_OPTIONS))
            text='Выбери номер характеристики изменения с января по февраль.\n'+choices
            code=trend_code(old,new)
            if level>=2:
                third=(new[0]+(-30 if up_minutes else 30),new[1]+(Fraction(1,4) if up_gb else -Fraction(1,4)))
                rows.append(['Март',third[0],fmt(third[1])])
                text='Запиши номера характеристик сначала для периода январь–февраль, затем февраль–март.\n'+choices
                code=str(code)+str(trend_code(new,third))
            if level==3:
                fourth=(third[0]+40,third[1]-Fraction(1,2))
                rows.append(['Апрель',fourth[0],fmt(fourth[1])])
                text='Запиши номера характеристик для трёх периодов по порядку: январь–февраль, февраль–март, март–апрель.\\n'+choices
                code+=str(trend_code(third,fourth))
            add('oge3.trends',level,i,text,code,ctx,sequence=level>=2)
            long=200+10*i;short=140+5*i
            if level==1:
                text=f'Размеры листа {long//10} × {short//10} см. Найди площадь в см².'
                value=(long//10)*(short//10)
            else:
                text=f'Размеры листа {long} × {short} мм. Найди площадь в см².'
                value=Fraction(long*short,100)
            if level==3:
                ctx=table(['Лист','Длина, мм','Ширина, мм'],[['Лист 1',long,short],['Лист 2',long+100,short+50]])
                text='Найди площадь листа 1 в квадратных сантиметрах.'
            else:ctx=None
            add('oge3.paper_area',level,i,text,value,ctx)
            raw=211+13*i+level
            value=int((Decimal(raw)/10).quantize(Decimal('1'),rounding=ROUND_HALF_UP)*10)
            text=f'Ширина листа {raw} мм. Округли её до ближайшего числа миллиметров, кратного 10.'
            if level>=2:
                ctx=table(['Формат','Длина, мм','Ширина, мм'],[['A4',raw+100,raw],['A5',raw,raw-60]])
                text='Найди ширину A4 по таблице и округли до ближайшего числа миллиметров, кратного 10.'
            else:ctx=None
            add('oge3.rounding',level,i,text,value,ctx)
    for gi,group in enumerate(json.loads((Path(__file__).resolve().parents[1]/'data/tasks_1-25.json').read_text())):
        for ti,task in enumerate(group.get('tasks',[])):
            if task['task_number']!=3:continue
            text=task['condition']
            topic=group['subtopic']
            if topic=='Путешествия':sid='oge3.pythagoras'
            elif topic=='Печи':
                sid='oge3.walls' if 'стен' in text else 'oge3.floor' if 'пола' in text else 'oge3.choice' if 'дороже' in text else 'oge3.cost'
            elif topic=='Мобильная связь':
                sid='oge3.trends' if '[TABLE]' in text else 'oge3.minimum' if 'наименьшее' in text else 'oge3.limits'
            else:sid='oge3.rounding' if 'округлите' in text else 'oge3.paper_area'
            context={**group['context']}
            context['images']=[{**img,'url':'/task-assets/'+Path(img['url']).name} for img in context.get('images',[])]
            context['text']=context['text'].replace('[TABLE]','[PRICE_TABLE]')
            if task.get('table'):
                rows=task['table']['rows']
                context['text']+='\nПериоды:\n'+'\n'.join(str(row[0]) for row in rows)
                context['text']+='\nХарактеристики:\n'+'\n'.join(str(row[1]) for row in rows)
                text=text.replace('[TABLE]','')
            add(sid,3,f'exam-{gi}-{ti}',text,task['answer'],context,solution=task.get('solution'),sequence=sid=='oge3.trends')


def lesson(card):
    sid=card['skill_id']
    if sid not in TITLES:return None
    return dict(title=TITLES[sid],steps=[dict(action=s) for s in PLANS[sid]],
                example=[EXAMPLES[sid]],example_label='Пример на других данных',rule=PLANS[sid][-1])


def check(card,answer):
    if card.get('exact_sequence'):
        correct=answer.strip()==card['answer']
    else:
        try:correct=number(answer)==number(card['answer'])
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    return dict(correct=correct,assessment='correct' if correct else 'incorrect',
                verdict='Верно!' if correct else 'Проверь данные, единицы измерения и порядок ответа.')
