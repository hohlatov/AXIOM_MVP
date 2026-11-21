"""ОГЭ №20. Авторские семейства с точными ответами и планами решения."""
import re

from .arithmetic_progression_lessons import template
from .equation_math import answer_values, expression
from .inequality_math import parse_set
from .practice_hint_steps import first_error

NUMBER = 20
REVISION = 'algebra20-v1'
ROUTE_FILE = 'algebra20_practice_routes.json'
CARD_FLAG = 'algebra20_kind'

STAGES = {
    '11.1.3.s3': ('Разложение на множители', 'Приравняй каждый множитель к нулю.',
                 'Если произведение не равно нулю, сначала перенеси всё в одну часть и разложи выражение.'),
    '11.1.2.s1': ('ОДЗ дробного выражения', 'Найди нули каждого исходного знаменателя.',
                 'Исключи эти значения из ОДЗ, даже если соответствующий множитель потом сократится.'),
    '11.1.2.s4': ('Дробные уравнения и отбор корней', 'Выпиши ограничения исходной дроби.',
                 'Реши уравнение для числителя после переноса и приведения к общему знаменателю. Отбери корни по ОДЗ.'),
    '11.1.3.s2': ('Замена переменной', 'Выдели повторяющееся выражение в квадрате и обозначь его через t.',
                 'Реши квадратное уравнение для t, оставь неотрицательные значения и вернись к x.'),
    '11.1.3.s4': ('Корень в обеих частях и отбор', 'Найди ОДЗ: выражение под квадратным корнем должно быть неотрицательным.',
                 'Убери одинаковые радикалы из обеих частей. Реши оставшееся уравнение и проверь корни по ОДЗ.'),
    '11.2.1.s2': ('Знаки произведения', 'Отметь нули множителей на прямой.',
                 'Проверь знак произведения на каждом промежутке и учти строгость знака.'),
    '11.2.2.s2': ('Исключённые точки после сокращения', 'Запиши ОДЗ до сокращения.',
                 'Реши оставшееся неравенство и вычеркни запрещённую точку из ответа.'),
    '11.2.2.s3': ('Метод интервалов для дробей', 'Перенеси всё в одну часть и собери одну дробь.',
                 'Отметь нули числителя и знаменателя. Определи знаки между точками и проверь, какие границы входят в ответ.'),
    '11.2.2.s4': ('Несколько промежутков и кратные корни', 'Отметь все критические точки.',
                 'Проверь знаки между ними. У квадратного множителя знак по разные стороны от нуля одинаковый.'),
    '11.1.4.s2': ('Системы методом сложения', 'Сложи уравнения, чтобы исключить одну переменную.',
                 'Найди все значения оставшейся переменной, затем восстанови вторую для каждого решения.'),
    '11.1.4.s1': ('Системы методом подстановки', 'Подставь выражение для одной переменной во второе уравнение.',
                 'Реши полученное уравнение и запиши каждую пару в порядке (x; y).'),
    '11.1.4.s4': ('Сумма, произведение и отбор пар', 'Используй связь суммы и произведения с корнями квадратного уравнения.',
                 'Если дана сумма квадратов, сначала найди возможные суммы x+y. Проверь каждую пару в исходной системе.'),
}

TITLES = {sid: entry[0] for sid, entry in STAGES.items()}

ANSWER_HELP = {
    'roots': 'Перечисли значения через точку с запятой.',
    'interval': r'Ответ запиши промежутками. Для объединения используй $\cup$ или слово «или».',
    'pairs': 'Запиши пары в формате (x; y). Если пар несколько, раздели их запятыми.',
}


def factor(root, variable='x'):
    if root == 0:
        return variable
    sign = '-' if root > 0 else '+'
    return f'({variable}{sign}{abs(root)})'


def roots_answer(*values):
    return '; '.join(str(value) for value in sorted(set(values)))


def pairs_answer(*pairs):
    return ', '.join(f'({x}; {y})' for x, y in sorted(set(pairs)))


def system(left, right):
    return rf'\begin{{cases}}{left},\\{right}.\end{{cases}}'


