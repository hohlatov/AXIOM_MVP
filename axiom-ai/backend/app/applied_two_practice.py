"""Graded calculations for question 2 in the published OGE bank."""
import json
from fractions import Fraction
from pathlib import Path
from .applied_one_practice import table
from .practice_math import number

NUMBER=2
REVISION='applied-two-v1'
TITLES={'oge2.scale':'Клетки и масштаб','oge2.route':'Путь по шоссе',
        'oge2.volume':'Объём помещения','oge2.overage':'Расход сверх пакета',
        'oge2.bill':'Плата за месяц','oge2.paper':'Количество листов'}
BRANCHES={'guided':('От простого к сложному',list(TITLES)),
          'maps':('Поездки',['oge2.scale','oge2.route']),
          'stoves':('Баня и печи',['oge2.volume']),
          'mobile':('Мобильная связь',['oge2.overage','oge2.bill']),
          'paper':('Форматы бумаги',['oge2.paper'])}
ROUTE=dict(version=REVISION,branches={key:dict(title=title,learning_path=path) for key,(title,path) in BRANCHES.items()},
           difficulty_levels=[dict(level=level,title=title,description=description) for level,title,description in [
               (1,'Одно действие','Прочитай данные и выполни прямой расчёт.'),
               (2,'Несколько шагов','Свяжи данные и выполни несколько действий.'),
               (3,'Формат ОГЭ','Реши прикладную задачу с таблицей, планом или графиком.')]])
PREREQUISITES={'oge2.route':['oge2.scale'],'oge2.bill':['oge2.overage']}
PLANS={
 'oge2.scale':['Посчитай промежутки между линиями сетки.','Умножь число клеток на длину стороны клетки по масштабу.','Проверь единицы измерения.'],
 'oge2.route':['Выдели именно путь по шоссе и разбей его на участки.','Найди длину каждого участка по масштабу или подписи.','Сложи длины всех пройденных участков.'],
 'oge2.volume':['Выпиши длину, ширину и высоту в одинаковых единицах.','Объём прямоугольного помещения равен произведению длины, ширины и высоты.','Перемножь размеры. При размерах в метрах ответ получится в кубических метрах.'],
 'oge2.overage':['Сравни фактический расход с включённым лимитом.','Если расход больше лимита, найди разность. При меньшем расходе доплаты нет.','Для интернета раздели превышение на размер пакета и округли число пакетов вверх. Для минут умножь превышение на цену минуты.'],
 'oge2.bill':['Начни с абонентской платы и прочитай расход каждой услуги.','Для звонков, интернета и СМС вычисли доплату за превышение лимита. Каждый начатый интернет-пакет оплачивается целиком.','Сложи абонентскую плату и доплаты.'],
 'oge2.paper':['При переходе от A2 к A3 один лист делят на два.','Посчитай количество переходов между форматами. При каждом переходе число листов удваивается.','Умножь исходное число листов на $2^k$, где $k$ — количество переходов.']}
EXAMPLES={
 'oge2.scale':r'Участок занимает 5 клеток, сторона клетки — 2 км. $$5\cdot2=10.$$ Ответ — 10 км.',
 'oge2.route':r'Маршрут состоит из участков 6, 8 и 3 км. $$6+8+3=17.$$ Ответ — 17 км.',
 'oge2.volume':r'Длина 3 м, ширина 2 м, высота 2,5 м. $$V=3\cdot2\cdot2{,}5=15.$$ Ответ — 15 м³.',
 'oge2.overage':r'Включено 200 минут, потрачено 225. $$225-200=25.$$ При цене 2 руб./мин доплата $25\cdot2=50$ руб.',
 'oge2.bill':r'Абонентская плата 300 руб., доплаты 40 и 60 руб. $$300+40+60=400.$$ Ответ — 400 руб.',
 'oge2.paper':r'Из A2 получаем два листа A3, а из них четыре A4. $$2^2=4.$$ Ответ — 4 листа.'}

def fmt(value):
    return str(float(value)).rstrip('0').rstrip('.').replace('.',',')

