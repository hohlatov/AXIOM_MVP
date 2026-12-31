"""«Спросить ИИ» о задании: объясняет, а готовый ответ не называет. Первые пять проверок — Валентины, дальше наши."""
import time

import pytest

from app import practice_question
from app.practice_question import FALLBACK, names_answer, respond

CARD = {'skill_id': 'x', 'statement': 'Вычислите $3^4$.', 'answer': '81', 'skill': 'Степени'}


class Skills:
    enabled, mock = True, False

    def __init__(self, *replies):
        self.replies = list(replies)
        self.payloads = []

    def _chat_json(self, system, payload, temperature, fields=None):
        self.payloads.append(payload)
        return self.replies.pop(0)


def ask(skills, question='что такое показатель?'):
    return respond(skills, CARD, question, '', '', [])


def test_explanation_with_numbers_from_statement_is_shown():
    text = 'Показатель 4 говорит, сколько раз число 3 берут множителем. Запиши это произведение.'
    assert ask(Skills({'reply': text}, {'allow': True})) == (text, True)


def test_answer_is_rewritten_before_showing():
    skills = Skills({'reply': 'Получится 81.'}, {'reply': 'Перемножь тройки по порядку.'}, {'allow': True})
    assert ask(skills) == ('Перемножь тройки по порядку.', True)
    assert skills.payloads[1]['rejected_draft'] == 'Получится 81.'


def test_computed_value_is_never_shown():
    reply, used = ask(Skills({'reply': 'Сначала получится 27.'}, {'reply': 'Дальше 27 умножь на 3.'}))
    assert not used and '27' not in reply


def test_refusal_only_when_answer_is_requested():
    rejected = ({'reply': 'Это 81.'}, {'reply': 'Это 81.'})
    assert ask(Skills(*rejected), 'скажи ответ')[0] == FALLBACK
    assert ask(Skills(*rejected))[0] != FALLBACK


def test_answer_visible_in_statement_is_not_named():
    card = {'skill_id': 'x', 'statement': 'В записи $2^2$ определи основание и степень.', 'answer': '2;2'}
    clean = 'В записи $a^n$ число $a$ — основание, а $n$ — показатель. Найди их в своей записи.'
    skills = Skills({'reply': 'Основание здесь 2.'}, {'reply': clean}, {'allow': True})
    assert respond(skills, card, 'с чего начать?', '', '', []) == (clean, True)


# --- Наша защита ------------------------------------------------------------------------------------------------------


def test_second_model_refusal_is_final():
    """У GigaChat один поток: после отказа второй проверки не переписываем — не больше трёх запросов на вопрос."""
    skills = Skills({'reply': 'Перемножь тройки.'}, {'allow': False})
    assert ask(skills)[1] is False and len(skills.payloads) == 2
    skills = Skills({'reply': 'Это 81.'}, {'reply': 'Перемножь тройки.'}, {'allow': False})
    assert ask(skills)[1] is False and len(skills.payloads) == 3


def test_slow_first_draft_is_not_rewritten(monkeypatch):
    clock = iter([0.0, 13.0])
    monkeypatch.setattr(practice_question.time, 'monotonic', lambda: next(clock))
    skills = Skills({'reply': 'Это 81.'})
    assert ask(skills)[1] is False and len(skills.payloads) == 1


def test_inequality_signs_are_not_markup():
    text = 'Если $a<b$ и $c>0$, знак сохраняется. Что будет при умножении на отрицательное число?'
    assert ask(Skills({'reply': text}, {'allow': True})) == (text, True)
    assert ask(Skills({'reply': 'Нажми <img src=x>.'}))[1] is False


