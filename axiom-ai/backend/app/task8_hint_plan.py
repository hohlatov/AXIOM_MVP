"""Task-specific teaching plans. Keep the final operation for the student."""
import ast
import re
from decimal import Decimal
from math import isqrt
from .power_root_math import parse,first_task_error
from .student_language import student_language


def tex(node):
    if isinstance(node,ast.Constant):return (format(Decimal(str(node.value)),'f') if isinstance(node.value,float) else str(node.value)).replace('.',',')
    if isinstance(node,ast.Name):return node.id
    if isinstance(node,ast.UnaryOp):return ('-' if isinstance(node.op,ast.USub) else '')+tex(node.operand)
    if isinstance(node,ast.Call):
        if node.func.id=='S':return r'\sqrt{'+tex(node.args[0])+'}'
        if node.func.id=='F':return r'\frac{'+tex(node.args[0])+'}{'+tex(node.args[1])+'}'
    if isinstance(node,ast.BinOp):
        a,b=tex(node.left),tex(node.right)
        if isinstance(node.op,ast.Pow):return '('+a+')^{'+b+'}'
        if isinstance(node.op,ast.Div):return r'\frac{'+a+'}{'+b+'}'
        op={ast.Mult:r' \times ',ast.Add:'+',ast.Sub:'-'}[type(node.op)]
        return '('+a+op+b+')'
    return ''


def formula(text):return '$'+text+'$'
def roots(node):return [n for n in ast.walk(node) if isinstance(n,ast.Call) and n.func.id=='S']
def powers(node):return [n for n in ast.walk(node) if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow)]
def num(node):
    try:return parse(ast.unparse(node))[0]
    except (ValueError,TypeError):return None


def expressions(card):
    return [v for v in re.findall(r'\$([^$]+)\$',card['statement']) if not re.fullmatch(r'\s*[<>=]\s*',v)]


