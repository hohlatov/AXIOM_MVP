"""Short, task-specific plans for single fractions and prerequisite questions."""
import re


def context_steps(card,focus):
    spec=card.get('variant_spec',{});statement=card['statement']
    if focus=='proper_improper':
        if not spec.get('pairs') and re.search(r'Сколько (?:неправильных|правильных) дробей в списке',statement,re.I):
            spec={**spec,'pairs':True,'count_proper':'неправильных' not in statement.lower()}
        parameter=re.search(r'\\(?:frac|dfrac)\{n(?:\+(\d+))?\}\{(\d+)\}',statement)
        if 'shift' not in spec and parameter:
            shift=int(parameter[1] or 0);den=int(parameter[2]);top='n'+('+'+str(shift) if shift else '')
            steps=[f'У правильной дроби числитель меньше знаменателя. Запиши ${top} < {den}$.']
            if re.search(r'больше.*\\(?:frac|dfrac)\{?1\}?\{?2\}?',statement):
                steps.append(f'Дробь ещё должна быть больше половины: значит, ${top}$ должно быть больше половины числа {den}. Выполняться должны оба условия.')
            if shift:steps.append(f'Вычти {shift} из обеих частей неравенства, чтобы получить условие для n.')
            steps.append('Запиши все подходящие натуральные числа, начиная с одного. Проверь их подстановкой; при строгом знаке граница не входит.')
            return steps
        denominator=re.search(r'знаменателем (\d+)',statement)
        if denominator and 'наибольшую правильную' in statement.lower():
            den=denominator[1]
            return [f'У правильной дроби числитель должен быть меньше знаменателя {den}.',f'Возьми наибольшее натуральное число, которое меньше {den}. Запиши его в числитель, а {den} — в знаменатель.']
        if denominator and 'наименьшую неправильную' in statement.lower() and 'больше 1' in statement:
            den=denominator[1]
            return [f'Чтобы дробь была больше одного, числитель должен быть больше знаменателя {den}. Равные числа дали бы ровно одно.',f'Выбери наименьшее натуральное число больше {den} и запиши его в числитель. Знаменатель оставь.']
        if spec.get('pairs'):
            kind='правильные' if spec['count_proper'] else 'неправильные'
            rule='числитель меньше знаменателя' if spec['count_proper'] else 'числитель больше знаменателя или равен ему'
            return ['У каждой дроби сравни верхнее число с нижним.',f'Отметь {kind} дроби: у них {rule}.','Посчитай отмеченные дроби. Складывать сами дроби не нужно: в ответе требуется их количество.']
        if 'shift' in spec:
            shift,den=spec['shift'],spec['denominator'];proper=spec['count_proper']
            steps=[f'Сравни числитель $n+{shift}$ со знаменателем {den}. '+('У правильной дроби числитель меньше знаменателя.' if proper else 'У неправильной дроби числитель больше знаменателя или равен ему.'),
                    f'Запиши условие: $n+{shift} '+('<' if proper else r'\ge')+f' {den}$. Вычти {shift} из обеих частей: это поможет найти границу для n.',
                    'Возьми натуральные числа, начиная с одного. Посчитай, сколько из них подходит; сама граница не входит, потому что знак строгий.']
            if not proper:
                steps[1]+=' Найденная граница — это наименьшее значение n. Оно и будет ответом.'
                return steps[:2]
            return steps
    if focus=='fraction_meaning':
        return ['Определи, сколько равных частей было всего. Если есть несколько одинаковых коробок, умножь число коробок на число деталей в одной.',
                'Определи, сколько частей взяли. Если известно, сколько осталось, вычти это из общего количества.',
                'В числитель запиши число взятых частей, в знаменатель — общее число частей. Так дробь показывает, какую часть целого взяли.']
    target=re.search(r'к знаменателю\s+(\d+)',statement,re.I)
    given=re.search(r'\\(?:frac|dfrac)\{(\d+)\}\{(\d+)\}',statement)
    if focus=='common_denominator' and (card.get('target_denominator') or (target and given)):
        old=spec.get('denominator') or int(given[2]);new=card.get('target_denominator') or int(target[1])
        return [f'Раздели нужный знаменатель {new} на исходный {old}. Получишь множитель, который превращает один знаменатель в другой.',
                'Умножь на этот множитель и числитель, и знаменатель. Его можно сократить обратно — значит, значение дроби не изменилось.',
                f'Запиши новую дробь со знаменателем {new}. Здесь её не сокращай: нужен именно этот знаменатель.']
    if focus=='equivalent_fractions' and spec.get('kind')=='missing_fraction_component':
        if spec['missing_top']:
            return ['Раздели новый знаменатель на исходный: узнаешь, во сколько раз он увеличился.',
                    'Умножь исходный числитель на тот же множитель — получишь x. Оба числа дроби меняются одинаково, поэтому её значение сохраняется.']
        return ['Раздели новый числитель на исходный: узнаешь, во сколько раз он увеличился.',
                'Умножь исходный знаменатель на тот же множитель — получишь x. Если изменить только числитель, значение дроби изменится.']
    return None