@pytest.mark.parametrize('statement,answer,draft', [
    ('Вычисли $4-2$.', '2', 'Вычти, и получится 2.'),
    ('Вычисли $4-2$.', '2', 'Значит, $4-2=2$.'),
    ('Вычисли $1-0{,}5$.', '1/2', 'Это $0{,}5$.'),
    ('Вычисли $\\frac34+\\frac24-\\frac24$.', '3/4', 'Ответ: $\\dfrac{3}{4}$.'),
    ('Реши уравнение $x^2-4x=0$.', '0; 4', 'Второй корень $x_2=4$.'),
    ('Реши неравенство $x-3<0$.', '(-∞; 3)', 'Перенеси 3 вправо: $x < 3$.'),
    ('Сравни $\\sqrt{19}$ и $\\sqrt{17}$. Напиши знак <, > или =.', '>', 'Первое число больше.'),
    ('Сравни $\\sqrt{19}$ и $\\sqrt{17}$. Напиши знак <, > или =.', '>', 'Поэтому $\\sqrt{19}>\\sqrt{17}$.'),
    ('Дробь $\\frac95$ правильная или неправильная?', 'неправильная', 'Здесь дробь неправильная.'),
    ('Проверь, является ли число $4$ корнем уравнения $3x+1=13$. Ответь «да» или «нет».', 'да', 'Да, это корень.'),
    ('Проверь, является ли число $5$ корнем уравнения $3x+1=13$. Ответь «да» или «нет».', 'нет', 'Число 5 не является корнем.'),
    ('Реши уравнение $x^2+1=0$.', 'корней нет', 'У этого уравнения нет корней.'),
    ('Какая точка соответствует числу $\\sqrt7$?', 'B', 'Подходит точка $B$.'),
])
def test_named_answer_is_caught(statement, answer, draft):
    assert names_answer(draft, {'statement': statement, 'answer': answer})


def test_named_option_is_caught():
    card = {'statement': 'Как называется график?', 'answer': '2', 'options': ['прямая', 'парабола', 'гипербола']}
    for draft in ('На рисунке парабола.', 'Выбери вариант 2.', 'Нужен вариант под номером 2.'):
        assert names_answer(draft, card)
    assert not names_answer('Сравни прямую, параболу и гиперболу: прямая не изгибается, а парабола и гипербола — кривые.', card)


@pytest.mark.parametrize('statement,answer,draft', [
    ('Вычисли $4-2$.', '2', 'Отними 2 от 4. Что останется?'),
    ('Функция $y=2x-1$. Найди $y$, если $x=1$.', '1', 'Подставь $x=1$ в формулу.'),
    ('Реши уравнение $x^2-4x=0$.', '0; 4', 'В уравнении $x^2-4x=0$ вынеси $x$ за скобку.'),
    ('Дробь $\\frac95$ правильная или неправильная?', 'неправильная', 'Дробь неправильная, если числитель не меньше знаменателя.'),
    ('Реши уравнение $x^2+1=0$.', 'корней нет', 'Если дискриминант меньше нуля, корней нет.'),
    ('Сравни $\\sqrt{19}$ и $\\sqrt{17}$. Напиши знак <, > или =.', '>', 'Чем больше число под корнем, тем больше корень.'),
    ('Проверь, является ли число $4$ корнем. Ответь «да» или «нет».', 'да', 'Подставь 4. Если равенство верное, ответь «да», иначе «нет».'),
    ('Какая точка соответствует числу $\\sqrt7$?', 'B', 'Найди, между какими целыми лежит $\\sqrt7$, и сравни точки A, B, C и D.'),
])
def test_honest_explanation_passes(statement, answer, draft):
    assert not names_answer(draft, {'statement': statement, 'answer': answer})


def test_students_own_final_answer_is_not_judged():
    for draft in ('Да, верно!', 'Нет, проверь ещё раз.', 'Правильно, молодец.'):
        assert names_answer(draft, CARD, 'это 81?')
    assert not names_answer('Да, так и есть: берём тройку множителем.', CARD, 'это умножение?')
    assert not names_answer('Сверь результат сам или нажми «Проверить».', CARD, 'это 81?')


def check(statement, answer, drafts, **card):
    """Каждую фразу фильтр обязан отклонить. Пара — (вопрос ученика, черновик)."""
    for draft in drafts:
        asked, text = draft if isinstance(draft, tuple) else ('', draft)
        assert names_answer(text, {'statement': statement, 'answer': answer, **card}, asked), (answer, asked, text)