def equation_cards(i):
    a, b, c = -(i + 2), i + 1, i + 4
    A, B, C = map(factor, (a, b, c))
    product = A + B + C
    sid = '11.1.3.s3'
    yield sid, 1, 'Нулевое произведение', f'{product}=0', roots_answer(a, b, c), f'Каждый множитель может равняться нулю. Корни: ${a}; {b}; {c}$.'
    yield sid, 2, 'Общий множитель', f'{A}{B}={a-b}{A}', roots_answer(a, a), f'Переносим правую часть и выносим ${A}$. Второй множитель равен первому. Получаем ${A}^2=0$.'
    yield sid, 3, 'Группировка', f'x^3+{-a}x^2={b*b}x+{-a*b*b}', roots_answer(a, -b, b), f'Группируем: ${A}(x^2-{b*b})=0$. Разлагаем разность квадратов. Корни: ${roots_answer(a,-b,b)}$.'

    sid = '11.1.2.s1'
    yield sid, 1, 'Линейный знаменатель', rf'\frac{{x}}{{{A}}}', str(a), f'Знаменатель равен нулю при ${a}$.'
    yield sid, 2, 'Разность квадратов в знаменателе', rf'\frac{{x}}{{x^2-{b*b}}}', roots_answer(-b, b), f'Разложим знаменатель: ${factor(-b)}{B}$. Исключаем ${-b}; {b}$.'
    yield sid, 3, 'Два знаменателя', rf'\frac{{1}}{{{A}}}+\frac{{x}}{{{B}{C}}}', roots_answer(a,b,c), f'Обнуляем каждый исходный знаменатель и исключаем ${a}; {b}; {c}$.'

    sid = '11.1.2.s4'
    yield sid, 1, 'Нуль числителя и ОДЗ', rf'\frac{{{A}{B}}}{{{A}}}=0', str(b), f'ОДЗ: $x\\ne {a}$. Приравниваем числитель к нулю и исключаем ${a}$.'
    yield sid, 2, 'Дробь равна числу', rf'\frac{{{A}{B}}}{{{A}}}={c-b}', str(c), f'При $x\\ne {a}$ сокращаем дробь. Получаем ${B}={c-b}$, значит $x={c}$.'
    if i % 2:
        yield sid, 3, 'Общий знаменатель и запрещённый корень', rf'\frac{{{A}{B}}}{{{C}}}=\frac{{{(c-a)*(c-b)}}}{{{C}}}', str(a+b-c), f'ОДЗ: $x\\ne {c}$. Умножаем на ${C}$ и решаем квадратное уравнение. Один корень ${c}$ запрещён, второй равен ${a+b-c}$.'
    else:
        yield sid, 3, 'Общий знаменатель', rf'\frac{{x}}{{{B}}}=\frac{{{a}}}{{{B}}}+1', 'нет корней', f'ОДЗ: $x\\ne {b}$. Умножаем на ${B}$: получаем $x={a}+x-{b}$, что невозможно.'

    sid = '11.1.3.s2'
    yield sid, 1, 'Квадрат выражения', f'{A}^2={b*b}', roots_answer(a-b,a+b), f'${A}={b}$ или ${A}={-b}$. Отсюда ${roots_answer(a-b,a+b)}$.'
    yield sid, 2, 'Биквадратное с отбором', f'x^4+{c*c-b*b}x^2-{b*b*c*c}=0', roots_answer(-b,b), f'Положим $t=x^2$. Корни квадратного уравнения: ${-c*c}; {b*b}$. Первый отрицателен. Из второго получаем $x=\\pm {b}$.'
    yield sid, 3, 'Биквадратное со сдвигом', f'{A}^4-{b*b+c*c}{A}^2+{b*b*c*c}=0', roots_answer(a-b,a+b,a-c,a+c), f'Положим $t={A}^2$. Получаем $t={b*b}$ или $t={c*c}$. Возвращаемся к x: ${A}=\\pm {b}$ или ${A}=\\pm {c}$.'

    sid = '11.1.3.s4'
    radical = rf'\sqrt{{x-{b}}}'
    yield sid, 1, 'Корень на границе ОДЗ', f'x+{radical}={b}+{radical}', str(b), rf'ОДЗ: $x\ge {b}$. Вычитаем одинаковые радикалы. Получаем $x={b}$, граница входит в ОДЗ.'
    yield sid, 2, 'Два кандидата после упрощения', f'x^2+{radical}={c*c}+{radical}', str(c), rf'ОДЗ: $x\ge {b}$. Получаем $x^2={c*c}$. Из двух корней ОДЗ удовлетворяет только ${c}$.'
    radical = rf'\sqrt{{{c-1}-x}}'
    yield sid, 3, 'Квадратное уравнение с ограничением сверху', f'x^2+{radical}={a+c}x+{-a*c}+{radical}', str(a), rf'ОДЗ: $x\le {c-1}$. Убираем одинаковые радикалы, переносим всё влево и решаем ${A}{C}=0$. Корень ${c}$ выходит за границу ОДЗ.'


