"""Step plans and localized arithmetic feedback, never evaluated final answers."""
import ast
import re
from math import lcm
from .practice_math import canonical, expression, evaluate
from .practice_hint_context import context_steps


def read_expression(text):
    # In handwritten work, a/b denotes one ordinary fraction even next to × or ÷.
    text=re.sub(r'(?<![\d.])(\d+)\s*/\s*(\d+)(?![\d.])',lambda m:r'\frac{'+m[1]+'}{'+m[2]+'}',text)
    return expression(text)


def call(node, name):
    return isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id==name and len(node.args)==2


def render(node):
    if isinstance(node,ast.Constant):return str(node.value).replace('.',',')
    if isinstance(node,ast.UnaryOp):return ('-' if isinstance(node.op,ast.USub) else '+')+render(node.operand)
    if call(node,'F'):return r'\frac{'+render(node.args[0])+'}{'+render(node.args[1])+'}'
    if call(node,'M'):return render(node.args[0])+r'\,'+render(node.args[1])
    if isinstance(node,ast.BinOp):
        op={ast.Add:'+',ast.Sub:'-',ast.Mult:r'\times',ast.Div:r'\div',ast.Pow:'^'}.get(type(node.op),'?')
        def operand(child,right=False):
            value=render(child)
            if isinstance(child,ast.BinOp):
                precedence={ast.Add:1,ast.Sub:1,ast.Mult:2,ast.Div:2,ast.Pow:3}
                if precedence[type(child.op)]<precedence[type(node.op)] or (right and isinstance(node.op,(ast.Sub,ast.Div))):
                    return r'\left('+value+r'\right)'
            return value
        return operand(node.left)+' '+op+' '+operand(node.right,True)
    raise ValueError('Неподдерживаемая запись.')


def fraction(node):
    if call(node,'F'):
        a,b=(evaluate(x) for x in node.args)
        if a.denominator==b.denominator==1 and b>0:return int(a),int(b)
    if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
        if isinstance(node.left,ast.Constant) and isinstance(node.right,ast.Constant):
            a,b=evaluate(node.left),evaluate(node.right)
            if a.denominator==b.denominator==1 and b>0:return int(a),int(b)
    return None


def sign_count(n):
    return 'знак' if n%10==1 and n%100!=11 else 'знака' if 2<=n%10<=4 and not 12<=n%100<=14 else 'знаков'


def mixed_step(node):
    whole=render(node.args[0]);part=fraction(node.args[1])
    if not part:return None
    a,b=part
    return f'Переведи ${render(node)}$ в неправильную дробь: умножь целую часть {whole} на знаменатель {b}, затем прибавь {a}. Так ты посчитаешь все доли — это новый числитель. Знаменатель {b} оставь: размер долей не изменился.'


def mixed_steps(node):
    part=fraction(node.args[1])
    if not part:return []
    top,den=part;whole=render(node.args[0])
    return [f'Умножь целую часть {whole} на знаменатель {den}: посчитаешь, сколько долей в целых.',
            f'Прибавь числитель {top}: добавишь оставшиеся доли. Полученное число — новый числитель.',
            f'Знаменатель {den} оставь, потому что размер долей не изменился.']


