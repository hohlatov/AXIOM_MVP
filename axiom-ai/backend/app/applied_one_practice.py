"""Graded matching exercises for OGE question 1."""
import json
import re
from itertools import islice, permutations
from pathlib import Path

NUMBER = 1
REVISION = 'applied-one-v1'
BRANCHES = {
    'guided': ('От простого к сложному', ['oge1.map', 'oge1.stoves', 'oge1.mobile', 'oge1.paper']),
    'maps': ('Поездки', ['oge1.map']),
    'stoves': ('Печи', ['oge1.stoves']),
    'mobile': ('Мобильная связь', ['oge1.mobile']),
    'paper': ('Форматы бумаги', ['oge1.paper']),
}
TITLES = {
    'oge1.map': 'План и описание маршрута',
    'oge1.stoves': 'Строки и столбцы таблицы',
    'oge1.mobile': 'Данные по месяцам',
    'oge1.paper': 'Размеры и форматы листов',
}
ROUTE = {
    'version': REVISION,
    'branches': {key: dict(title=title, learning_path=skills)
                 for key, (title, skills) in BRANCHES.items()},
    'difficulty_levels': [
        dict(level=1,title='Одно соответствие',description='Найди одну точку или одно значение.'),
        dict(level=2,title='Несколько соответствий',description='Найди значения и запиши номера в нужном порядке.'),
        dict(level=3,title='Задание из варианта',description='Реши №1 с данными из варианта ОГЭ.'),
    ],
}
TOPIC_SKILLS = {
    'Путешествия': 'oge1.map',
    'Печи': 'oge1.stoves',
    'Мобильная связь': 'oge1.mobile',
    'Формат бумаги': 'oge1.paper',
}
PLANS = {
    'oge1.map': ['Найди на плане точку, которую можно узнать по одному признаку — например, по месту поворота или пересечения дорог.',
                 'Проследи путь по описанию. Сопоставь остальные названия с номерами точек.',
                 'Запиши номера в порядке, указанном в вопросе, слитно.'],
    'oge1.stoves': ['Найди нужный столбец по заголовку. В интервале объёмов первое число — минимум, последнее — максимум.',
                    'Найди строку с нужным значением и прочитай номер печи в этой строке.',
                    'Если значений несколько, записывай номера в порядке вопроса, слитно.'],
    'oge1.mobile': ['Уточни, что нужно найти — трафик или минуты. На графике выбери линию по легенде, в таблице — столбец по заголовку.',
                     'Найди нужное значение и прочитай номер месяца. Октябрь, ноябрь и декабрь записываются двумя цифрами.',
                     'Соедини номера месяцев в порядке вопроса, слитно.'],
    'oge1.paper': ['Сравни размеры листов. У последовательных форматов A следующий лист меньше предыдущего.',
                    'Восстанови порядок от большего листа к меньшему. Если пропущены форматы, сопоставляй только те, которые перечислены в условии.',
                    'Запиши номера листов в порядке форматов из вопроса, слитно.'],
}
EXAMPLES = {
    'oge1.map': ['Пункты 4, 2 и 3 стоят на одной дороге именно в таком порядке. Лесная — средняя точка, Озёрная — последняя.',
                 'Спрашивают Озёрную, затем Лесную. Номера — 3 и 2, поэтому ответ 32.'],
    'oge1.stoves': ['Печь №2 подходит для объёма 10–16 м³ и весит 45 кг. Спрашивают номер печи с наибольшим допустимым объёмом 16 м³.',
                    'Берём правую границу интервала, находим строку и записываем 2.'],
    'oge1.mobile': ['На графике 2 ГБ соответствуют октябрю, а 4 ГБ — марту.',
                     'Записываем сначала номер октября, 10, затем номер марта, 3. Ответ 103.'],
    'oge1.paper': ['Даны два листа. №2 имеет размер 297 × 210 мм, №3 — 210 × 148 мм. Это A4 и A5.',
                    'Больший лист — A4. В порядке A5, A4 ответ будет 32.'],
}
INSTRUCTION = 'Запиши номера в порядке вопроса слитно, без пробелов и запятых.'


def table(headers, rows, text=''):
    return dict(text=text + '\n[PRICE_TABLE]', table=dict(headers=headers, rows=rows))


