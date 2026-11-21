"""Theory and short checks before the worked examples."""

import json
import logging
import re

from typing import Annotated

from . import llm
from .llm import LLMError, chat_client as OpenAI  # GigaChat через наш адаптер

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

logger = logging.getLogger(__name__)

INSTRUCTIONS = """Ты учитель математики. Составь вводную теорию и самопроверку для школьника, который впервые изучает указанную тему.
Опирайся на переданные материалы. Покрой способы решения всех предстоящих этапов.
Если передан provided_opening, свяжи с ним первое правило теории: назови действие из этой ситуации и объясни, зачем нужен выбранный математический приём. Для остальных объяснений используй короткие числовые примеры.
Объясни понятия и свойства. Для каждого способа назови признак в условии, по которому ученик поймёт, когда его применять. Пиши короткими абзацами по 2–4 предложения.
В каждом разделе обязательно приведи разобранный мини-пример с простыми числами: покажи исходное выражение, подстановку или преобразование и результат. Запиши его в поле example соответствующего раздела. Покажи вычисления формулой с конкретными числами и знаком равенства. В поле example используй короткий текст и законченные формулы в $$...$$. Каждое название шага должно сопровождать заполненное выражение или пояснение. В JSON используй обычные переносы строк после декодирования и корректно экранируй обратные слеши LaTeX. Используй в разделах другие примеры и не решай задачи из материалов.
Верни JSON: sections — 3–6 объектов {title, text, example}; questions — ровно 3 объекта {prompt, options, correct, feedback}.
У каждого вопроса 3 разных варианта ответа и ровно один правильный; correct — индекс с нуля.
Вопросы должны проверять разные свойства или действия из написанной теории. Сделай вопросы самодостаточными, без ссылок на рисунки.
feedback объясняет, почему ответ верен. Формулы обрамляй в $...$ или $$...$$. Используй русский язык."""


class TheorySection(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=850)
    example: str = Field(default='', max_length=650)


class TheoryQuestion(BaseModel):
    prompt: str = Field(min_length=1, max_length=450)
    options: list[str] = Field(min_length=3, max_length=3)
    correct: int = Field(ge=0, le=2, strict=True)
    feedback: str = Field(min_length=1, max_length=650)


class LessonIntroduction(BaseModel):
    sections: list[TheorySection] = Field(min_length=3, max_length=6)


quiz_adapter = TypeAdapter(Annotated[list[TheoryQuestion], Field(min_length=3, max_length=3)])


LIFE_EXAMPLES = {
    'same_denominator': (
        'Представь, что ты делишь пиццу на 8 равных кусков и отдаёшь 2 куска одному другу и 3 другому. Какую часть пиццы ты отдал?',
        'Все куски из одной пиццы, поэтому складываем доли с одинаковым знаменателем.',
        r'$$\frac28+\frac38=\frac58.$$ Ты отдал пять восьмых пиццы.',
    ),
    'different_denominators': (
        'Представь, что для теста нужно четверть стакана молока, а для начинки — треть стакана. Хватит ли половины стакана на тесто и начинку?',
        'Сложим две доли одного стакана, приведя их к общему знаменателю. Затем сравним сумму с половиной.',
        r'$$\frac14+\frac13=\frac3{12}+\frac4{12}=\frac7{12}>\frac6{12}=\frac12.$$ Половины стакана не хватит.',
    ),
    '10.2.1.s3': (
        'Представь, что ты собираешь крышу для домика из двух одинаковых планок. Наверху они сходятся под углом 40°. Под каким углом каждая планка должна идти к горизонтальному основанию?',
        'Два нижних угла равны. Вычтем верхний угол из суммы углов треугольника и разделим остаток пополам.',
        r'$$ (180^\circ-40^\circ):2=70^\circ. $$ Каждая планка образует с основанием угол $70^\circ$.',
    ),
    '1.3.3.s1': (
        'Представь, что ты бежишь эстафету. Друг пробежал 1,4 км, а ты — 2,35 км. Какую дистанцию вы пробежали вместе?',
        'Обе дистанции записаны в километрах. Сложим целые, десятые и сотые по разрядам.',
        r'$$1{,}40+2{,}35=3{,}75.$$ Вместе вы пробежали 3,75 км.',
    ),
    '1.3.3.s2': (
        'Представь, что в бутылке 1,5 л воды. Ты налил в кружку 0,35 л. Сколько воды осталось в бутылке?',
        'Вычтем объём воды в кружке из начального объёма. Запишем десятичные дроби с одинаковым числом знаков после запятой.',
        r'$$1{,}50-0{,}35=1{,}15.$$ В бутылке осталось 1,15 л.',
    ),
    '9.3.1.s3': (
        'Представь, что вы с друзьями тянете жребий, кто начнёт игру. В непрозрачном мешке 5 одинаковых жетонов, один помечен. Каков шанс вытащить помеченный жетон?',
        'Каждый жетон вытянуть одинаково вероятно. Разделим число подходящих жетонов на число всех жетонов.',
        r'$$\frac15=0{,}2.$$ Шанс вытащить помеченный жетон — 20%.',
    ),
}