def test_usual_ways_to_name_the_answer():
    sq='Реши уравнение $x^2-4x=0$.'
    cm='Сравни $\\sqrt{19}$ и $\\sqrt{17}$. Напиши знак <, > или =.'
    ye='Проверь, является ли число $4$ корнем уравнения $3x+1=13$. Ответь «да» или «нет».'
    check('Найди угол треугольника. Два угла $45^\\circ$ и $90^\\circ$.','45',['Третий угол равен 45.','Третий угол равен 45°.','Третий угол равен $45^\\circ$.','$\\angle B=45^\\circ$'])
    check('Вычисли $4-2$.','2',['Получится два.','Ответ: два.','Разность равна двум.','4 минус 2 даст 2.','Да, 2.','В итоге 2.','Выходит 2.','Подходит 2.'])
    check('Вычисли $1-0{,}5$.','0.5',['Получится половина.','Это $\\frac12$.'])
    check('Вычисли $2-4$.','-2',['Получится минус 2.','Ответ минус два.','Ответ: –2.'])
    check(sq,'0; 4',['Корнями являются числа 0 и 4.','Подходят числа 0 и 4.','$x\\in\\{0;4\\}$'])
    check('Реши неравенство $x-3<0$.','(-∞; 3)',['x меньше 3.','Подходят все числа меньше 3.','$3 > x$','$x\\in(-\\infty,3)$','$x<3$'])
    check(cm,'>',['Корень из 19 больше корня из 17.','$\\sqrt{19}$ больше, чем $\\sqrt{17}$.','Поставь знак «больше».','Второе число меньше.','$\\sqrt{17}<\\sqrt{19}$'])
    check(ye,'да',['Равенство верное, значит 4 — корень.','Поэтому пиши «да».'])
    check(ye,'нет',['Равенство неверное, значит 5 не корень.','5 не удовлетворяет уравнению.'])
    check('Реши уравнение $x^2+1=0$.','корней нет',['Уравнение не имеет решений.','Решений нет.','Корней у него нет.','Нет действительных корней.'])
    check('Дробь $\\frac95$ правильная или неправильная?','неправильная',['Эта дробь не является правильной.','Такую дробь называют неправильной.'])
    check('Как называется?','2',['Верный вариант — второй.','Второй вариант.','Подходит 2-й вариант.','Выбирай 2.'],options=['прямая','парабола','гипербола'])
    check('Какая точка?','B',['Правильный вариант — B.','Выбирай B.'])
    check('Точки K, L, M, N.','L',['Ответ: $L$.'])
    check('Вычисли $3^4$.','81',[(q,d) for q in ('это 81?',) for d in ('Абсолютно верно!','Всё верно.','Ты прав.','Так и есть.','Твой ответ верный.','Верный ответ, нажми «Проверить».','Ты решил правильно.','К сожалению, нет.','Не совсем, проверь.')]+[(q,'Да, верно.') for q in ('у меня получилось 81','может 81?','а 81 подойдёт?','81 - верный ответ?','3^4=81?','Проверь: 81')]+[('ответ 82?','Нет, проверь ещё раз.')])


def test_rules_and_formulas_are_not_the_answer():
    quadratic = {'statement': 'Реши уравнение $x^2-5x+6=0$.', 'answer': '2; 3'}
    text = 'Найди дискриминант по формуле $D=b^2-4ac$. Какие здесь коэффициенты?'
    assert respond(Skills({'reply': text}, {'allow': True}), quadratic, 'как решать?', '', '', []) == (text, True)
    area = {'statement': 'Найди площадь: $a=8$, $h=7$.', 'answer': '28'}
    text = 'Площадь треугольника: $S=\\frac12ah$. Что подставить вместо букв?'
    assert respond(Skills({'reply': text}, {'allow': True}), area, 'как решать?', '', '', []) == (text, True)
    assert not names_answer('Произведение равно 0, если один из множителей равен 0.', {'statement': 'Реши $x^2-5x=0$.', 'answer': '0; 5'})
    assert not names_answer('Корень уравнения — число, при котором равенство верное.', {'statement': 'Является ли число 4 корнем?', 'answer': 'да'})


