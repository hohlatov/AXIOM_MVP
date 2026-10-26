"""Bounded AST math for roots and integer powers; never eval or sympify input."""
import ast
import re
import sympy as s


def normalize(text,depth=0):
    if depth>10 or len(text)>600:raise ValueError('Слишком длинная запись.')
    text=str(text).strip().strip('$').replace('−','-').replace('²','^2').replace('³','^3').replace('{,}','.').replace(',','.')
    text=re.sub(r'\\{2,}',lambda _: '\\',text)
    text=re.sub(r'\\(?:left|right|,|;|!)','',text)
    text=re.sub(r'\\(?:cdot|times)', '*',text);text=re.sub(r'\\div','/',text)
    text=text.replace('×','*').replace('·','*').replace('÷','/').replace(':','/')
    text=re.sub(r'√\s*(\d+)',r'S(\1)',text).replace('√(','S(').replace('sqrt(','S(')
    def group(pos):
        while pos<len(text) and text[pos].isspace():pos+=1
        if pos>=len(text):raise ValueError('Неполная формула.')
        if text[pos]=='{':
            level=1
            for end in range(pos+1,len(text)):
                level+=(text[end]=='{')-(text[end]=='}')
                if level==0:return normalize(text[pos+1:end],depth+1),end+1
            raise ValueError('Незакрытая скобка.')
        if text[pos].isdigit() or text[pos].isalpha():return text[pos],pos+1
        if text[pos]=='\\':return command(pos)
        raise ValueError('Неподдерживаемая формула.')
    def command(pos):
        m=re.match(r'\\(dfrac|frac|sqrt)',text[pos:])
        if not m:raise ValueError('Неизвестная команда.')
        a,end=group(pos+len(m[0]))
        if m[1]=='sqrt':return 'S('+a+')',end
        b,end=group(end);return 'F('+a+','+b+')',end
    out='';pos=0
    while pos<len(text):
        if text[pos]=='\\':v,pos=command(pos);out+=v
        elif text[pos]=='{':v,pos=group(pos);out+='('+v+')'
        else:out+=text[pos];pos+=1
    if re.search(r'\d\s+\d',out):raise ValueError('Неоднозначный пробел.')
    out=out.replace('^','**')
    tokens=re.findall(r'\d+(?:\.\d+)?|\*\*|[A-Za-z]|[()+*/,.\-]',out)
    if ''.join(tokens)!=re.sub(r'\s+','',out):raise ValueError('Неподдерживаемая запись.')
    result=[]
    for token in tokens:
        prev=result[-1] if result else ''
        left=bool(prev and (prev[-1].isalnum() or prev==')'))
        right=token[0].isalnum() or token=='('
        if left and right and not(prev in ('S','F','A') and token=='('):result.append('*')
        result.append(token)
    return ''.join(result)