def inequality_cards(i):
    a,b,c = -(i+2),i+1,i+4
    A,B,C = map(factor, (a,b,c))
    sid = '11.2.1.s2'
    if i % 2:
        yield sid, 1, 'Положительное произведение', f'{A}{B}>0', rf'(-\infty; {a})\cup({b};+\infty)', f'Нули: ${a}; {b}$. Знаки слева направо: плюс, минус, плюс. При строгом знаке нули исключаем.'
    else:
        yield sid, 1, 'Готовые множители', f'{A}{B}\\le 0', f'[{a}; {b}]', f'Нули: ${a}; {b}$. Знаки слева направо: плюс, минус, плюс. Нули включаем.'
    yield sid, 2, 'Разность квадратов', f'x^2>{b*b}', rf'(-\infty; {-b})\cup({b}; +\infty)', f'Переносим число, раскладываем разность квадратов. Нужны внешние интервалы без нулей ${-b}$ и ${b}$.'
    yield sid, 3, 'Общий множитель с корнем', rf'{A}^2<\sqrt{{{b}}}{A}', rf'({a}; {a}+\sqrt{{{b}}})', f'Переносим всё влево, выносим ${A}$. Нули: ${a}$ и ${a}+\\sqrt{{{b}}}$. Между ними произведение отрицательно.'

    sid = '11.2.2.s2'
    yield sid, 1, 'Выколотая точка', rf'\frac{{{A}}}{{{A}}}>0', rf'(-\infty; {a})\cup({a};+\infty)', f'При $x\\ne {a}$ дробь равна 1. Запрещённая точка остаётся исключённой.'
    yield sid, 2, 'Сокращение с ограничением', rf'\frac{{{A}{B}}}{{{A}}}\le0', rf'(-\infty; {a})\cup({a}; {b}]', f'При $x\\ne {a}$ сокращаем дробь, получаем ${B}\\le0$. Из решения вычёркиваем ${a}$.'
    yield sid, 3, 'Две выколотые точки', rf'\frac{{{A}{B}{C}}}{{{A}{B}}}<0', rf'(-\infty; {a})\cup({a}; {b})\cup({b}; {c})', f'ОДЗ: $x\\ne {a}$ и $x\\ne {b}$. Сокращаем и решаем ${C}<0$. Исключаем обе точки.'

    sid = '11.2.2.s3'
    yield sid, 1, 'Линейная дробь', rf'\frac{{{B}}}{{{A}}}>0', rf'(-\infty; {a})\cup({b};+\infty)', f'Критические точки ${a}; {b}$. Дробь положительна вне промежутка между ними. Обе точки исключены.'
    yield sid, 2, 'Число справа', rf'\frac{{{b-a}}}{{{A}}}\le1', rf'(-\infty; {a})\cup[{b};+\infty)', f'Переносим единицу: $-\\frac{{{B}}}{{{A}}}\\le0$. Знаки дроби без минуса: плюс, минус, плюс. Включаем только нуль числителя.'
    yield sid, 3, 'Переменная в обеих частях', rf'x\le\frac{{{b*b}}}{{x}}', rf'(-\infty; {-b}]\cup(0; {b}]', f'ОДЗ: $x\\ne0$. Получаем $\\frac{{{factor(-b)}{B}}}{{x}}\\le0$. Знаки слева направо: минус, плюс, минус, плюс. Нули числителя включаем.'

    sid = '11.2.2.s4'
    yield sid, 1, 'Повторный корень числителя', rf'\frac{{{B}^2}}{{{A}}}\le0', rf'(-\infty; {a})\cup\{{{b}\}}', f'Знак вне нулей задаёт знаменатель. При $x<{a}$ дробь отрицательна. При $x={b}$ она равна нулю.'
    yield sid, 2, 'Четыре границы', rf'(x^2-{b*b})(x^2-{c*c})\le0', rf'[-{c}; -{b}]\cup[{b}; {c}]', f'Произведение неположительно, когда $x^2$ от ${b*b}$ до ${c*c}$ включительно. Получаем два отрезка.'
    yield sid, 3, 'Квадрат в знаменателе', rf'\frac{{{A}{C}}}{{{B}^2}}\le0', rf'[{a}; {b})\cup({b}; {c}]', f'При $x\\ne {b}$ знаменатель положителен. Числитель неположителен на ${a}\\le x\\le {c}$. Точку ${b}$ исключаем.'