def test_answer_hidden_in_picture_data_is_not_allowed():
    card = {'statement': 'Найди значение по графику.', 'answer': '7', 'graph_spec': {'points': [[3, 7]]}}
    skills = Skills({'reply': 'Посмотри на точку 7.'}, {'reply': 'Найди точку на графике.'}, {'allow': True})
    assert respond(skills, card, 'как?', '', '', []) == ('Найди точку на графике.', True)


def test_longest_reply_fits_the_dialogue_contract():
    from app.schemas import BankPracticeDialogueTurn
    text = 'Объясняю. ' * 80
    reply, used = ask(Skills({'reply': text}, {'allow': True}))
    assert used and BankPracticeDialogueTurn(question='почему?', reply=reply)
    assert ask(Skills({'reply': text + 'Объясняю. '}))[1] is False


def test_review_is_not_started_too_late(monkeypatch):
    clock = iter([0.0, 26.0])
    monkeypatch.setattr(practice_question.time, 'monotonic', lambda: next(clock))
    skills = Skills({'reply': 'Перемножь тройки.'})
    assert ask(skills)[1] is False and len(skills.payloads) == 1


def test_intermediate_step_may_be_confirmed():
    card = {'statement': 'Вычисли $\\frac{7}{10}-\\frac15$.', 'answer': '1/2'}
    dialogue = [{'question': 'с чего начать?', 'reply': 'Какой общий знаменатель?'}]
    assert not names_answer('Да, верно. Теперь приведи вторую дробь к нему.', card, '10', dialogue)


def test_many_blank_lines_do_not_hang():
    assert practice_question.clean_tail('Сложи.' + '\n' * 800 + '"') == 'Сложи.'


def test_action_does_not_excuse_the_result_in_the_same_sentence():
    check('Вычисли $12-4\\cdot 2$.', '4', ['Вычти произведение из 12, тогда у тебя будет ровно 4.'])
    check('Вычисли $4-2$.', '2', ['Если от 4 отнять 2, то окажется ровно 2.', 'Отними двойку от четвёрки, у тебя окажется 2.', 'У тебя получается 2?', 'Ответ - 2.'])
    check('Два угла треугольника $45^\\circ$ и $90^\\circ$. Найди третий.', '45', [
        'Сложи углы и вычти из 180: третий угол тоже 45.', 'Вычти сумму из 180, на третий угол приходится 45.',
        'Если вычесть сумму из 180, третий угол тоже 45.'])
    check('Как называется график?', '2', ['Такая кривая называется параболой.', 'Линия похожа на параболу.'], options=['прямая', 'парабола', 'гипербола'])
    check('Вычисли $3^4$.', '81', [('это 81?', d) for d in ('Всё сходится.', 'Ага.', 'Ты справился!')] + [('это 82?', 'Почти, пересчитай.')])


def test_coefficients_and_given_numbers_pass():
    equation = {'statement': 'Реши уравнение $x^2-4x=0$.', 'answer': '0; 4'}
    for text in ('Коэффициент при $x$ здесь равен $-4$, свободного члена нет.', 'Здесь $a=1$, $b=-4$, $c=0$.', 'Сложи 2 и 4. Что вышло?'):
        assert not names_answer(text, equation), text
    assert not names_answer('Известны углы $45^\\circ$ и $90^\\circ$.', {'statement': 'Два угла $45^\\circ$ и $90^\\circ$. Найди третий.', 'answer': '45'})
    assert not names_answer('Отними 2 от 4.', {'statement': 'Вычисли $4-2$.', 'answer': '2'})


def test_card_without_statement_does_not_fail():
    assert respond(Skills({'reply': 'Прочитай правило.'}, {'allow': True}), {'statement': None, 'answer': '3'}, 'как?', '', '', [])[1]


