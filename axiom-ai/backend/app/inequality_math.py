"""Exact, bounded parsing of pupil solution sets. Never evaluate symbolic input."""
import re
from fractions import Fraction as F
import sympy as sp
from .practice_math import number


def scalar(text):
    text=text.strip()
    if len(text)>80:raise ValueError('Endpoint too long')
    v=number(text)
    return sp.Rational(v.numerator,v.denominator)


def parse_set(text):
    if len(text)>500:raise ValueError('Answer too long')
    s=text.strip().strip('$').lower().replace('−','-').replace('–','-')
    for a,b in [(r'\left',''),(r'\right',''),(r'\,',''),(r'\;',''),(r'\cup','∪'),(r'\infty','∞'),(r'\emptyset','∅'),(r'\varnothing','∅'),(r'\mathbb{r}','r'),(r'\leq','≤'),(r'\geq','≥'),(r'\le','≤'),(r'\ge','≥'),('<=','≤'),('>=','≥')]:s=s.replace(a,b)
    s=re.sub(r'\s+','',s).replace('{,}',',')
    s=re.sub(r'^(?:x∈|x\\in)','',s)
    if s in ('∅','нетрешений','решенийнет','пустоемножество','{}'):return sp.EmptySet
    if s in ('r','ℝ','всечисла','вседействительныечисла','любоеx','x∈r'):return sp.S.Reals
    s=s.replace('или','∪').replace('union','∪')
    s=re.sub(r'(?<=[)\]}])u(?=[(\[{])','∪',s)
    if s.startswith('x='):return sp.FiniteSet(scalar(s[2:]))
    parts=re.split(r'∪|\\bigcup|\bunion\b',s)
    if len(parts)>6:raise ValueError('Too many intervals')
    result=[]
    for part in parts:
        if part.startswith(('{',r'\{')):
            inner=part.replace(r'\{','{').replace(r'\}','}').strip('{}')
            result.append(sp.FiniteSet(*(scalar(v) for v in inner.split(';'))));continue
        match=re.fullmatch(r'x([<>≤≥])(.+)',part)
        if match:
            sign,value=match.groups();v=scalar(value)
            result.append(sp.Interval(v,sp.oo,left_open=sign=='>') if sign in ('>','≥') else sp.Interval(-sp.oo,v,right_open=sign=='<'));continue
        match=re.fullmatch(r'([\[(])(.+)([\])])',part)
        if not match:raise ValueError('Use interval notation')
        lb,inside,rb=match.groups()
        if ';' in inside:ends=inside.split(';')
        else:ends=inside.split(',')
        if len(ends)!=2:raise ValueError('Two endpoints required')
        def endpoint(v):
            if v in ('-∞','-inf','-infinity'):return -sp.oo
            if v in ('∞','+∞','inf','+inf','infinity','+infinity'):return sp.oo
            return scalar(v)
        lo,hi=map(endpoint,ends)
        if lo>hi or lo==sp.oo or hi==-sp.oo:raise ValueError('Invalid endpoints')
        if (lo==-sp.oo and lb!='(') or (hi==sp.oo and rb!=')'):raise ValueError('Infinity is never included')
        result.append(sp.Interval(lo,hi,left_open=lb=='(',right_open=rb==')'))
    return sp.Union(*result)


def check(card,answer,solution=''):
    kind=card['inequality_kind'];raw=answer.strip().strip('$')
    try:
        if kind=='set':correct=parse_set(raw)==parse_set(card['answer'])
        elif kind=='roots':
            raw=raw.replace('−','-').replace('–','-').strip('{}')
            correct={scalar(v) for v in raw.split(';')}=={scalar(v) for v in card['answer'].split(';')}
        elif kind=='sign':correct=raw.replace(r'\lt','<').replace(r'\gt','>')==card['answer']
        else:correct=number(raw)==number(card['answer'])
    except (ValueError,TypeError,ZeroDivisionError,OverflowError,RecursionError):correct=False
    from .practice_hint_steps import first_error
    if correct and first_error(solution)[0]:return dict(correct=False,assessment='partial',verdict='Ответ верный, но в записи решения есть ошибка.')
    return dict(correct=correct,assessment='correct' if correct else 'incorrect',verdict='Верно!' if correct else 'Пока неверно. Проверь знак неравенства и включение границ.')
