"""Structured worked lessons for equation and probability practice."""
import re
from .equation_coach import plan
from .equation_math import equation,polynomial,expression


def pack(key,title,lines,example,rule,important=''):
    steps=[]
    for line in lines:
        action,sep,detail=line.partition('. ')
        steps.append({'action':action+('.' if sep else ''),'detail':detail})
    return {'id':key,'title':title,'steps':steps,'example':example,'example_label':'Пример на других числах','rule':rule,'important':important,'supplementary':False}


def equation_lesson(card):
    if not card.get('equation_practice_enabled') or 9 not in card.get('oge_task_numbers',[]):return None
    eq=equation(card);p=polynomial(eq);mode=card.get('equation_mode','roots');sid=card['skill_id']
    a,b,c=p.nth(2),p.nth(1),p.nth(0)
    # Choose the example by the actual equation, including exceptional cases.
    if mode=='check':key='check'
    elif mode=='discriminant':key='discriminant'
    elif mode=='count':key='count'
    elif not a:
        key='special' if not b else 'fractions' if 'frac' in eq or re.search(r'\d[.,]\d',eq) else 'brackets' if '(' in eq else 'linear'
    elif not b:key='square'
    elif not c:key='factor_x'
    elif sid=='3.2.1.zero_product':key='product'
    elif sid=='3.2.3.s2':key='vieta'
    else:key='quadratic'
    if a:
        from .quadratic_lessons import for_card
        return for_card({**card,'equation':eq},key)
    if key in ('check','brackets','fractions','special'):
        from .linear_lessons import for_card
        return for_card({**card,'equation':eq},key)
    # A small, bounded pool keeps the explanation easy to calculate mentally.
    candidates=(1,3,4) if key in ('quadratic','discriminant','vieta') else (1,2,3)
    def sample_equation(t):
        return {
            'linear':f'2x+1={2*t+1}', 'check':f'2x+1={2*t+1}',
            'brackets':f'2(x+1)+x={3*t+2}',
            'fractions':rf'\frac{{x+1}}{{3}}=\frac{{{t+1}}}{{3}}',
            'square':f'2x^2={2*t*t}', 'factor_x':f'x^2-{t}x=0',
            'product':f'(x-{t})(2x+6)=0',
            'quadratic':f'x^2-{t+2}x+{2*t}=0',
            'discriminant':f'x^2-{t+2}x+{2*t}=0',
            'vieta':f'x^2-{t+2}x+{2*t}=0',
            'count':f'x^2-{2*t}x+{t*t}=0',
            'special':f'{t}(x+2)={t}x+{2*t}'}[key]
    t=candidates[0]
    for candidate in candidates:
        sample=sample_equation(candidate)
        if p.is_zero:
            if re.sub(r'\s+','',sample)!=re.sub(r'\s+','',eq):
                t=candidate;break
        elif polynomial(sample).monic()!=p.monic():
            t=candidate;break
    examples={
      'linear':('Как решить линейное уравнение',[
          f'Решим $2x+1={2*t+1}$.',f'Переносим число вправо с другим знаком: $2x={2*t+1}-1$.',f'Получаем $2x={2*t}$ и делим обе части на 2: $x={t}$.',f'Проверка: $2\\cdot {t}+1={2*t+1}$.'],
          'Собери слагаемые с x в одной части, числа — в другой. Затем раздели обе части на коэффициент при x.'),
      'brackets':('Как решить уравнение со скобками',[
          f'Решим $2(x+1)+x={3*t+2}$.',f'Умножаем 2 на каждое слагаемое: $2x+2+x={3*t+2}$.',f'Собираем подобные и переносим число: $3x={3*t+2}-2={3*t}$.',f'Делим обе части на 3: $x={t}$.'],
          'Число перед скобками умножай на каждое слагаемое. При минусе перед скобками меняются все знаки внутри.'),
      'fractions':('Как решить уравнение с дробями',[
          rf'Решим $\dfrac{{x+1}}{{3}}=\dfrac{{{t+1}}}{{3}}$.',
          f'Умножаем обе части на 3: $x+1={t+1}$.',f'Переносим единицу: $x={t+1}-1={t}$.'],
          'Умножь обе части и каждое слагаемое на общий знаменатель. После сокращения реши полученное уравнение.'),
      'special':('Как разобраться с особыми случаями',[
          r'$3(x+2)=3x+6$. Раскрываем скобки: $3x+6=3x+6$.',
          r'Вычитаем $3x$ из обеих частей: $6=6$. Это верно при любом x.',
          r'А уравнение $3(x+2)=3x+7$ даёт $6=7$ — неверное равенство. Поэтому решений нет.'],
          'Если x исчез, сравни оставшиеся числа: верное равенство — подходит любое число, неверное — решений нет.'),
      'square':('Как решить уравнение с квадратом',[
          f'$2x^2={2*t*t}$. Делим обе части на 2: $x^2={t*t}$.',f'Оба числа подходят: $({t})^2={t*t}$ и $(-{t})^2={t*t}$.',f'Корни примера: $-{t}$ и ${t}$.',r'Для $x^2=0$ корень один; для $x^2=-2$ действительных корней нет.'],
          'У положительного числа два квадратных корня с разными знаками; у нуля один; у отрицательного действительных квадратных корней нет.'),
      'factor_x':('Как вынести x за скобки',[
          f'$x^2-{t}x=0$. В каждом слагаемом есть множитель x.',f'Выносим его: $x(x-{t})=0$.',f'Приравниваем множители к нулю: $x=0$ или $x-{t}=0$.',f'Корни примера: $0$ и ${t}$.'],
          'Произведение равно нулю, если хотя бы один множитель равен нулю. На x не дели: так можно потерять нулевой корень.'),
      'product':('Как решить уравнение в виде произведения',[
          f'$(x-{t})(2x+6)=0$. Один из множителей должен быть равен нулю.',f'$x-{t}=0$ или $2x+6=0$.',f'Из первой скобки $x={t}$, из второй $x=-3$.'],
          'Приравняй каждый множитель к нулю отдельно, реши полученные уравнения и собери все корни.'),
      'discriminant':('Как вычислить дискриминант',[
          r'Для $2x^2-7x+3=0$ коэффициенты: $a=2$, $b=-7$, $c=3$.',r'$D=b^2-4ac=(-7)^2-4\cdot2\cdot3=49-24=25$.'],
          'Сначала приведи уравнение к виду ax²+bx+c=0. В формулу D=b²−4ac подставляй коэффициенты вместе с их знаками.'),
      'count':('Как определить количество корней',[
          r'$x^2-6x+9=0$: $D=(-6)^2-4\cdot1\cdot9=0$. Значит, корень один.',r'$x^2-1=0$ имеет два корня, а $x^2+1=0$ — ни одного действительного.'],
          'Если D>0 — два корня, D=0 — один, D<0 — действительных корней нет.'),
      'quadratic':('Как решить квадратное уравнение',[
          r'$2x^2-7x+3=0$. Здесь $a=2$, $b=-7$, $c=3$.',r'$D=(-7)^2-4\cdot2\cdot3=25$.',r'$x=\dfrac{7\pm5}{4}$. Отдельно считаем с плюсом и с минусом.',r'$x_1=3$, $x_2=\dfrac{1}{2}$.'],
          'Приведи уравнение к ax²+bx+c=0, вычисли D=b²−4ac и при D≥0 используй формулу x=(−b±√D)/(2a).'),
      'vieta':('Как подобрать корни по теореме Виета',[
          f'$x^2-{t+2}x+{2*t}=0$. Ищем два числа с суммой ${t+2}$ и произведением ${2*t}$.',f'Подходят 2 и {t}: $2+{t}={t+2}$, $2\\cdot{t}={2*t}$.',f'Корни примера: $2$ и ${t}$.'],
          'Для x²+bx+c=0 сумма корней равна −b, а произведение — c. Проверь оба условия.'),
      'check':('Как проверить, является ли число корнем',[
          f'Проверим число ${t}$ в уравнении $2x+1={2*t+1}$.',f'Подставляем его вместо x: слева $2\\cdot{t}+1={2*t+1}$.',f'Справа тоже ${2*t+1}$. Равенство верно, значит, число подходит.'],
          'Подставь предложенное число вместо каждого x и сравни значения левой и правой частей.')}
    title,example,rule=examples[key]
    if key in ('discriminant','quadratic'):
        example=[
            f'$x^2-{t+2}x+{2*t}=0$. Здесь $a=1$, $b=-{t+2}$, $c={2*t}$.',
            f'$D=(-{t+2})^2-4\\cdot1\\cdot{2*t}={(t+2)**2}-{8*t}={(t-2)**2}$.']
        if key=='quadratic':
            example += [f'$x=\\dfrac{{{t+2}\\pm{t-2}}}{{2}}$. Отдельно считаем с плюсом и с минусом.',f'$x_1={t}$, $x_2=2$.']
    elif key=='special':
        example=[f'${t}(x+2)={t}x+{2*t}$. Раскрываем скобки: ${t}x+{2*t}={t}x+{2*t}$.',
                 f'Вычитаем ${t}x$ из обеих частей: ${2*t}={2*t}$. Это верно при любом x.',
                 f'А уравнение ${t}(x+2)={t}x+{2*t+1}$ даёт ${2*t}={2*t+1}$ — неверное равенство. Поэтому решений нет.']
    elif key=='count':
        example=[f'$x^2-{2*t}x+{t*t}=0$.',f'$D=(-{2*t})^2-4\\cdot1\\cdot{t*t}=0$. Значит, корень один.',r'При положительном дискриминанте корней два, при отрицательном — действительных корней нет.']
    lines=re.split(r'\n\n\d+\. ',plan(card))
    lines[0]=re.sub(r'^\d+\. ','',lines[0])
    return pack('equation_'+key,title,lines,example,rule)


def probability_lesson(card):
    from .probability_lessons import for_card
    return for_card(card)