def parse(text):
    try:tree=ast.parse(normalize(text),mode='eval').body
    except (SyntaxError,RecursionError) as exc:raise ValueError('Проверь запись выражения.') from exc
    if sum(1 for _ in ast.walk(tree))>100:raise ValueError('Слишком длинная формула.')
    symbols=set()
    def read(n,depth=0):
        if depth>20:raise ValueError('Слишком много скобок.')
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            if len(str(n.value))>16:raise ValueError('Слишком большое число.')
            return s.Rational(str(n.value))
        if isinstance(n,ast.Name) and re.fullmatch('[a-z]',n.id):
            symbols.add(n.id)
            if len(symbols)>4:raise ValueError('Слишком много переменных.')
            return s.Symbol(n.id,real=True)
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            value=read(n.operand,depth+1);return -value if isinstance(n.op,ast.USub) else value
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            if n.func.id=='S' and len(n.args)==1:
                value=read(n.args[0],depth+1)
                if value.is_Rational and max(abs(value.p),value.q)>10**10:raise ValueError('Слишком большое число под корнем.')
                if value.is_negative:raise ValueError('Корень из отрицательного числа.')
                return s.sqrt(value)
            if n.func.id=='F' and len(n.args)==2:
                a,b=[read(x,depth+1) for x in n.args]
                if b==0:raise ValueError('Деление на ноль.')
                return a/b
        if isinstance(n,ast.BinOp):
            a,b=read(n.left,depth+1),read(n.right,depth+1)
            if isinstance(n.op,ast.Add):value=a+b
            elif isinstance(n.op,ast.Sub):value=a-b
            elif isinstance(n.op,ast.Mult):
                if (a.free_symbols or b.free_symbols) and (a.is_Add or b.is_Add):raise ValueError('Слишком сложное буквенное произведение.')
                value=a*b
            elif isinstance(n.op,ast.Div):
                if b==0:raise ValueError('Деление на ноль.')
                value=a/b
            elif isinstance(n.op,ast.Pow):
                if not b.is_Integer or abs(b)>32 or (a==0 and b<=0):raise ValueError('Неподдерживаемая степень.')
                if a.free_symbols and a.is_Add:raise ValueError('Слишком сложная буквенная степень.')
                value=a**b
            else:raise ValueError('Неподдерживаемое действие.')
            if s.count_ops(value)>100 or any(abs(v.p).bit_length()>4096 or v.q.bit_length()>4096 for v in value.atoms(s.Rational)):
                raise ValueError('Слишком сложное выражение.')
            return value
        raise ValueError('Неподдерживаемая запись.')
    return read(tree),tree


def equivalent(a,b):return s.cancel(a-b)==0 or s.simplify(a-b)==0


def has_radical_denominator(node):
    denominator=node.args[1] if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='F' and len(node.args)==2 else node.right if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div) else None
    return denominator is not None and any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='S' for n in ast.walk(denominator))


