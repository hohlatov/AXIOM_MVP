"""Task 6 answer forms are separate from arithmetic correctness."""
import ast
import re
from math import gcd
from .practice_math import number,expression

REVISION='fractions-branches-v7'
MIXED_ARITHMETIC={'fraction_multiplication','fraction_division','mixed_addition','mixed_subtraction','mixed_multiplication','mixed_division','order_of_operations','fraction_expression_parentheses','mixed_operations','complex_fraction_expression'}

def annotate(cards):
    for c in cards.values():
        if 6 not in c['oge_task_numbers']:continue
        c['practice_revision']=REVISION
        sid=c['skill_id']
        for suffix in (' Ответ сократи до конца. Если результат больше единицы и не целый, запиши его смешанным числом.',' Ответ запиши целым числом или несократимой обыкновенной дробью.'):
            c['statement']=c['statement'].removesuffix(suffix)
        text=c['statement']
        if sid in MIXED_ARITHMETIC:
            c['fraction_answer_form']='mixed'
            c['statement']+=' Ответ сократи до конца. Если результат больше единицы и не целый, запиши его смешанным числом.'
            try:
                q=number(c['answer'])
                if q>1 and q.denominator!=1:
                    whole,remainder=divmod(q.numerator,q.denominator);c['answer']=f'{whole} {remainder}/{q.denominator}'
            except (ValueError,ZeroDivisionError):pass
        elif c.get('fraction_decimal_practice'):c['fraction_answer_form']='mixed_or_decimal'
        elif sid=='mixed_conversion':
            c['fraction_answer_form']='improper' if re.search(r'переведи|в виде неправильной|в неправильную',text,re.I) else 'mixed'
        elif sid.startswith('1.3.') and sid!='1.3.5.s1':c['fraction_answer_form']='decimal'
        else:c['fraction_answer_form']='fraction'
        if c.get('answer_kind')!='target_denominator' and c['fraction_answer_form'] in ('fraction','improper','mixed','mixed_or_decimal'):
            try:
                q=number(c['answer'])
                if c['fraction_answer_form'] in ('mixed','mixed_or_decimal') and abs(q)>1 and q.denominator!=1:
                    whole,rem=divmod(abs(q.numerator),q.denominator)
                    c['answer']=('-' if q<0 else '')+f'{whole} {rem}/{q.denominator}'
                else:c['answer']=str(q)
            except (ValueError,ZeroDivisionError,OverflowError,RecursionError):pass
        if sid in {'same_denominator','different_denominators'}:
            c['statement']+=' Ответ запиши целым числом или несократимой обыкновенной дробью.'


def parts(node):
    if isinstance(node,ast.UnaryOp):return parts(node.operand)
    if isinstance(node,ast.Constant) and type(node.value)==int:return ('integer',int(node.value),1)
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
        if node.func.id=='M' and len(node.args)==2:
            fraction=parts(node.args[1]);whole=number(ast.unparse(node.args[0]))
            return ('mixed',fraction[1],fraction[2]) if fraction and whole.denominator==1 else None
        if node.func.id=='F' and len(node.args)==2:
            a,b=node.args
        else:return None
    elif isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):a,b=node.left,node.right
    else:return None
    def integer(n):
        if isinstance(n,ast.Constant) and type(n.value)==int:return n.value
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub) and isinstance(n.operand,ast.Constant) and type(n.operand.value)==int:return -n.operand.value
        return None
    top,bottom=integer(a),integer(b)
    return ('fraction',top,bottom) if top is not None and bottom is not None and bottom>0 else None


def check(card,answer,solution):
    if 6 not in card.get('oge_task_numbers',[]) or card.get('answer_kind')=='target_denominator':return None
    try:expected=number(card['answer'])
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):return None
    try:matched=number(answer)==expected
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):matched=False
    if not matched:return {'correct':False,'assessment':'incorrect','verdict':'Пока неверно.'}
    form=card.get('fraction_answer_form','fraction');hint=None
    try:raw=parts(expression(answer))
    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):raw=None
    if raw and gcd(abs(raw[1]),raw[2])>1:
        hint='Решение правильное, но дробь сокращена не до конца. Сократи её и исправь ответ.'
    elif form=='decimal':
        if raw and raw[0] in ('fraction','mixed'):hint='Решение правильное. Запиши ответ десятичной дробью.'
    elif form=='mixed_or_decimal' and re.fullmatch(r'[+−-]?(?:[0-9]+[.,][0-9]+|[.,][0-9]+)',answer.strip()):
        pass
    elif raw is None and form in ('mixed','mixed_or_decimal'):
        hint='Решение правильное. Запиши целое число, правильную несократимую дробь или смешанное число с сокращённой дробной частью.'
    elif raw is None:
        hint='Решение правильное. Запиши ответ целым числом или несократимой обыкновенной дробью.'
    elif form in ('mixed','mixed_or_decimal'):
        if expected.denominator==1:
            if raw[0]!='integer':hint='Решение правильное. Запиши ответ целым числом.'
        elif abs(expected)>1 and (raw[0]!='mixed' or not 0<raw[1]<raw[2]):
            hint='Решение правильное. Теперь выдели целую часть и запиши ответ смешанным числом.'
        elif abs(expected)<1 and raw[0]!='fraction':hint='Решение правильное. Запиши ответ правильной несократимой дробью.'
    elif raw[0]=='mixed':hint='Решение правильное. Пока запиши ответ несократимой обыкновенной дробью без выделения целой части.'
    elif form=='improper' and raw[0]!='fraction':hint='Решение правильное. Запиши ответ неправильной несократимой дробью.'
    if hint:return {'correct':False,'assessment':'partial','verdict':hint,'format_hint':hint}
    from .practice_hint_steps import first_error
    if solution.strip() and first_error(solution)[0]:return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в записанном решении есть ошибка.'}
    if card.get('requires_solution'):
        if solution.strip():return None
        return {'correct':False,'assessment':'partial','verdict':'Добавь объяснение решения.'}
    return {'correct':True,'assessment':'correct','verdict':'Верно!'}