def add_variants(cards):
    def add(skill, level, index, statement, answer, context=None, graph=None):
        ident = f'kb:oge1:{skill}:{level}:{index}'
        cards[ident] = dict(
            id=ident, bank_task_id=ident, source='knowledge_bank',
            topic='Прикладные задачи', subtopic=TITLES[skill], subtopic_id='oge1',
            skill=TITLES[skill], skill_id=skill, difficulty=level,
            statement=statement, answer=str(answer), answer_type='text',
            solution=' '.join(PLANS[skill]), requires_solution=False, requires_graph=False,
            graph_spec=graph, practice_context=context, workspace_type='short',
            oge_task_numbers=[NUMBER], practice_revision=REVISION, unit_help=INSTRUCTION,
        )

    formats = [(841,594), (594,420), (420,297), (297,210), (210,148), (148,105)]
    for index, order in enumerate(islice(permutations((1,2,3,4)), 12)):
        start, middle, turn, finish = order
        points = {str(n): location for n,location in zip(order,((0,0),(3,0),(7,0),(7,4)))}
        graph = dict(type='figure', points=points, elements=[
            dict(kind='segment', **{'from': str(a), 'to': str(b)})
            for a,b in zip(order,order[1:])
        ])
        map_queries = [
            ('Дорога слева направо идёт из Лесной через Поляну в Бор. Каким номером обозначена Поляна?', middle),
            ('Из Бора дорога поворачивает на плане вверх и заканчивается в Озёрной. Каким номером обозначена Озёрная?', finish),
            ('Если ехать по плану слева направо, Лесная — первый пункт, а Бор — место поворота. Каким номером обозначен Бор?', turn),
        ]
        prompt, answer = map_queries[index%3]
        add('oge1.map',1,index,prompt,answer,graph=graph)
        named_points = [('Озёрной',finish),('Лесной',start),('Бора',turn),('Поляны',middle)]
        selected = [named_points[(index+step)%4] for step in range(3)]
        names = ', '.join(name for name,_ in selected)
        add('oge1.map',2,index,'Из Лесной едут направо через Поляну до Бора. В Бору поворачивают вверх и доезжают до Озёрной. Укажи номера ' + names + '.',
            ''.join(str(number) for _,number in selected),graph=graph)

        stove_rows = [[n, f'{7+index+i}–{12+index+2*i}', 28+10*i+index, 14000+1000*i+100*index]
                      for i,n in enumerate(order[:3])]
        stoves = table(['№ печи','Объём, м³','Масса, кг','Цена, руб.'],stove_rows)
        row = stove_rows[index%3]
        basic_prompt = f'Какая печь весит {row[2]} кг?' if index%2 else f'Какая печь стоит {row[3]} руб.?'
        add('oge1.stoves',1,index,basic_prompt,row[0],stoves)
        lower = index%2==0
        bounds = [7+index+2, 7+index] if lower else [12+index+4, 12+index]
        limit = 'наименьшие' if lower else 'наибольшие'
        add('oge1.stoves',2,index,
            f'Укажи номера печей, для которых {limit} допустимые объёмы равны {bounds[0]} и {bounds[1]} м³.',
            f'{turn}{start}',stoves)

        months = [2,5,10,12]
        mobile_rows = [[month, f'{2+i+index//3},{(i*25)%100:02}', 150+25*i+10*index]
                       for i,month in enumerate(months)]
        mobile = table(['№ месяца','Интернет, ГБ','Звонки, мин'],mobile_rows)
        first, second = order[0]-1, order[1]-1
        basic_prompt = (f'В каком месяце было {mobile_rows[first][2]} минут звонков?' if index%2
                        else f'В каком месяце использовали {mobile_rows[first][1]} ГБ?')
        add('oge1.mobile',1,index,basic_prompt,months[first],mobile)
        pair_prompt = (f'Укажи номера месяцев для трафика {mobile_rows[first][1]} и {mobile_rows[second][1]} ГБ.' if index%2
                       else f'Укажи номера месяцев для {mobile_rows[first][2]} и {mobile_rows[second][2]} минут звонков.')
        add('oge1.mobile',2,index,pair_prompt,f'{months[first]}{months[second]}',mobile)

        offset = index%3
        paper_rows = sorted([[n,*formats[offset+i]] for i,n in enumerate(order)])
        paper = table(['№ листа','Длина, мм','Ширина, мм'],paper_rows)
        size = 'большого' if index%2 else 'маленького'
        add('oge1.paper',1,index,f'Какой номер у самого {size} листа?',start if index%2 else finish,paper)
        add('oge1.paper',2,index,
            f'В таблице листы форматов А{offset+1}, А{offset+2}, А{offset+3} и А{offset+4}. Укажи номера листов А{offset+3} и А{offset+1}.',
            f'{turn}{start}',paper)

    path = Path(__file__).resolve().parents[1]/'data'/'tasks_1-25.json'
    for group_index,group in enumerate(json.loads(path.read_text(encoding='utf-8'))):
        skill = TOPIC_SKILLS.get(group['subtopic'])
        if not skill:
            continue
        for task_index,task in enumerate(group['tasks']):
            if task['task_number'] != NUMBER:
                continue
            prompt = re.split(r'\s+В (?:ответ|бланк ответов)',task['condition'],maxsplit=1)[0]
            source = group['context']
            images = [{**img,'url':'/task-assets/'+Path(img['url']).name}
                      for img in source.get('images',[])]
            context = {**source, 'images':images, 'text':source['text'].replace('[TABLE]','[PRICE_TABLE]')}
            if skill == 'oge1.mobile':
                prompt = prompt.replace('в таблице','на графике')
                context = dict(text='На графике показаны расход интернета и минуты звонков по месяцам. Используй легенду и подписи осей.\n[MAP]', images=images)
            elif skill == 'oge1.stoves':
                context = table(source['table']['headers'], source['table']['rows'])
                prompt = prompt.replace('12, 15, 16','12, 15,5 и 16')
            add(skill,3,f'{group_index}-{task_index}',prompt,task['answer'],context)


def lesson(card):
    skill = card['skill_id']
    if skill not in TITLES:
        return None
    return dict(title=TITLES[skill], steps=[dict(action=step) for step in PLANS[skill]],
                example=EXAMPLES[skill], example_label='Пример на других данных',
                rule=PLANS[skill][-1])


def check(card, answer):
    value = answer.strip()
    correct = value == card['answer']
    return dict(correct=correct, assessment='correct' if correct else 'incorrect',
                verdict='Верно!' if correct else 'Проверь соответствия и порядок номеров.' if value.isdecimal()
                else 'Запиши только цифры, без пробелов и запятых.')