def operation_steps(node, right=None):
    """Describe a single operation. Only denominators/multipliers may be evaluated."""
    a,b=fraction(node.left),fraction(node.right)
    if a and isinstance(node.right,ast.Constant) and isinstance(node.right.value,int):b=(node.right.value,1)
    if b and isinstance(node.left,ast.Constant) and isinstance(node.left.value,int):a=(node.left.value,1)
    op=node.op
    if a and b:
        top,den=a;other,den2=b
        if isinstance(op,(ast.Add,ast.Sub)):
            action='сложи' if isinstance(op,ast.Add) else 'вычти'
            if den!=den2:
                common=lcm(den,den2)
                bigger=max(den,den2)
                product=den*den2
                search=(f'Проверь больший знаменатель {bigger}: он уже делится на оба числа.' if common==bigger else f'Перебирай кратные большего знаменателя {bigger}: подойдёт {common}.')
                backup=f'Если трудно найти, перемножь знаменатели: ${den} \\times {den2} = {product}$ — это тоже подойдёт.'
                return [f'Найди общий знаменатель — число, которое делится и на {den}, и на {den2}. {search} {backup}',
                        f'Найди множители: ${common} \\div {den} = {common//den}$ и ${common} \\div {den2} = {common//den2}$. Они показывают, во сколько раз нужно увеличить знаменатели.',
                        f'У первой дроби умножь числитель и знаменатель на {common//den}, у второй — на {common//den2}. Общий множитель можно сократить и получить исходную дробь — значит, её значение не изменилось.',
                        f'{action.capitalize()} новые числители. Знаменатель {common} оставь: теперь ты считаешь одинаковые доли.']
            return [f'Знаменатели уже одинаковые: {den}. {action.capitalize()} только числители: ${top} '+('+' if isinstance(op,ast.Add) else '-')+f' {other}$.',f'Знаменатель {den} оставь: размер долей тот же, меняется только их количество.']
        if isinstance(op,ast.Div):
            return [f'Первую дробь ${render(node.left)}$ оставь. Во второй поменяй числитель {other} и знаменатель {den2} местами.',
                    'Замени деление умножением на перевёрнутую дробь.',
                    'Сократи общие множители сверху и снизу, если они есть. Затем перемножь числители между собой и знаменатели между собой.']
        if isinstance(op,ast.Mult):
            return ['Если есть общие множители сверху и снизу, сократи их: так числа станут меньше, а значение дроби сохранится.',
                    f'Перемножь числители {top} и {other}. Отдельно перемножь знаменатели {den} и {den2}.',
                    'Первое произведение запиши в числитель, второе — в знаменатель. Знаменатели тоже перемножаются: ты находишь часть от части.']
    decimal=any(isinstance(n,ast.Constant) and isinstance(n.value,float) for n in ast.walk(node))
    if decimal and isinstance(node.left,ast.Constant) and isinstance(node.right,ast.Constant):
        if isinstance(op,(ast.Add,ast.Sub)):
            return [f'Запиши ${render(node.left)}$ и ${render(node.right)}$ в столбик: запятую под запятой. Так единицы стоят под единицами, десятые — под десятыми. Справа можно дописать нули: значение числа не изменится.',
                    ('Складывай' if isinstance(op,ast.Add) else 'Вычитай')+' справа налево по разрядам. '+('Если получилось больше девяти, перенеси десяток в следующий разряд.' if isinstance(op,ast.Add) else 'Если верхняя цифра меньше нижней, займи единицу в соседнем разряде слева.'),
                    'В результате поставь запятую под запятыми исходных чисел.']
        if isinstance(op,ast.Mult):
            places=sum(len(str(n.value).split('.')[1]) if '.' in str(n.value) else 0 for n in (node.left,node.right))
            return ['Умножь числа как целые, временно не обращая внимания на запятые.',f'В двух множителях вместе {places} {sign_count(places)} после запятой. Отдели столько же знаков справа в произведении: так ты вернёшь масштаб, который убрал вместе с запятыми.']
        if isinstance(op,ast.Div):
            places=len(str(node.right.value).split('.')[1]) if '.' in str(node.right.value) else 0
            if places==0:return ['Делитель уже целый, поэтому запятые переносить не нужно. Раздели число столбиком.','Когда дойдёшь до запятой в делимом, поставь запятую в ответе и продолжай деление.']
            return [f'Сделай делитель ${render(node.right)}$ целым: перенеси его запятую вправо на {places} {sign_count(places)}.',
                    f'В делимом ${render(node.left)}$ перенеси запятую вправо на столько же знаков. При необходимости допиши нули. Оба числа увеличиваются одинаково, поэтому частное не меняется.',
                    'Выполни деление полученных чисел столбиком. Проверь себя обратным умножением.']
    has_fractions=any(call(n,'F') or call(n,'M') for n in ast.walk(node))
    if decimal and not has_fractions:
        if isinstance(op,(ast.Add,ast.Sub)):
            return ['Возьми результаты предыдущих действий. Запиши их запятую под запятой: складывать или вычитать нужно одинаковые разряды.',
                    ('Сложи' if isinstance(op,ast.Add) else 'Вычти')+' справа налево, запятую поставь под запятыми.']
        if isinstance(op,ast.Mult):return ['Возьми результаты предыдущих действий. Умножь их как целые, затем отдели справа столько знаков, сколько было после запятой в обоих множителях вместе. Это возвращает исходный масштаб чисел.']
        if isinstance(op,ast.Div):return ['Возьми результаты предыдущих действий. Если делитель дробный, перенеси запятую в обоих числах одинаково, чтобы делитель стал целым: частное от этого не меняется. Затем выполни деление.']
    if isinstance(op,(ast.Add,ast.Sub)):
        return ['Возьми результаты предыдущих действий. Если это дроби с разными знаменателями, найди общий знаменатель и домножь числитель и знаменатель каждой дроби на соответствующий множитель.',
                ('Сложи' if isinstance(op,ast.Add) else 'Вычти')+' числители, общий знаменатель оставь.']
    if isinstance(op,ast.Div):return ['Возьми результаты предыдущих действий. Если делишь на дробь, первую дробь оставь, вторую переверни и замени деление умножением. Затем перемножь числители и знаменатели отдельно.']
    if isinstance(op,ast.Mult):return ['Возьми результаты предыдущих действий. Целое число можно записать дробью со знаменателем один. Перемножь числители между собой, а знаменатели — между собой.']
    return ['Выполни это действие, соблюдая порядок действий.']