def check(card,answer,solution=''):
    if card.get('answer_kind')=='power_parts':
        parts=answer.strip().strip('$').split(';')
        correct=False
        if len(parts)==2:
            try:correct=equivalent(parse(parts[0])[0],parse(card['power_base'])[0]) and equivalent(parse(parts[1])[0],parse(str(card['power_exponent']))[0])
            except (ValueError,TypeError,OverflowError,RecursionError):pass
        return {'assessment':'correct' if correct else 'incorrect','correct':bool(correct),'verdict':'Верно!' if correct else 'Запиши сначала число, затем степень через точку с запятой. Вычислять значение не нужно.'}
    if card.get('answer_kind')=='comparison':
        normalized=answer.strip().strip('$').replace(r'\lt','<').replace(r'\gt','>')
        normalized={'меньше':'<','больше':'>','равно':'='}.get(normalized.lower(),normalized)
        correct=normalized==card['answer']
        if not correct and re.search('[<>=]',normalized):
            parts=re.split('([<>=])',normalized)
            if len(parts)==3 and parts[1]==card['answer']:
                try:correct=equivalent(parse(parts[0])[0],parse(card['comparison_left'])[0]) and equivalent(parse(parts[2])[0],parse(card['comparison_right'])[0])
                except ValueError:pass
        return {'assessment':'correct' if correct else 'incorrect','correct':bool(correct)}
    if card.get('answer_kind')=='integer_interval':
        text=answer.strip().strip('$').lower().replace('между','').replace('и','').replace(r'\;', ';')
        correct=bool(re.fullmatch(r'\s*\d+\s*[,; ]+\s*\d+\s*',text)) and list(map(int,re.findall(r'\d+',text)))==card['interval']
        return {'assessment':'correct' if correct else 'incorrect','correct':correct}
    try:expected,_=parse(card['answer'])
    except (ValueError,TypeError,OverflowError,RecursionError):return None
    try:value,tree=parse(answer)
    except (ValueError,TypeError,OverflowError,RecursionError):return {'assessment':'incorrect','correct':False,'verdict':'Проверь запись ответа.'}
    equal=equivalent(value,expected)
    if not equal:return {'assessment':'incorrect','correct':False}
    form=card.get('required_form','')
    text=card['statement'].lower()
    powers=any(isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow) for n in ast.walk(tree))
    roots=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='S']
    hint=None
    if form=='standard' or 'стандартном виде' in text:
        ten_powers=[n for n in ast.walk(tree) if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow) and isinstance(n.left,ast.Constant) and n.left.value==10]
        normalized=False
        if len(ten_powers)==1 and isinstance(tree,ast.BinOp) and isinstance(tree.op,(ast.Mult,ast.Pow)):
            try:
                power=parse(ast.unparse(ten_powers[0]))[0];coefficient=value/power
                normalized=bool(coefficient.is_number and 1<=abs(coefficient)<10)
            except ValueError:pass
        if not normalized:hint='Значение верное. Запиши число как множитель от одного включительно до десяти, умноженный на степень десяти.'
    elif form=='no_negative_power' and any(isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow) and isinstance(n.right,ast.UnaryOp) and isinstance(n.right.op,ast.USub) for n in ast.walk(tree)):
        hint='Значение верное. Убери отрицательный показатель: перенеси степень в знаменатель и сделай показатель положительным.'
    elif form=='rationalized' and any(has_radical_denominator(n) for n in ast.walk(tree)):
        hint='Значение верное, но в знаменателе остался корень. Умножь числитель и знаменатель на этот корень.'
    elif (form=='power' or 'в виде степени' in text) and not(isinstance(tree,ast.BinOp) and isinstance(tree.op,ast.Pow)):hint='Значение верное. Запиши ответ в виде степени: основание и показатель.'
    elif (form=='radical_in' or 'внесите множитель' in text) and not(isinstance(tree,ast.Call) and isinstance(tree.func,ast.Name) and tree.func.id=='S'):
        hint='Значение верное. Запиши число под одним знаком корня: множитель снаружи нужно внести под корень.'
    elif (form=='radical_out' or 'вынесите' in text or 'упростите' in text) and roots:
        for root in roots:
            try:rad,_=parse(ast.unparse(root.args[0]))
            except ValueError:continue
            if rad.is_Integer and rad>0 and any(exp>=2 for exp in s.factorint(int(rad)).values()):
                hint='Значение верное. Найди под корнем квадратный множитель и вынеси его корень наружу.';break
    elif (form=='scalar' or (expected.is_Rational and form not in ('power','no_negative_power','standard','radical_in','radical_out','rationalized'))) and (powers or roots or isinstance(tree,ast.BinOp) and isinstance(tree.op,(ast.Add,ast.Sub,ast.Mult))):
        hint='Пока записано равное выражение. Выполни вычисления и запиши итоговое число.'
    if hint:return {'assessment':'partial','correct':False,'format_hint':hint}
    if solution.strip() and first_task_error(card,solution):return {'assessment':'partial','correct':False,'verdict':'Ответ верный, но в записанном решении есть ошибка.'}
    return {'assessment':'correct','correct':True}


def first_error(solution,substitutions=None):
    for line in solution.splitlines():
        previous=None
        for text in line.strip().strip('$').split('='):
            try:
                value,_=parse(text)
                if substitutions:value=value.subs(substitutions)
            except (ValueError,TypeError,OverflowError,RecursionError):previous=None;continue
            if previous is not None and not equivalent(previous[1],value):return previous[0].strip(),text.strip()
            previous=(text,value)
    return None


def task_substitutions(card):
    # An equation is not an identity. For root-definition exercises evaluate
    # written equations at the independently known solution before judging them.
    if card.get('skill_id')!='1.6.1.s4':return None
    formulas=re.findall(r'\$([^$]+)\$',card.get('statement',''))
    equation=next((f for f in formulas if '=' in f),None)
    if not equation:return None
    try:
        expected,_=parse(card['answer'])
        if not expected.is_number:return None
        symbols=set()
        for part in equation.split('='):symbols.update(parse(part)[0].free_symbols)
        return {next(iter(symbols)):expected} if len(symbols)==1 else None
    except (ValueError,TypeError):return None


def first_task_error(card,solution):return first_error(solution,task_substitutions(card))
