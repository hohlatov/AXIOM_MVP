"""Bounded exact checks for linear and quadratic practice, without LLM grading."""
from functools import lru_cache
import ast
import re
import sympy as s
from .power_root_math import normalize

X=s.Symbol('x',real=True)

@lru_cache(maxsize=8192)
def expression(text):
    tree=ast.parse(normalize(text),mode='eval').body
    if sum(1 for _ in ast.walk(tree))>100:raise ValueError('Слишком длинная запись.')
    def read(n,depth=0):
        if depth>18:raise ValueError('Слишком много скобок.')
        if isinstance(n,ast.Constant) and type(n.value) in (int,float) and abs(n.value)<=100000:
            return s.Rational(str(n.value))
        if isinstance(n,ast.Name) and n.id=='x':return X
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            v=read(n.operand,depth+1);return -v if isinstance(n.op,ast.USub) else v
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and not n.keywords:
            args=[read(a,depth+1) for a in n.args]
            if n.func.id=='F' and len(args)==2 and not args[1].free_symbols and args[1]!=0:return args[0]/args[1]
            if n.func.id=='S' and len(args)==1 and not args[0].free_symbols and 0<=args[0]<=100000:return s.sqrt(args[0])
        if isinstance(n,ast.BinOp):
            a,b=read(n.left,depth+1),read(n.right,depth+1)
            if isinstance(n.op,ast.Add):v=a+b
            elif isinstance(n.op,ast.Sub):v=a-b
            elif isinstance(n.op,ast.Mult):v=a*b
            elif isinstance(n.op,ast.Div) and not b.free_symbols and b!=0:v=a/b
            elif isinstance(n.op,ast.Pow) and b.is_Integer and 0<=b<=2:v=a**b
            else:raise ValueError('Неподдерживаемое действие.')
            if s.count_ops(v)>70:raise ValueError('Слишком сложная запись.')
            return v
        raise ValueError('Неподдерживаемая запись.')
    v=s.expand(read(tree))
    if v.has(X) and s.Poly(v,X).degree()>2:raise ValueError('Нужна степень не выше второй.')
    return v

@lru_cache(maxsize=8192)
def polynomial(text):
    text=re.sub(r'x_?\{?[12]\}?', 'x',text)
    parts=text.strip('$ ').split('=')
    if len(parts)!=2:raise ValueError('Запиши обе части уравнения.')
    return s.Poly(expression(parts[0])-expression(parts[1]),X)

@lru_cache(maxsize=8192)
def roots(text):
    p=polynomial(text)
    if p.is_zero:return 'all'
    if p.degree()==0:return ()
    return tuple(sorted((v for v in s.solve(p.as_expr(),X) if v.is_real),key=lambda v:float(v)))

def equation(card):
    if card.get('equation'):return card['equation']
    return next((v for v in re.findall(r'\$([^$]+)\$',card['statement']) if '=' in v and 'x' in v),'')

def answer_values(text):
    text=text.strip().strip('$').replace('\\ ','').replace('\\;', ';')
    text=re.sub(r'x(?:_?\{?\d\}?)?\s*=', '',text)
    text=text.replace('или',';').replace(' и ',';').replace('\n',';')
    # Comma followed by a space is a list separator; decimal commas stay intact.
    text=re.sub(r',\s+', ';',text)
    if '\\pm' in text or '±' in text:
        return {expression(text.replace('\\pm','').replace('±','')),expression('-('+text.replace('\\pm','').replace('±','')+')')}
    return {expression(part) for part in text.split(';') if part.strip()}

def text_class(text):
    v=text.lower().strip().strip('$ .!').strip()
    if v in ('нет корней','корней нет','нет решений','решений нет','нет решения','решения нет','нет действительных корней','пустое множество','∅'):return 'none'
    if v in ('любое число','любое действительное число','все числа','бесконечно много','все действительные числа'):return 'all'
    return v

def check(card,answer,solution):
    expected=text_class(card['answer']);actual=text_class(answer)
    try:
        if card.get('equation_mode')=='count':
            counts={'none':'0','один корень':'1','два корня':'2','один':'1','два':'2'}
            expected=counts.get(expected,expected);actual=counts.get(actual,actual)
        if expected in ('all','none','да','нет'):correct=actual==expected or (expected=='none' and actual=='нет')
        else:
            left=answer_values(actual if card.get('equation_mode')=='count' else answer);right=answer_values(expected if card.get('equation_mode')=='count' else card['answer'])
            correct=bool(left) and left==right
    except (ValueError,TypeError,SyntaxError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    err=first_error(card,solution)
    if correct and err:return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в решении есть ошибочный переход.'}
    return {'correct':correct,'assessment':'correct' if correct else 'incorrect','verdict':'Верно!' if correct else 'Пока неверно.'}

def first_error(card,solution):
    """Compare consecutive equations by their complete real root sets.

    A single stated candidate root is checked by substitution, not called an
    invalid transition merely because the other quadratic root is not written yet.
    """
    original=equation(card)
    if not original or not solution.strip():return None
    try:reference=roots(original)
    except (ValueError,SyntaxError,TypeError):return None
    previous=original
    for line in re.split(r'\n|;|\\\\|\\(?:Rightarrow|Leftrightarrow)|⇒|→',solution):
        line=line.strip('$ .')
        if line.count('=')!=1:continue
        try:
            left,right=line.split('=')
            if 'x' not in line and expression(left)!=expression(right):return {'previous':previous,'incorrect':line}
            current=roots(line)
            candidate=re.fullmatch(r'\s*x(?:_?\{?\d\}?)?\s*=.*',line)
            if candidate:
                value=expression(line.split('=',1)[1])
                if not value.free_symbols and (reference=='all' or value in reference):continue
            if current!=reference:return {'previous':previous,'incorrect':line}
            previous=line
        except (ValueError,SyntaxError,TypeError,ZeroDivisionError):continue
    return None