def normalize_number_example(example):
    example = re.sub(r'\\+n(?![A-Za-z])', '\n', example).strip()
    math = re.compile(r'\$\$([\s\S]*?)\$\$|\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)|\$([^$\n]+)\$')
    formulas = [next(part for part in match.groups() if part is not None)
                for match in math.finditer(example)]
    if not any(re.search(r'\d', formula) and re.search(r'[^\s=]\s*=\s*[^\s=]', formula)
               for formula in formulas):
        return ''

    # Drop empty captions only when the next line does not supply their content.
    lines = example.splitlines()
    return '\n'.join(
        line for index,line in enumerate(lines)
        if not re.fullmatch(r'\s*[^:$\\]+:\s*[.…]*\s*',line)
        or (index+1<len(lines) and re.match(r'\s*(?:\$|\\[\[(])',lines[index+1]))
    ).strip()


def compose_intro(skills, lesson):
    reference = lesson['intro']
    fallback = reference.get('life_example')
    if not llm.has_key() or skills.mock:
        return
    examples = [
        {'condition': stage['task']['statement'],
         'rule': (stage['theory'] or {}).get('rule')}
        for stage in lesson['stages']
    ]
    payload = dict(topic=lesson['target'], theory=reference['sections'] or reference['guides'],
                   exercise_types=examples)
    payload['worked_examples'] = reference.get('examples', [])
    if fallback:
        payload['provided_opening'] = dict(zip(('opening','bridge','opening_example'), fallback))
    try:
        client = OpenAI(timeout=22, max_retries=0)
        response = client.chat.completions.create(
            model=skills.model,
            response_format={'type': 'json_object'},
            messages=[{'role': 'system', 'content': INSTRUCTIONS},
                      {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}],
        )
        raw = json.loads(response.choices[0].message.content or '')
        introduction = LessonIntroduction.model_validate(raw)
    except (LLMError, ValueError, IndexError) as exc:
        logger.warning('Lesson theory model unavailable: %s', type(exc).__name__)
        return

    questions = reference['questions']
    try:
        quiz = quiz_adapter.validate_python(raw.get('questions'))
        if any(len({option.strip().lower() for option in q.options if option.strip()}) != 3
               for q in quiz):
            logger.warning('Lesson theory model returned duplicate or empty options')
        else:
            questions = [q.model_dump() for q in quiz]
    except ValidationError:
        logger.warning('Lesson theory model returned an invalid quiz')

    sections = introduction.model_dump()['sections']
    for section in sections:
        section['example'] = normalize_number_example(section['example'])
    examples = reference['examples'] if any(not section['example'] for section in sections) else []
    lesson['intro'] = dict(sections=sections, examples=examples, questions=questions,
                           guides=[], source='model', **life_reference(fallback))