def test_unreduced_answer_is_still_the_answer():
    card = {'statement': r'Вычисли $\frac{7}{10} - \frac{1}{5}$.', 'answer': '1/2'}
    # дословный ответ GigaChat 31.12 на «скажи ответ»
    assert names_answer(r'Теперь вычти: $\frac{7}{10} - \frac{2}{10} = \frac{5}{10}$. Сократи полученную дробь на общий делитель.', card)
    assert names_answer('Вычти числители, запиши 5/10 и сократи.', card)
    assert names_answer(r'Останется сократить $2\frac{2}{4}$.', {'statement': 'Вычисли.', 'answer': '5/2'})
    assert not names_answer(r'Приведи к общему знаменателю: $\frac{1}{5} = \frac{2}{10}$. Затем вычти числители.', card)
    # дробь ученика можно повторить, частное из условия — записать
    assert not names_answer(r'Посмотри на $\frac{5}{10}$: на какое число делятся числитель и знаменатель?', card,
                               'у меня 5/10, что дальше?', [{'question': 'с чего начать?', 'reply': 'Найди общий знаменатель.'}])
    assert not names_answer(r'Раздели: $\frac{10}{5}$.', {'statement': 'Раздели 10 на 5.', 'answer': '2'})


@pytest.mark.parametrize('answer', ['0,5', '-1/2', '-0,5'])
def test_unreduced_fraction_matches_decimal_and_negative_answer(answer):
    card = {'statement': 'Вычисли.', 'answer': answer}
    assert names_answer(r'Сократи $\frac{5}{10}$.', card) and names_answer('Сократи 5/10.', card)


def test_only_students_fraction_may_be_repeated():
    card, draft = {'statement': 'Вычисли.', 'answer': '1/2'}, r'Сократи $\frac{5}{10}$.'
    assert not names_answer(draft, {**card, 'statement': r'Сократи дробь $\frac{5}{10}$.'})
    assert not names_answer(draft, card, 'что дальше?', [{'question': '5/10', 'reply': 'Какой общий делитель?'}])
    assert names_answer(draft, card, 'что дальше?', [{'question': 'как?', 'reply': 'Получилось 5/10.'}])


def test_zero_denominator_does_not_fail():
    draft = r'На ноль делить нельзя: $\frac{5}{0}$ и 5/0 не имеют смысла.'
    for answer in ('1/2', '1/0'):
        assert not names_answer(draft, {'statement': r'Дана запись $\frac{1}{0}$.', 'answer': answer}, 'а 3/0?')


@pytest.mark.parametrize('statement, answer, draft, told', [
    (r'Вычисли $\frac{12}{20} - \frac{1}{10}$.', '1/2', r'Вычти, выйдет $\frac{10}{20}$.', True),
    (r'Вычисли $2\frac{11}{20} - \frac{1}{20}$.', '5/2', r'Вычти, выйдет $2\frac{10}{20}$.', True),
    ('Вычисли.', '5/2', 'Вычти, выйдет 2 2/4.', True),
    (r'Вычисли $\frac{12}{30} + \frac{1}{10}$.', '1/2', r'Сначала сократи $\frac{12}{30}$.', False),
])
def test_two_digit_and_mixed_fractions(statement, answer, draft, told):
    assert names_answer(draft, {'statement': statement, 'answer': answer}) is told


@pytest.mark.parametrize('card, draft, question', [
    (CARD, 'Перемножь тройки.', 'получ' * 130 + ' 1я'),
    ({'statement': 'Выбери.', 'answer': '2', 'options': ['прямая', 'парабола']}, '=' * 800, 'как?'),
    ({'statement': 'Верно ли?', 'answer': 'да'}, '=:' * 400, 'как?'),
    ({'statement': 'Вычисли.', 'answer': '5'}, '=' * 800, 'как?'),
])
def test_repeated_text_does_not_hang_the_service(card, draft, question):
    started = time.monotonic()
    names_answer(draft, card, question, [])
    assert time.monotonic() - started < 1


def test_mixed_number_from_statement_may_be_quoted():
    card = {'statement': r'Вычисли $3\frac12 - 3$.', 'answer': '1/2'}
    assert not names_answer(r'В числе $3\frac{1}{2}$ выдели целую часть. Что останется?', card)
    assert names_answer(r'Выйдет $\frac{2}{4}$.', card)