def plan(node):
    steps=[]
    def visit(current):
        if call(current,'M'):
            steps.extend(mixed_steps(current))
        elif isinstance(current,ast.BinOp):
            # Keyboard a/b is a fraction literal, not a separate division exercise.
            if fraction(current):return
            visit(current.left);visit(current.right)
            instructions=operation_steps(current)
            steps.append(instructions[0] if current is node and not steps else 'Действие $'+render(current)+'$.\n'+instructions[0])
            steps.extend(instructions[1:])
    visit(node)
    if steps:
        if any(call(n,'F') or call(n,'M') for n in ast.walk(node)):
            steps.append('Сократи результат, если возможно, и проверь, в какой форме нужен ответ.')
        else:steps.append('Проверь вычисления и положение запятой.')
    return steps


def formulas(statement):
    return re.findall(r'\$([^$]+)\$',canonical(statement))


def format_steps(steps):return '\n\n'.join(f'{i}. {text}' for i,text in enumerate(steps,1))


def first_error(solution):
    """Compare explicit equalities; separate lines can contain independent intermediate calculations."""
    verified=0
    for raw in solution.splitlines():
        previous=None
        parts=raw.strip().strip('$').split('=')
        for index,part in enumerate(parts):
            part=part.strip().strip('$')
            if not part:continue
            try:
                node=read_expression(part);value=evaluate(node)
            except (ValueError,ZeroDivisionError,OverflowError,RecursionError):
                previous=None
                continue
            if previous is not None:
                left,left_value,left_text=previous
                if left_value!=value:return (left,node,left_text,part),verified
                verified+=1
            previous=(node,value,part)
    return None,verified


def local_error(left,right):
    if isinstance(left,ast.BinOp) and isinstance(right,ast.BinOp) and type(left.op)==type(right.op):
        same_left=ast.dump(left.left)==ast.dump(right.left)
        same_right=ast.dump(left.right)==ast.dump(right.right)
        if same_left and not same_right:
            try:
                if evaluate(left.right)!=evaluate(right.right):return local_error(left.right,right.right)
            except (ValueError,ZeroDivisionError,OverflowError,RecursionError):pass
        if same_right and not same_left:
            try:
                if evaluate(left.left)!=evaluate(right.left):return local_error(left.left,right.left)
            except (ValueError,ZeroDivisionError,OverflowError,RecursionError):pass
    return left,right


def error_reason(left,right):
    if not isinstance(left,ast.BinOp):return 'Значения слева и справа различаются.'
    a,b=fraction(left.left),fraction(left.right);result=fraction(right)
    if a and b and result and isinstance(left.op,(ast.Add,ast.Sub)):
        if a[1]!=b[1] and result[1]==(a[1]+b[1] if isinstance(left.op,ast.Add) else a[1]-b[1]):
            return 'Ты выполнил действие и со знаменателями. При сложении и вычитании дробей так делать нельзя: сначала нужен общий знаменатель.'
        if a[1]==b[1] and result[1]!=a[1]:
            return 'Знаменатели слева одинаковые. На этом шаге действие выполняй только с числителями, а знаменатель сохрани. Сокращать можно, только разделив и числитель, и знаменатель на одно число.'
    if a and b and isinstance(left.op,ast.Div):return 'Проверь деление: переворачивать нужно только вторую дробь, затем выполнять умножение.'
    if a and b and isinstance(left.op,ast.Mult):return 'Проверь умножение: числители перемножаются между собой, знаменатели — между собой.'
    return 'В этом переходе значения слева и справа различаются. Пересчитай указанное действие.'