def system_cards(i):
    a,b = i+2,i+1
    q = a*a
    sid = '11.1.4.s2'
    yield sid, 1, 'Взаимное уничтожение y', system(f'x^2+y={q+b}',f'x^2-y={q-b}'), pairs_answer((-a,b),(a,b)), f'Складываем: $2x^2={2*q}$. Из первого уравнения восстанавливаем $y={b}$.'
    yield sid, 2, 'Сложение с разными коэффициентами', system(f'x^2+y={q+b}',f'2x^2-y={2*q-b}'), pairs_answer((-a,b),(a,b)), f'Складываем: $3x^2={3*q}$. Для обоих корней $y={b}$.'
    yield sid, 3, 'Домножение перед сложением', system(f'x^2+y={q+b}',f'3x^2-2y={3*q-2*b}'), pairs_answer((-a,b),(a,b)), f'Удваиваем первое уравнение и складываем со вторым: $5x^2={5*q}$. Подставляем оба корня: $y={b}$.'

    sid = '11.1.4.s1'
    yield sid, 1, 'Подстановка в квадрат', system(f'y={b}',f'x^2+y={q+b}'), pairs_answer((-a,b),(a,b)), f'Подставляем y и получаем $x^2={q}$. Записываем обе пары.'
    yield sid, 2, 'Подстановка линейного выражения', system(f'y=-x+{b}',f'x^2+y={a*(a-1)+b}'), pairs_answer((a,b-a),(1-a,b+a-1)), f'После подстановки получаем $x^2-x-{a*(a-1)}=0$. Корни ${a}$ и ${1-a}$. Для каждого находим y.'
    yield sid, 3, 'Система с дробью и ОДЗ', system(f'{factor(a,"y")}(y+1)=0',rf'\frac{{{b}}}{{{factor(b)}}}=y+1'), pairs_answer((b+expression(f'{b}/{a+1}'),a)), f'Из первого уравнения $y={a}$ или $y=-1$. Второе уравнение при $y=-1$ невозможно, а при $y={a}$ даёт $x-{b}=\\frac{{{b}}}{{{a+1}}}$, что согласуется с ОДЗ.'

    sid = '11.1.4.s4'
    yield sid, 1, 'Два порядка одной пары чисел', system(f'x+y={a+b}',f'xy={a*b}'), pairs_answer((a,b),(b,a)), f'Числа x и y — корни $t^2-{a+b}t+{a*b}=0$. Записываем оба порядка.'
    yield sid, 2, 'Сумма квадратов', system(f'x^2+y^2={q+b*b}',f'xy={a*b}'), pairs_answer((a,b),(b,a),(-a,-b),(-b,-a)), f'Получаем $(x+y)^2={ (a+b)**2 }$. Для каждой суммы ${a+b}$ и ${-a-b}$ решаем квадратное уравнение с произведением ${a*b}$.'
    yield sid, 3, 'Сумма квадратов и отрицательное произведение', system(f'x^2+y^2={q+b*b}',f'xy={-a*b}'), pairs_answer((a,-b),(-b,a),(-a,b),(b,-a)), f'Получаем $(x+y)^2={(a-b)**2}$. Для каждой суммы ${a-b}$ и ${b-a}$ решаем квадратное уравнение с произведением ${-a*b}$ и проверяем обе перестановки.'