def plan(card,solution=''):
    sid=card['skill_id'];parts=expressions(card);f=parts[0] if parts else card['statement']
    tree=None
    try:tree=parse(f.split('=')[0])[1]
    except (ValueError,TypeError):pass
    ps=powers(tree) if tree else [];rs=roots(tree) if tree else []
    show=formula(f)
    steps=[]
    # A verified error may be a later arithmetic step rather than the main skill.
    error=first_task_error(card,solution)
    if error:
        try:
            left=parse(error[0])[1]
            f=error[0];tree=left;ps=powers(tree);rs=roots(tree);show=formula(f)
            if isinstance(left,ast.BinOp) and isinstance(left.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)) and not roots(left) and not powers(left):
                action={ast.Add:'сложи',ast.Sub:'вычти',ast.Mult:'перемножь',ast.Div:'раздели'}[type(left.op)]
                steps=[f'Заново {action} числа в {formula(error[0])}. Остальные верные шаги менять не нужно.','Исправь этот результат и продолжи с него.']
        except (ValueError,TypeError):pass
    if not steps and sid in ('1.5.1.s1','1.5.1.s3') and ps:
        p=ps[0];a=tex(p.left);n=num(p.right)
        if n is not None and n.is_Integer and 1<=n<=8 and not powers(p.left) and not roots(p.left) and not isinstance(p.left,ast.BinOp):
            factor='('+a+')' if a.startswith('-') else a
            steps=[f'В {formula(tex(p))} показатель {n} означает: нужно перемножить {n} одинаковых чисел {formula(a)}.',
                   'Запиши '+formula(r' \times '.join([factor]*int(n)))+'. Умножай по порядку, а не умножай число на показатель.']
            if a.startswith('-'):steps.insert(1,'Сначала проверь знак: чётное число минусов даст плюс, нечётное — минус.')
        else:steps=[f'Сначала выполни действия внутри скобок в {show}.','Потом возведи полученное число в степень: показатель говорит, сколько одинаковых чисел перемножить.']
    elif not steps and sid=='1.5.1.s2':
        if ps and '=' in f:steps=[f'В равенстве {show} запиши правую часть как произведение чисел, стоящих слева в основании степени.','Посчитай эти одинаковые множители: их количество и есть неизвестный показатель.']
        elif ps:steps=[f'Посмотри на {show}: число в скобках — основание, маленькое число сверху — показатель.','Минус внутри скобок участвует в умножении. Чётное число таких минусов даёт плюс, нечётное — минус.']
        else:steps=[f'В произведении {show} найди повторяющееся число и посчитай, сколько раз оно записано.','Запиши повторяющееся число, а количество множителей — маленьким числом справа сверху. Если просят вычислить, затем перемножь числа.']
    elif not steps and sid in ('1.5.2.s1','1.5.2.s2','1.5.2.s3'):
        if sid=='1.5.2.s3' and ps:
            p=ps[0]
            if isinstance(p.left,ast.BinOp) and isinstance(p.left.op,ast.Pow):
                steps=[f'В {show} внутренняя степень повторяется {formula(tex(p.right))} раз.',f'Число {formula(tex(p.left.left))} оставь. Показатели {formula(tex(p.left.right))} и {formula(tex(p.right))} перемножь и запиши сверху.']
            else:steps=[f'В {show} возведи в наружную степень каждый множитель внутри скобок.','У числа вычисли степень, а у буквы перемножь внутренний и наружный показатели.']
        elif len(ps)>=2:
            pairs=[(a,b) for i,a in enumerate(ps) for b in ps[i+1:] if ast.dump(a.left)==ast.dump(b.left)]
            if not pairs:
                pairs=[(ps[0],ps[1])]
            a,b=pairs[0];op='сложи' if sid.endswith('s1') else 'вычти второй из первого'
            why='при умножении одинаковые множители объединяются' if sid.endswith('s1') else 'при делении одинаковые множители сокращаются'
            steps=[f'В {show} проверь одинаковые основания: {formula(tex(a.left))} и {formula(tex(b.left))}.',f'Основание оставь. Показатели {formula(tex(a.right))} и {formula(tex(b.right))} {op}: {why}.']
            if len(pairs)>1:steps.append('Повтори это отдельно для каждой другой буквы: объединять показатели можно только у одинаковых оснований.')
    elif not steps and sid=='1.5.2.s4':
        steps=[f'В {show} посмотри, что стоит в скобках под степенью.','Возведи в эту степень каждый множитель. Если внутри дробь — отдельно числитель и знаменатель.','Сократи одинаковые множители сверху и снизу, затем выполни оставшиеся действия.']
    elif not steps and sid in ('1.5.3.s1','1.5.3.s2','1.5.3.s3'):
        negative=[p for p in ps if num(p.right) is not None and num(p.right)<0]
        if negative:
            p=negative[0]
            steps=[f'В {formula(tex(p))} отрицательный показатель не означает минус перед числом.',f'Степень с основанием {formula(tex(p.left))} перенеси через дробную черту и поменяй минус показателя на плюс: множитель сверху уходит вниз, снизу — вверх. Если сверху ничего не осталось, поставь единицу.']
            if sid=='1.5.3.s3' and num(p.left) is not None and num(p.left).is_Rational and not num(p.left).is_Integer:steps.append('Если основание — десятичная дробь, сначала запиши её обычной дробью. При переносе можно перевернуть эту дробь и оставить положительную степень.')
        elif any(num(p.right)==0 for p in ps):steps=[f'В {show} показатель равен нулю. Запиши деление двух одинаковых ненулевых степеней с этим основанием.','Сократи одинаковые множители сверху и снизу. Подумай, какое число останется после сокращения.']
        else:steps=[f'В {show} найди степень в знаменателе.','При переносе степени из знаменателя наверх показатель меняет знак на противоположный. Другие множители оставь на своих местах.']
    elif not steps and sid in ('1.5.1.s4','1.5.3.s4','1.6.1.s3'):
        vals=parts[:2] if len(parts)>1 else parts
        pair=' и '.join(formula(x) for x in vals)
        if sid=='1.6.1.s3':steps=[f'Для сравнения {pair} возведи каждое выражение в квадрат. Оба неотрицательны, поэтому порядок сохранится.','Если перед корнем есть число, тоже возведи его в квадрат. Сравни полученные числа и поставь тот же знак между исходными выражениями.']
        elif sid=='1.5.3.s4':steps=[f'В выражениях {pair} замени отрицательные степени дробями: единица сверху, та же степень с положительным показателем снизу.','Вычисли знаменатели. У положительных дробей с единицей сверху больше та, у которой знаменатель меньше.']
        else:steps=[f'Вычисли степени {pair} по отдельности: показатель говорит, сколько одинаковых чисел перемножить.','Сравни результаты. Если числа большие, попробуй сначала записать основания через одно и то же число.']
    elif not steps and sid=='1.5.4.s1' and ps:steps=[f'В записи {show} посмотри на число перед степенью десятки.','Перенеси в этом числе запятую, чтобы перед ней осталась одна ненулевая цифра. При переносе вправо уменьши показатель десятки на число сдвигов, при переносе влево — увеличь. Так значение записи сохранится.']
    elif not steps and sid=='1.5.4.s1':steps=[f'В числе {show} перенеси запятую так, чтобы перед ней осталась одна ненулевая цифра.','Посчитай сдвиги запятой. Перенос влево даёт положительный показатель у десятки, вправо — отрицательный. Так степень десяти возвращает исходный размер числа.']
    elif not steps and sid=='1.5.4.s2' and 'во сколько раз' in card['statement'].lower():
        steps=['Чтобы узнать, во сколько раз первое число больше второго, раздели '+show+' на '+formula(parts[1])+'.','Одинаковые числа перед десятками сократи. Из показателя десятки в числителе вычти показатель в знаменателе, затем вычисли оставшуюся степень.']
    elif not steps and sid=='1.5.4.s2':
        ten=next((p for p in ps if num(p.left)==10),None)
        if ten is not None:
            e=num(ten.right);direction='вправо' if e is not None and e>0 else 'влево'
            steps=[f'В {show} степень десятки — {formula(tex(ten))}.',f'Перенеси запятую в числе перед десяткой {direction} на {abs(e)} разрядов. Если цифры закончились, допиши нули.']
        else:steps=[f'В {show} раздели большее число на меньшее.','Одинаковые множители сократи. При делении степеней десятки вычти показатели.']
    elif not steps and sid=='1.5.4.s3':steps=[f'В {show} сначала посмотри на знак действия.','При умножении или делении отдельно выполни действие с числами перед десятками, а показатели сложи или вычти. При сложении или вычитании сначала сделай степени десятки одинаковыми.','Проверь число перед десяткой: оно должно быть от одного включительно до десяти, не включая десять. Если сдвигаешь в нём запятую, поправь показатель, чтобы значение не изменилось.']
    elif not steps and sid=='1.6.1.s1' and rs:
        r=rs[0];v=tex(r.args[0])
        if isinstance(r.args[0],ast.BinOp):steps=[f'В {formula(tex(r))} сначала посмотри на действие под корнем.','Если там произведение положительных чисел, найди корень из каждого множителя отдельно, затем перемножь результаты.']
        elif re.fullmatch(r'\d+,\d+',v) and len(v.split(',')[1])%2==0:
            digits=len(v.split(',')[1]);integer=int(v.replace(',','')); digit_word='цифры' if digits in (2,4) else 'цифр'; place_word='знак' if digits//2==1 else 'знака' if 2<=digits//2<=4 else 'знаков'
            steps=[f'В {formula(v)} после запятой {digits} {digit_word}. Сначала найди целое число, которое при умножении само на себя даёт {formula(str(integer))}.',
                   f'Потом поставь в найденном числе запятую: после неё должно быть {digits//2} {place_word}. При умножении числа на себя количество знаков удваивается, а при извлечении корня — уменьшается вдвое. Если цифр не хватает, допиши нули слева.']
        else:steps=[f'В {formula(tex(r))} нужно найти неотрицательное число, которое при умножении само на себя даёт {formula(v)}.',f'Подбери число и проверь: умножь его на себя и сравни с {formula(v)}.'+(' Для десятичной дроби учитывай запятую в произведении.' if num(r.args[0]) is not None and not num(r.args[0]).is_Integer else '')]
    elif not steps and sid=='1.6.1.s4':
        if '=' in f:
            left,right=f.split('=',1)
            if rs:steps=[f'В равенстве {show} возведи обе части в квадрат: это уберёт корень слева.',f'Справа запиши {formula("("+right+")^2")} и вычисли. Проверь число подстановкой в исходное равенство.']
            else:steps=[f'В {show} ищи неотрицательное число, которое при умножении само на себя даёт правую часть.','Проверь найденное число умножением на себя.']
        else:steps=[f'В {show} сначала вычисли выражение внутри скобок.','Корень из квадрата возвращает расстояние числа от нуля: если внутри получилось отрицательное число, в результате минус не остаётся.']
    elif not steps and sid=='1.6.1.s2':
        rad=tex(rs[0].args[0]) if rs else f
        steps=[f'Для {show} сравнивай {formula(rad)} с квадратами целых чисел: '+formula(r'1^2,\ 2^2,\ 3^2,\ \ldots')+'.',f'Найди два соседних числа: квадрат первого меньше {formula(rad)}, а квадрат следующего больше. Тогда корень лежит между этими числами.']
    elif not steps and sid=='1.6.2.s1' and rs:
        r=rs[0]
        if isinstance(r.args[0],ast.BinOp) and isinstance(r.args[0].op,ast.Mult):steps=[f'Под корнем в {show} стоят множители {formula(tex(r.args[0].left))} и {formula(tex(r.args[0].right))}.','Найди корень из каждого отдельно и перемножь результаты: корень из произведения неотрицательных чисел можно так разделить.']
        else:steps=[f'В {show} умножь числа под корнями и запиши произведение под одним корнем.','Проверь, не получилось ли под корнем число из таблицы квадратов.']
    elif not steps and sid=='1.6.2.s2':steps=[f'В {show} найди корень отдельно из числа сверху и числа снизу.','Первый результат запиши в числителе, второй — в знаменателе. Если оба делятся на одно число, сократи дробь.']
    elif not steps and sid in ('1.6.2.s4','1.6.3.s1','1.6.3.s2'):
        if sid=='1.6.3.s2' and rs and all(tex(r.args[0])==tex(rs[0].args[0]) for r in rs):
            steps=[f'В {show} под корнями одно и то же число: {formula(tex(rs[0].args[0]))}.','Сложи или вычти только числа перед корнями. Одинаковый корень оставь; если перед ним нет числа, это один такой корень.']
        else:
            decompositions=[]
            for r in rs[:3]:
                value=num(r.args[0])
                if value is not None and value.is_Integer and 0<value<=10**8:
                    k=next((k for k in range(isqrt(int(value)),1,-1) if int(value)%(k*k)==0),None)
                    if k:decompositions.append(formula(tex(r.args[0]))+' как '+formula(str(k*k)+r' \times '+str(int(value)//(k*k))))
            steps=[('Разложи '+ '; '.join(decompositions)+'. Первый множитель — квадрат целого числа.') if decompositions else f'В {show} ищи под каждым корнем множитель, который есть в таблице квадратов.',
                   'Из квадратного множителя извлеки корень и вынеси перед знаком корня. Остальной множитель оставь внутри.']
            if sid in ('1.6.3.s1','1.6.3.s2'):steps.append('После этого объедини только одинаковые корни: сложи или вычти числа перед ними.')
    elif not steps and sid=='1.6.2.s3':
        r=rs[0] if rs else None
        steps=[f'В {show} возведи число перед корнем в квадрат.',('Умножь этот квадрат на '+formula(tex(r.args[0])) if r else 'Умножь этот квадрат на число под корнем')+' и запиши произведение под одним корнем. Квадрат нужен, чтобы после извлечения корня получить прежний множитель.']
        if '-' in f:steps.append('Если перед множителем стоит минус, оставь его снаружи: квадратный корень сам по себе неотрицательный.')
    elif not steps and sid=='1.6.3.s3':
        den=next((n.args[1] for n in ast.walk(tree) if isinstance(n,ast.Call) and n.func.id=='F'),None) if tree else None
        den_roots=roots(den) if den else rs
        root=tex(den_roots[0]) if den_roots else r'\sqrt{a}'
        steps=[f'В {show} умножь и числитель, и знаменатель на {formula(root)}. Одинаковый множитель сверху и снизу можно сократить обратно — дробь не меняется.',f'В знаменателе два одинаковых корня {formula(root)} при умножении дадут число под корнем.','Упрости числитель и сократи дробь, если можно.']
    elif not steps and sid=='1.6.3.s4' and tree and isinstance(tree,ast.BinOp) and isinstance(tree.op,ast.Mult) and isinstance(tree.left,ast.BinOp) and isinstance(tree.right,ast.BinOp) and {type(tree.left.op),type(tree.right.op)}=={ast.Add,ast.Sub} and ast.dump(tree.left.left)==ast.dump(tree.right.left) and ast.dump(tree.left.right)==ast.dump(tree.right.right):
        a,b=tex(tree.left.left),tex(tree.left.right)
        steps=[f'В {show} перемножаются сумма и разность одних и тех же выражений.',f'Возведи {formula(a)} в квадрат и вычти квадрат {formula(b)}. При раскрытии скобок два одинаковых смешанных слагаемых сократятся.']
    elif not steps and sid=='1.6.3.s4' and any(isinstance(p.left,ast.BinOp) and isinstance(p.left.op,(ast.Add,ast.Sub)) and any(num(r) is not None and num(r).is_Rational is False for r in roots(p.left)) for p in ps):
        p=next(p for p in ps if isinstance(p.left,ast.BinOp) and isinstance(p.left.op,(ast.Add,ast.Sub)))
        a,b=tex(p.left.left),tex(p.left.right)
        steps=[f'В {formula(tex(p))} нельзя возводить в квадрат только отдельные слагаемые.',f'Запиши квадрат {formula(a)}, затем удвоенное произведение {formula(a)} и {formula(b)}, затем квадрат {formula(b)}. Перед средним слагаемым оставь знак из скобок.', 'После раскрытия скобок объедини одинаковые корни. Числовые действия выполни отдельно.']
    elif not steps and sid=='1.6.3.s4':
        pieces=[formula(tex(n)) for n in [*rs[:2],*ps[:2]]]
        steps=[f'В {show} сначала вычисли корни и степени: '+', '.join(pieces)+'. Внутри степени сначала выполни действия в скобках.']
        if any(isinstance(p.left,ast.BinOp) and isinstance(p.left.op,ast.Mult) and roots(p.left) for p in ps):
            steps.append('В квадрат возведено произведение числа и корня. Возведи в квадрат оба множителя: число перед корнем и сам корень.')
        if tree and isinstance(tree,ast.BinOp) and isinstance(tree.op,(ast.Add,ast.Sub)) and not any(isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div) for n in ast.walk(tree)):
            steps.append('Подставь найденные значения и выполни оставшееся '+('сложение.' if isinstance(tree.op,ast.Add) else 'вычитание.'))
        else:steps.append('Подставь найденные значения. Затем выполни умножение и деление, после них — сложение и вычитание слева направо.')
    if not steps:
        # Unsupported symbolic exponents remain anchored to the actual expression.
        from .power_root_hints import STEPS
        steps=[f'Посмотри на выражение {show}.',*STEPS.get(sid,['Разбери его на отдельные действия.'])]
    if sid in ('1.6.2.s4','1.6.3.s1','1.6.3.s2') and re.search(r'[a-z]\^',f):
        steps.append('Корень из квадрата буквы должен быть без минуса. Посмотри на условие о знаке буквы: если она отрицательна, при вынесении нужен знак минус перед ней.')
    prefix=''
    if error:prefix='Ошибка в переходе:\n\n'+formula(error[0]+' = '+error[1])+'\n\n'
    return student_language(prefix+'\n\n'.join(f'{i}. {v}' for i,v in enumerate(steps[:4],1)))