def next_action(card, solution, focus, level):
    error,verified=first_error(solution)
    if error:
        left,right,left_text,right_text=error
        local_left,local_right=local_error(left,right)
        detail=('\n\nОшибка в действии $'+render(local_left)+'$: '+error_reason(local_left,local_right)) if local_left is not left else '\n\n'+error_reason(left,right)
        prefix=('Предыдущие переходы верны.\n\n' if verified else '')+'Ошибка в переходе:\n\n$'+canonical(left_text)+' = '+canonical(right_text)+'$'+detail
        left=local_left
        steps=plan(left)
        if not steps:
            if call(left,'M'):steps=mixed_steps(left)
            elif fraction(left):
                a,b=fraction(left)
                steps=[f'Если выделяешь целую часть, раздели {a} на {b} с остатком. Целое частное запиши перед дробью, остаток — в числитель; знаменатель {b} оставь. Если сокращаешь дробь, дели числитель и знаменатель на одно и то же число.']
        return prefix+ ('\n\nКак исправить:\n\n'+format_steps(steps) if steps else '\n\nВернись к левой части этого равенства и проверь вычисление.')
    # A correct prefix is not proof that the whole problem is solved. Continue from its last expression.
    if verified:
        last=solution.strip().splitlines()[-1].split('=')[-1].strip().strip('$')
        try:steps=plan(read_expression(last))
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):steps=[]
        if steps:return 'В проверенных переходах ошибки нет. Продолжи так:\n\n'+format_steps(steps)
        return 'В проверенных переходах ошибки нет. Сверь результат с полем ответа и проверь, выполнено ли требование к форме записи.'
    contextual=context_steps(card,focus)
    if contextual:return format_steps(contextual)
    for formula in formulas(card['statement']):
        try:
            node=read_expression(formula);evaluate(node)
            if focus=='1.3.5.s1' and isinstance(node,ast.Constant):
                places=len(str(node.value).split('.')[1]) if '.' in str(node.value) else 0
                return format_steps([f'Посчитай цифры после запятой. Здесь их {places}, поэтому в знаменателе будет {10**places}: так записываются эти десятичные доли.',
                                     'В числитель запиши число без запятой. Знак числа сохрани.',
                                     'Сократи дробь, если можно: раздели числитель и знаменатель на общий делитель.'])
            if focus=='1.3.5.s2' and fraction(node):
                a,b=fraction(node)
                return format_steps([f'Раздели числитель {a} на знаменатель {b}: черта дроби означает деление.',
                                     'Дели столбиком. Если целая часть закончилась, поставь запятую в частном и допиши ноль к остатку.',
                                     'Продолжай деление до нулевого остатка. Каждый следующий ноль помогает найти следующую цифру после запятой.'])
            steps=plan(node)
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):continue
        if steps:return ('Пока не могу проверить записанный ход решения. Вот порядок действий:\n\n' if solution.strip() else 'Действуй по шагам:\n\n')+format_steps(steps)
        if focus=='fraction_reduction' and fraction(node):
            a,b=fraction(node)
            return format_steps([f'Найди общий делитель чисел {a} и {b}: на него оба числа должны делиться без остатка.',
                                 'Раздели на него и числитель, и знаменатель. Это обратное действие к умножению обоих чисел, поэтому значение дроби сохранится.',
                                 'Если общий делитель больше единицы ещё остался, сократи снова.'])
        if focus in ('mixed_conversion','proper_improper') and fraction(node):
            a,b=fraction(node)
            if focus=='proper_improper':return format_steps([f'Сравни числитель {a} со знаменателем {b}.', 'Если числитель меньше, дробь правильная: долей не хватает на целое. Если числитель равен знаменателю или больше, дробь неправильная: получается целое или больше целого.'])
            return format_steps([f'Раздели числитель {a} на знаменатель {b} с остатком.','Частное покажет, сколько целых получилось, а остаток — сколько долей осталось. Запиши частное перед дробью, остаток — в числитель.',f'Знаменатель {b} оставь. Проверь: дробная часть должна быть правильной и несократимой.'])
    return None
