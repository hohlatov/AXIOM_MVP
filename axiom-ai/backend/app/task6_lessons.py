"""Worked examples using exact arithmetic and explicit mathematical markup."""
from decimal import Decimal
from fractions import Fraction
from math import gcd


def frac(n, d=None):
    if d is None:
        value = Fraction(n)
        n, d = value.numerator, value.denominator
        if d == 1:
            return str(n)
    return rf'\frac{{{n}}}{{{d}}}'


def math(expression):
    return rf'\[{expression}\]'


def decimal(value):
    value = Fraction(value)
    # All decimal exercises in this pilot have terminating decimal answers.
    text = format(Decimal(value.numerator) / Decimal(value.denominator), 'f')
    return text.rstrip('0').rstrip('.').replace('.', ',') if '.' in text else text


def tex_decimal(value):
    return str(value).replace(',', '{,}').replace('.', '{,}')


def places(text):
    return len(text.split('.')[1]) if '.' in text else 0


def build_lesson(sid, probe):
    check = probe['verification']
    raw = check['operands']
    values = list(map(Fraction, raw))
    result = Fraction(probe['expected'][0])
    if sid == 'mixed_conversion':
        whole, part = values
        n, d = part.numerator, part.denominator
        count = int(whole) * d
        return '\n\n'.join([
            'Чтобы записать число одной дробью, переведи целые в доли и прибавь дробную часть.',
            f'1. Умножь целую часть на знаменатель. Так ты узнаешь, сколько долей в {whole} целых:',
            math(rf'{whole} \times {d} = {count}'),
            f'2. Прибавь числитель дробной части — {n}:',
            math(f'{count} + {n} = {count+n}'),
            f'3. Запиши результат в числитель. Знаменатель оставь {d}: мы считаем те же доли.',
            math(rf'{whole}\,{frac(part)} = {frac(count+n,d)}'),
        ])
    if sid in {'1.3.3.s1', '1.3.3.s2'}:
        subtract = sid.endswith('s2')
        width = max(map(places, raw))
        aligned = [format(Decimal(v), f'.{width}f') for v in raw]
        a, b = [int(Decimal(v) * 10**width) for v in aligned]
        out = a-b if subtract else a+b
        sign = '-' if subtract else '+'
        # Explain each column, including carrying/borrowing, using this example.
        labels = ['единицы', 'десятки', 'сотни', 'тысячи']
        fraction_labels = ['десятые', 'сотые', 'тысячные']
        digits = max(len(str(a)), len(str(b)), len(str(out)))
        left, right = str(a).zfill(digits), str(b).zfill(digits)
        transfer = 0
        steps = []
        for i in range(digits):
            x, y = int(left[-1-i]), int(right[-1-i])
            label = fraction_labels[width-i-1] if i < width else labels[i-width]
            if subtract:
                adjusted = x-transfer
                prior = f'Осталось {adjusted}: одну уже заняли справа. ' if transfer else ''
                if adjusted < y:
                    steps.append(f'{label.capitalize()}: из {adjusted} нельзя вычесть {y}. Займи 1 в соседнем разряде слева — это 10 в текущем. Получится {adjusted+10} − {y} = {adjusted+10-y}.')
                    transfer = 1
                else:
                    steps.append(f'{label.capitalize()}: {prior}{adjusted} − {y} = {adjusted-y}.')
                    transfer = 0
            else:
                total = x+y+transfer
                expression = f'{x} + {y}' + (' + 1' if transfer else '')
                explanation = f'{label.capitalize()}: {expression} = {total}.'
                if total >= 10:
                    explanation += f' Запиши {total%10}, а 1 перенеси в соседний разряд слева.'
                steps.append(explanation)
                transfer = total//10
        operation = 'вычитай' if subtract else 'складывай'
        column = (r'\begin{array}{r}' + tex_decimal(aligned[0]) + r'\\'
                  + r'\underline{' + sign + r'\;' + tex_decimal(aligned[1]) + r'}\\'
                  + tex_decimal(format(Decimal(out)/10**width, f'.{width}f')) + r'\end{array}')
        return '\n\n'.join([
            '1. Запиши числа друг под другом: запятая под запятой. Если знаков после запятой не хватает, допиши ноль справа — число от этого не изменится.',
            math(column),
            f'2. Начни справа и {operation} по разрядам.',
            *steps,
            '3. В ответе поставь запятую под запятыми исходных чисел.',
            math(f'{tex_decimal(raw[0])} {sign} {tex_decimal(raw[1])} = {tex_decimal(decimal(result))}'),
        ])
    if sid == '1.3.4.s1':
        a, b = [int(Decimal(v) * 10**places(v)) for v in raw]
        p, q = map(places, raw)
        return '\n\n'.join([
            '1. Сначала умножь числа без запятых:',
            math(rf'{a} \times {b} = {a*b}'),
            f'2. Посчитай знаки после запятой: в первом числе — {p}, во втором — {q}. Всего {p+q}.',
            f'3. В результате отсчитай справа {p+q} знака и поставь запятую. Если цифр не хватает, добавь нули слева.',
            math(rf'{tex_decimal(raw[0])} \times {tex_decimal(raw[1])} = {tex_decimal(decimal(result))}'),
        ])
    if sid == '1.3.4.s2':
        shift = places(raw[1])
        factor = 10**shift
        a, b = [decimal(v*factor) for v in values]
        return '\n\n'.join([
            f'1. Сделай делитель целым: умножь его на {factor}.',
            math(rf'{tex_decimal(raw[1])} \times {factor} = {tex_decimal(b)}'),
            f'2. Первое число тоже умножь на {factor}. Если увеличить оба числа одинаково, ответ при делении не изменится.',
            math(rf'{tex_decimal(raw[0])} \times {factor} = {tex_decimal(a)}'),
            '3. Теперь раздели полученные числа:',
            math(rf'{tex_decimal(a)} \div {tex_decimal(b)} = {tex_decimal(decimal(result))}'),
            'Значит,',
            math(rf'{tex_decimal(raw[0])} \div {tex_decimal(raw[1])} = {tex_decimal(decimal(result))}'),
        ])
    if sid == '1.3.5.s1':
        count = places(raw[0])
        denominator = 10**count
        numerator = int(values[0]*denominator)
        divisor = gcd(numerator, denominator)
        steps = [f'1. После запятой здесь {count} знака. Поэтому запиши число без запятой в числитель, а в знаменатель — {denominator}.',
                 math(f'{tex_decimal(raw[0])} = {frac(numerator,denominator)}')]
        if divisor > 1:
            steps += [f'2. Сократи дробь: раздели и числитель, и знаменатель на {divisor}.',
                      math(frac(f'{numerator} \\div {divisor}', f'{denominator} \\div {divisor}') + ' = ' + frac(result))]
        return '\n\n'.join(steps)
    if sid == '1.3.5.s2':
        value = values[0]
        denominator = 10
        while denominator % value.denominator:
            denominator *= 10
        multiplier = denominator // value.denominator
        numerator = int(value*denominator)
        return '\n\n'.join([
            f'1. Сделай знаменатель равным {denominator}. Для этого умножь и числитель, и знаменатель на {multiplier}.',
            math(frac(value) + ' = ' + frac(f'{value.numerator} \\times {multiplier}', f'{value.denominator} \\times {multiplier}') + ' = ' + frac(numerator,denominator)),
            f'2. Знаменатель {denominator} подсказывает, сколько знаков нужно после запятой: {len(str(denominator))-1}. Запиши числитель с таким количеством знаков.',
            math(frac(numerator,denominator) + ' = ' + tex_decimal(decimal(result))),
        ])
    if sid in {'fraction_multiplication', 'fraction_division'}:
        a, b = values
        factor = 1/b if sid == 'fraction_division' else b
        steps = []
        if sid == 'fraction_division':
            steps = ['1. Первую дробь оставь. Во второй поменяй числитель и знаменатель местами. Деление замени умножением.',
                     math(frac(a) + r' \div ' + frac(b) + ' = ' + frac(a) + r' \times ' + frac(factor))]
        top, bottom = a.numerator*factor.numerator, a.denominator*factor.denominator
        steps += ['Умножь числители между собой, а знаменатели — между собой:',
                  math(frac(a) + r' \times ' + frac(factor) + ' = ' + frac(f'{a.numerator} \\times {factor.numerator}', f'{a.denominator} \\times {factor.denominator}') + ' = ' + frac(top,bottom))]
        divisor = gcd(abs(top), bottom)
        if divisor > 1:
            steps += [f'Сократи дробь: раздели числитель и знаменатель на {divisor}.',
                      math(frac(f'{top} \\div {divisor}', f'{bottom} \\div {divisor}') + ' = ' + frac(result))]
        return '\n\n'.join(steps)
    if sid in {'equivalent_fractions', 'common_denominator', 'different_denominators'}:
        denominator = check.get('denominator')
        if denominator is None:
            denominator = values[0].denominator * values[1].denominator // gcd(values[0].denominator,values[1].denominator)
        steps = [f'Нужен знаменатель {denominator}. Чтобы дробь не изменилась, умножай её числитель и знаменатель на одно и то же число.']
        for value in values:
            multiplier = denominator // value.denominator
            steps += [f'Найди, на сколько нужно умножить знаменатель: {denominator} : {value.denominator} = {multiplier}. На столько же умножь числитель.',
                      math(frac(value) + ' = ' + frac(f'{value.numerator} \\times {multiplier}', f'{value.denominator} \\times {multiplier}') + ' = ' + frac(int(value*denominator),denominator))]
        if sid != 'different_denominators':
            return '\n\n'.join(steps)
    else:
        steps = []
        denominator = values[0].denominator
    if sid in {'same_denominator', 'different_denominators'}:
        subtract = check['operation'] == 'subtract'
        sign = '-' if subtract else '+'
        action = 'вычти' if subtract else 'сложи'
        left, right = [int(v*denominator) for v in values]
        top = left-right if subtract else left+right
        steps += [f'Знаменатели одинаковые. Теперь {action} числители, а знаменатель оставь.',
                  math(frac(left,denominator) + f' {sign} ' + frac(right,denominator) + ' = ' + frac(f'{left} {sign} {right}',denominator) + ' = ' + frac(top,denominator))]
        if gcd(abs(top),denominator)>1:
            steps += ['Сократи полученную дробь:', math(frac(top,denominator) + ' = ' + frac(result))]
        return '\n\n'.join(steps)
    raise ValueError(f'Нет объяснения для навыка {sid}')