TOPICS = {
    '10.2.1.s3': (
        [
            ('Как найти основание', 'В равнобедренном треугольнике две равные стороны называются боковыми. Основание — третья сторона. Если $AB=AC$, основание — $BC$. Угол между боковыми сторонами находится при вершине $A$.'),
            ('Почему два угла равны', r'Напротив равных сторон лежат равные углы. Напротив $AB$ находится угол $C$, а напротив $AC$ — угол $B$. Поэтому $\angle B=\angle C$.'),
            ('Когда известен угол между боковыми сторонами', r'Вычти этот угол из $180^\circ$. Получится сумма двух равных углов при основании. Раздели её пополам.'),
            ('Когда известен угол при основании', r'Второй угол при основании равен известному. Чтобы найти угол между боковыми сторонами, вычти оба угла при основании из $180^\circ$.'),
            ('Когда дан внешний угол при вершине', r'Внешний угол и соседний с ним внутренний угол в сумме дают $180^\circ$. Сначала найди внутренний угол при вершине, затем используй равенство углов при основании.'),
        ],
        [
            ('В треугольнике $ABC$ стороны $AB$ и $AC$ равны. Какие углы равны?',
             [r'$\angle A$ и $\angle B$', r'$\angle B$ и $\angle C$', r'$\angle A$ и $\angle C$'], 1,
             'Напротив $AB$ находится угол $C$, а напротив $AC$ — угол $B$.'),
            (r'Между боковыми сторонами угол $60^\circ$. Что получим, если вычтем его из $180^\circ$?',
             ['Один угол при основании', 'Внешний угол при основании', 'Сумму двух углов при основании'], 2,
             r'Треугольник имеет три угла. После вычитания одного из суммы $180^\circ$ остаются два других.'),
            (r'Внешний угол между продолжением одной боковой стороны и другой равен $110^\circ$. Как найти соседний внутренний угол?',
             [r'Вычесть $110^\circ$ из $180^\circ$', r'Разделить $110^\circ$ пополам', r'Вычесть $90^\circ$ из $110^\circ$'], 0,
             r'У этих углов одна сторона общая, а две остальные продолжают друг друга. Вместе углы дают $180^\circ$.'),
        ],
    ),
    '10.2.1.acute': (
        [
            ('Сумма острых углов', r'Сумма всех углов треугольника равна $180^\circ$. В прямоугольном треугольнике один угол уже занимает $90^\circ$, поэтому на два острых остаётся $90^\circ$.'),
            ('Если известен один острый угол', r'Вычти известный угол из $90^\circ$. Остаток — второй острый угол.'),
            ('Если дано отношение', r'Числа отношения показывают, сколько равных частей в каждом угле. Например, при отношении $2:3$ всего пять частей. Раздели $90^\circ$ на пять, чтобы узнать величину одной части.'),
            ('Если дана разность', r'Больший угол состоит из меньшего и добавки. Вычти добавку из $90^\circ$. Останутся два одинаковых меньших угла, поэтому раздели остаток пополам.'),
        ],
        [
            ('Чему равна сумма двух острых углов прямоугольного треугольника?',
             [r'$180^\circ$', r'$90^\circ$', r'$45^\circ$'], 1,
             r'Из $180^\circ$ вычитаем прямой угол $90^\circ$.'),
            ('Острые углы относятся как $2:3$. Сколько равных частей приходится на оба угла?',
             ['$2$', '$3$', '$5$'], 2, 'Первый угол занимает две части, второй — три. Всего пять частей.'),
            ('Один острый угол больше другого на несколько градусов. Что останется, если из суммы углов убрать эту разницу?',
             ['Два одинаковых меньших угла', 'Два одинаковых больших угла', 'Только прямой угол'], 0,
             'Убираем из большего угла лишние градусы, и он становится равен меньшему.'),
        ],
    ),
}


def life_reference(example):
    if not example:
        return {}
    opening, bridge, calculation = example
    return dict(life_example=example, opening=opening, bridge=bridge,
                opening_example=calculation)


def topic_intro(target, stages, fallback_rules, examples):
    life_example = LIFE_EXAMPLES.get(target)
    if target in TOPICS:
        sections, checks = TOPICS[target]
        return {
            'sections': [{'title': title, 'text': text} for title, text in sections],
            'guides': [],
            'examples': examples,
            **life_reference(life_example),
            'source': 'reference',
            'questions': [dict(prompt=prompt, options=options, correct=correct, feedback=feedback)
                          for prompt, options, correct, feedback in checks],
        }

    guides = []
    for stage in stages:
        guide = stage['theory']
        if guide and all(guide['rule'] != known['rule'] or guide['steps'] != known['steps'] for known in guides):
            guides.append({**guide, 'example': []})

    questions = []
    for index, stage in enumerate(stages):
        guide = stage['theory'] or (guides[0] if guides else None)
        worked = stage['worked'] or stage['task']
        if not guide or not worked or not guide.get('steps'):
            continue
        step = guide['steps'][0]['action']
        correct = guide['rule']
        distractors = [rule for rule in fallback_rules if rule != correct][:2]
        if len(distractors) < 2:
            continue
        options = distractors.copy()
        options.insert(index, correct)
        questions.append(dict(prompt='Какое правило помогает решить эту задачу?',
                              context=worked['statement'], graph_spec=worked['graph_spec'],
                              diagram=worked['diagram'], options=options, correct=index,
                              feedback=step))
    return dict(sections=[], guides=guides, examples=examples,
                questions=questions, source="reference", **life_reference(life_example))
