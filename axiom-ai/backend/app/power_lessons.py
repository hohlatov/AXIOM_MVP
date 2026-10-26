"""Authored introductory explanations for number 8."""
import ast
import re
from .power_root_math import parse


def for_card(card):
    if 8 not in card.get('oge_task_numbers',[]):return None
    from .advanced_power_lessons import for_card as advanced
    common={'example_label':'Пример на других числах','important':'','supplementary':False}
    if card.get('answer_kind')=='power_parts':
        return common|{'id':'power_parts','title':'Как определить число и степень',
          'steps':[{'action':'Найди число, которое возводят в степень.','detail':'Если оно записано в скобках, возьми всю запись внутри скобок вместе со знаком.'},
                   {'action':'Найди степень.','detail':'Это маленькое число справа сверху. Оно показывает, сколько одинаковых множителей нужно взять.'},
                   {'action':'Запиши число и степень через точку с запятой.','detail':'Значение выражения вычислять не нужно.'}],
          'example':[r'$$5^3$$',r'Число — $5$, степень — $3$. Запись ответа: $5;3$.'] if card.get('power_base')!='5' else [r'$$4^2$$',r'Число — $4$, степень — $2$. Запись ответа: $4;2$.'],
          'rule':'Сначала назови число, затем его степень. Вычисление — отдельное задание.'}
    if card['skill_id']!='1.5.1.s1':return advanced(card)
    formulas=re.findall(r'\$([^$]+)\$',card['statement'])
    try:tree=parse(formulas[0])[1]
    except (ValueError,IndexError):return None
    if not isinstance(tree,ast.BinOp) or not isinstance(tree.op,ast.Pow):return None
    if isinstance(tree.left,ast.BinOp):
        return common|{'id':'power_parentheses','title':'Как вычислять выражения со скобками и степенями',
          'steps':[{'action':'Сначала выполни действия в скобках.','detail':'Если внутри есть степени, начни с них.'},
                   {'action':'Выполни остальные действия внутри скобок.','detail':'Сначала умножение и деление, затем сложение и вычитание.'},
                   {'action':'Возведи полученный результат в степень за скобками.','detail':'Перемножь результат столько раз, сколько показывает степень.'}],
          'example':[r'$$(2^3-6)^4$$',r'Степень внутри скобок: $2^3=8$.',r'Вычитание: $8-6=2$.',r'Степень за скобками: $2^4=16$.'] if '2^3-6' not in formulas[0].replace(' ','').replace('{','').replace('}','') else [r'$$(3^2-5)^2$$',r'$3^2=9$, затем $9-5=4$.',r'$$4^2=16$$'],
          'rule':'Сначала степени внутри скобок, затем остальные действия в скобках, потом степень за скобками.'}
    examples=[]
    for f,worked in [(r'3^2',r'$$3^2=3\cdot3=9$$'),(r'2^3',r'$$2^3=2\cdot2\cdot2=8$$')]:
        if ast.dump(tree)!=ast.dump(parse(f)[1]):examples.append(worked)
    return common|{'id':'power_value','title':'Как вычислить число в степени',
      'steps':[{'action':'Посмотри на число, которое возводят в степень.','detail':'Его нужно взять множителем несколько раз.'},
               {'action':'Посмотри на степень — маленькое число справа сверху.','detail':'Она показывает, сколько одинаковых множителей нужно взять.'},
               {'action':'Перемножь нужное количество одинаковых чисел.','detail':'Не умножай само число на его степень.'}],
      'example':examples,'rule':'В записи степени маленькое число сверху показывает количество одинаковых множителей.'}