def add_variants(cards):
    def add(sid,level,index,text,value,context=None,graph=None,solution=None):
        ident=f'kb:oge2:{sid}:{level}:{index}'
        cards[ident]=dict(id=ident,bank_task_id=ident,source='knowledge_bank',topic='Прикладные задачи',
            subtopic=TITLES[sid],subtopic_id='oge2',skill=TITLES[sid],skill_id=sid,difficulty=level,
            statement=text,answer=str(value),answer_type='number',solution=solution or ' '.join(PLANS[sid]),
            requires_solution=False,requires_graph=False,graph_spec=graph,practice_context=context,
            workspace_type='short',oge_task_numbers=[2],practice_revision=REVISION,
            unit_help='Введи число без единиц измерения. Десятичную дробь можно записать через запятую.')
    for i in range(12):
        for level in (1,2,3):
            cells=3+i
            scale=[1,2,Fraction(3,2)][level-1]
            add('oge2.scale',level,i,f'На плане от A до B по прямой {cells} клеток. Сторона клетки соответствует {fmt(scale)} км. Найди расстояние AB в километрах.',cells*scale)
            lengths=[4+i,3+i%5,2+i%3][:level]
            names=['A','B','C','D'][:level+1]
            graph=dict(type='figure',points={name:[sum(lengths[:j]),0] for j,name in enumerate(names)},
                elements=[dict(kind='segment',**{'from':a,'to':b}) for a,b in zip(names,names[1:])]
                +[dict(kind='length_label',on=[a,b],text=f'{length} км') for a,b,length in zip(names,names[1:],lengths)])
            add('oge2.route',level,i,'Шоссе проходит через пункты '+', '.join(names)+'. Найди длину пути от первого до последнего пункта по шоссе в километрах.',sum(lengths),graph=graph)
            length=Fraction(20+i,10);width=Fraction(15+i%4,10);height=Fraction(20+i%3,10)
            if level==1:length,width,height=2+i,2,2
            text=(f'Длина парного помещения {fmt(length)} м, ширина {fmt(width*100)} см, высота {fmt(height)} м.' if level==3
                  else f'Длина парного помещения {fmt(length)} м, ширина {fmt(width)} м, высота {fmt(height)} м.')
            add('oge2.volume',level,i,'Помещение имеет форму прямоугольного параллелепипеда. '+text+' Найди объём в м³.',length*width*height)
            limit=200+10*i
            if level==1:
                used=limit+15+i
                add('oge2.overage',level,i,f'В тариф включено {limit} минут. Потрачено {used}. На сколько минут превышен лимит?',used-limit)
            elif level==2:
                used=limit+20+i;rate=2+i%3
                add('oge2.overage',level,i,f'Включено {limit} минут, потрачено {used}. Каждая минута сверх пакета стоит {rate} руб. Найди доплату.',(used-limit)*rate)
            else:
                used=Fraction(31+i,10)
                add('oge2.overage',level,i,f'Включено 3 ГБ. Потрачено {fmt(used)} ГБ. Дополнительный пакет 0,5 ГБ стоит 90 руб. Каждый начатый пакет оплачивается целиком. Найди доплату.',((used-3)*2).__ceil__()*90)
            base=300+10*i
            used_minutes=limit+(10+i if level>=2 else -10)
            used_gb=3+(Fraction(1+i%4,4) if level==3 else 0)
            fee=max(0,used_minutes-limit)*3+max(0,((used_gb-3)*2).__ceil__())*90
            ctx=table(['Услуга','Включено','Сверх пакета'],[
                ['Звонки',f'{limit} мин','3 руб./мин'],['Интернет','3 ГБ','90 руб. за каждый начатый пакет 0,5 ГБ'],
                ['СМС','100','2 руб./СМС']],f'Абонентская плата {base} руб. за месяц.')
            add('oge2.bill',level,i,f'За месяц потрачено {used_minutes} минут, {fmt(used_gb)} ГБ и 20 СМС. Сколько рублей стоит связь за этот месяц?',base+fee,ctx)
            first=i%4;gap=level;count=1 if level<3 else 2+i%3
            add('oge2.paper',level,i,f'Каждый следующий формат получают, разрезав лист пополам. Сколько листов A{first+gap} получится, если разрезать {count} шт. формата A{first}?',count*2**gap)
    skills={'Путешествия':'oge2.route','Печи':'oge2.volume','Мобильная связь':'oge2.bill','Формат бумаги':'oge2.paper'}
    for gi,group in enumerate(json.loads((Path(__file__).resolve().parents[1]/'data/tasks_1-25.json').read_text())):
        for ti,task in enumerate(group.get('tasks',[])):
            if task['task_number']!=2:continue
            context={**group['context']}
            context['images']=[{**image,'url':'/task-assets/'+Path(image['url']).name} for image in context.get('images',[])]
            context['text']=context['text'].replace('[TABLE]','[PRICE_TABLE]')
            add(skills[group['subtopic']],3,f'exam-{gi}-{ti}',task['condition'],task['answer'],context,solution=task.get('solution'))

def lesson(card):
    sid=card['skill_id']
    if sid not in TITLES:return None
    return dict(title=TITLES[sid],steps=[dict(action=s) for s in PLANS[sid]],
                example=[EXAMPLES[sid]],example_label='Пример на других данных',rule=PLANS[sid][-1])

def check(card,answer):
    try:correct=number(answer)==number(card['answer'])
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    return dict(correct=correct,assessment='correct' if correct else 'incorrect',
                verdict='Верно!' if correct else 'Проверь данные, единицы измерения и порядок действий.')