def add_variants(cards):
    for kind, builder in [('roots',equation_cards),('interval',inequality_cards),('pairs',system_cards)]:
        for i in range(8):
            for sid, level, family, formula, answer, solution in builder(i):
                sub = sid.rsplit('.',1)[0]
                ident = f'kb:{sub}:P20-{sid.rsplit(".",1)[1]}-{level}-{i:02}'
                command = ('Найди все значения x, при которых выражение не определено'
                           if sid == '11.1.2.s1' else {'roots':'Реши уравнение','interval':'Реши неравенство','pairs':'Реши систему уравнений'}[kind])
                cards[ident] = dict(
                    id=ident, bank_task_id=ident, source='knowledge_bank', subtopic_id=sub,
                    topic='Алгебра второй части ОГЭ', subtopic=TITLES[sid], skill_id=sid, skill=TITLES[sid],
                    statement=f'{command} ${formula}$.', solution=solution, answer=answer,
                    answer_type={'roots':'number_set','interval':'interval','pairs':'point_set'}[kind],
                    unit_help=ANSWER_HELP[kind], difficulty=level, requires_solution=level==3,
                    requires_graph=False, graph_spec=None, workspace_type='short', oge_task_numbers=[NUMBER],
                    practice_revision=REVISION, algebra20_kind=kind, expression_family=family,
                )


def add_prerequisite_probes(cards, prerequisites, *, task_number=NUMBER, revision=REVISION, stage_ids=STAGES):
    # Keep evidence in №20 separate from the original first-part sessions.
    skills = {parent for parents in prerequisites.values() for parent in parents} - stage_ids.keys()
    for sid in sorted(skills):
        candidates = {}
        for card in cards.values():
            if (card['skill_id'] == sid and card['difficulty'] == 1
                    and card['workspace_type'] == 'short' and not card['requires_solution']
                    and (card.get('equation_practice_enabled') or card.get('inequality_practice')
                         or set(card['oge_task_numbers']).intersection({8})
                         or task_number==21 and set(card['oge_task_numbers']).intersection({6,12,20})
                         or task_number==22 and set(card['oge_task_numbers']).intersection({11,20})
                         or task_number in (23,24) and set(card['oge_task_numbers']).intersection({15,16,17,19,23})
                         or task_number==25 and set(card['oge_task_numbers']).intersection({15,16,17,19,23,24})
                         and not card.get('proof24_card'))):
                candidates.setdefault(card['statement'],card)
        for card in list(candidates.values())[:8]:
            ident = f"p{task_number}:probe:{card['id']}"
            cards[ident] = {**card, 'id':ident, 'bank_task_id':ident, 'oge_task_numbers':[task_number],
                            'practice_revision':revision, 'written_practice_probe':True}


def parse_pairs(text):
    text = text.strip().strip('$').replace(r'\left','').replace(r'\right','').replace(r'\;',' ')
    pattern = r'\(([^();]+);([^();]+)\)'
    remainder = re.sub(pattern,'',text)
    if remainder.strip(' ,;{}\n') or not re.search(pattern,text):
        raise ValueError('Запиши пары в формате (x; y).')
    return {(expression(x.strip()), expression(y.strip())) for x,y in re.findall(pattern,text)}


def exact_scalar(text):
    value = expression(text)
    if value.free_symbols or not value.is_real:
        raise ValueError('Нужно действительное число.')
    return value


def parse_intervals(text):
    return parse_set(text, parse_endpoint=exact_scalar)


def answer_matches(card, answer):
    try:
        kind = card['algebra20_kind']
        expected = card['answer']
        if kind == 'interval':
            return parse_intervals(answer) == parse_intervals(expected)
        if kind == 'pairs':
            return parse_pairs(answer) == parse_pairs(expected)
        if expected == 'нет корней':
            return answer.strip().lower().rstrip('.') in {'нет корней','нет решений','∅','{}'}
        return answer_values(answer) == answer_values(expected)
    except (ValueError, SyntaxError, TypeError, ZeroDivisionError, OverflowError, RecursionError):
        return False


def check(card, answer, solution, review, review_enabled, *, matches=answer_matches):
    if not matches(card,answer):
        return {'assessment':'incorrect'}
    if first_error(solution)[0]:
        return {'assessment':'partial','verdict':'Ответ верный, но в вычислениях есть ошибочный переход.'}
    if not card['requires_solution']:
        return {'assessment':'correct'}
    if not solution.strip():
        return {'assessment':'partial','verdict':'Ответ верный. Запиши основные шаги решения и объясни, почему ответ подходит.'}
    if not review_enabled:
        return {'assessment':'partial','verdict':'Ответ верный. Сейчас недоступна проверка развёрнутого решения.'}
    return review(card, answer, solution)


def lesson(card):
    if not card.get('algebra20_kind'):
        return None
    title, first, second = STAGES[card['skill_id']]
    return dict(template(title, [first,second], '', [], second), id=card['skill_id'])
