"""Signed visual progress for fractions, powers, roots and equations."""
TITLES={
 '3.1.1.s1':'Простые уравнения','3.1.1.s3':'Перенос слагаемых','3.1.1.s2':'Скобки',
 '3.1.2.s1':'Упрощение','3.1.1.s4':'Дробные числа','3.1.2.s2':'Уравнения с дробями',
 '3.1.2.s3':'Особые случаи','3.1.2.s4':'Проверка корня',
 '3.2.1.s2':'Неполные уравнения','3.2.1.s4':'Сколько корней',
 '3.2.1.s3':'Вынесение x','3.2.1.zero_product':'Произведение равно нулю',
 '3.2.2.s1':'Дискриминант','3.2.2.s3':'Число корней по D',
 '3.2.2.s2':'Формула корней','3.2.3.s2':'Подбор корней','3.2.2.s4':'Проверка корней',
}

TITLES.update({
 'same_denominator':'Одинаковые знаменатели','different_denominators':'Разные знаменатели',
 'proper_improper':'Виды дробей','mixed_conversion':'Смешанные числа',
 'fraction_multiplication':'Умножение дробей','fraction_division':'Деление дробей',
 'mixed_addition':'Сложение смешанных','mixed_subtraction':'Вычитание смешанных',
 'mixed_multiplication':'Умножение смешанных','mixed_division':'Деление смешанных',
 'order_of_operations':'Порядок действий','fraction_expression_parentheses':'Скобки с дробями',
 'mixed_operations':'Несколько действий','complex_fraction_expression':'Сложные выражения',
 '1.3.3.s1':'Сложение десятичных','1.3.3.s2':'Вычитание десятичных',
 '1.3.4.s1':'Умножение десятичных','1.3.4.s2':'Деление десятичных',
 '1.3.5.s1':'Из десятичной в обычную','1.3.5.s2':'Из обычной в десятичную',
 '1.3.6.s1':'Действия с десятичными','1.3.6.s2':'Оценка результата','1.3.6.s3':'Десятичные и скобки',
 '1.5.1.s1':'Вычисление степеней','1.5.1.s2':'Число и степень','1.5.1.s3':'Знаки и скобки','1.5.1.s4':'Сравнение степеней',
 '1.5.2.s1':'Умножение степеней','1.5.2.s2':'Деление степеней','1.5.2.s3':'Степень степени','1.5.2.s4':'Степень произведения',
 '1.5.3.s1':'Нулевая и отрицательная','1.5.3.s2':'Действия со степенями','1.5.3.s3':'Степени дробей','1.5.3.s4':'Сравнение выражений',
 '1.5.4.s1':'Стандартный вид числа','1.5.4.s2':'Из стандартного вида','1.5.4.s3':'Действия с числами',
 '1.6.1.s1':'Таблица квадратов','1.6.1.s4':'Квадрат под корнем','1.6.1.s2':'Оценка корня','1.6.1.s3':'Сравнение корней',
 '1.6.2.s1':'Корень произведения','1.6.2.s2':'Корень дроби','1.6.2.s4':'Из-под корня','1.6.2.s3':'Под знак корня',
 '1.6.3.s2':'Подобные корни','1.6.3.s1':'Упрощение корней','1.6.3.s3':'Корень в знаменателе',
 '1.6.3.s4':'Корни и степени',
})

from .fraction_decimal_practice import STAGES as FRACTION_DECIMAL_STAGES
TITLES.update(dict(FRACTION_DECIMAL_STAGES))
from .probability_practice import STAGES
TITLES.update(dict(STAGES))
from .formula_practice import STAGES as FORMULA_STAGES
TITLES.update(dict(FORMULA_STAGES))
from .function_practice import STAGES as FUNCTION_STAGES
TITLES.update(dict(FUNCTION_STAGES))
from .number_line_practice import STAGES as NUMBER_LINE_STAGES
NUMBER_LINE_TITLES = dict(NUMBER_LINE_STAGES)
from .progression_practice import TITLES as PROGRESSION_TITLES
TITLES.update(PROGRESSION_TITLES)
from .inequality_practice import TITLES as INEQUALITY_TITLES
TITLES.update(INEQUALITY_TITLES)
from .triangle_practice import TITLES as TRIANGLE_TITLES
TITLES.update(TRIANGLE_TITLES)
from .plane_practice import NUMBERS as PLANE_NUMBERS, titles as plane_titles
TITLES.update(plane_titles())
from .practice_policy import WRITTEN_PRACTICE
from .applied_one_practice import TITLES as APPLIED_ONE_TITLES
TITLES.update(APPLIED_ONE_TITLES)
from .applied_two_practice import TITLES as APPLIED_TWO_TITLES
TITLES.update(APPLIED_TWO_TITLES)
from .applied_three_practice import TITLES as APPLIED_THREE_TITLES
TITLES.update(APPLIED_THREE_TITLES)
from .applied_five_practice import TITLES as APPLIED_FIVE_TITLES
from .applied_four_practice import TITLES as APPLIED_FOUR_TITLES
TITLES.update(APPLIED_FOUR_TITLES)
TITLES.update(APPLIED_FIVE_TITLES)

def progress(bank,branch,receipts,context_token=None,progress_token=None,number=9):
    if number not in (1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,*PLANE_NUMBERS,*WRITTEN_PRACTICE):raise ValueError('Для этого номера путь пока не настроен.')
    policy=bank.policy;branch=policy.branch(number,branch)
    events=policy.evidence(receipts,number,branch)
    pool=policy.pool(number,branch);path=policy.path(number,branch)
    old=policy.verify(progress_token,'progress') or {}
    saved=old.get('units',{}) if old.get('number')==number and (old.get('branch')==branch or (number==6 and (old.get('branch') is None or (branch=='ordinary' and old.get('branch')=='mixed')))) else {}
    context=policy.verify(context_token,'context') or {}
    current=bank.cards.get(context.get('task_id')) if context.get('number')==number and context.get('branch')==branch else None
    current_sid=current['skill_id'] if current else events[-1]['skill_id'] if events else path[0]
    # A remedial task belongs visually to the parent block we will return to.
    stack=context.get('stack',[]) if current else events[-1].get('stack',[]) if events else []
    visual_sid=stack[0]['skill_id'] if stack else current_sid
    reached=path.index(visual_sid) if current and visual_sid in path and not context.get('dev_stage_id') else 0
    units={};stages=[]
    for sid in path:
        levels=sorted({c['difficulty'] for c in pool if c['skill_id']==sid})
        independent=policy.independent(events,sid)
        fractions=[]
        for level in levels:
            key=f'{sid}:{level}';required=policy.required_successes(sid,level,number,branch)
            count=min(required,sum(e['correct'] and e['difficulty']>=level for e in independent))
            old_count=saved.get(key,0)
            if number==6 and branch=='decimal' and old.get('decimal_policy') is None and old_count>=2:old_count=required
            count=max(count,min(required,old_count))
            if number==6 and branch=='decimal' and current and current['skill_id']==sid and level<current['difficulty'] and not context.get('dev_stage_id'):count=required
            if sid in path[:reached]:count=required
            units[key]=count;fractions.append(count/required)
        fraction=sum(fractions)/len(fractions)
        stages.append({'id':sid,'title':(NUMBER_LINE_TITLES[sid] if number==7 else WRITTEN_PRACTICE[number].TITLES[sid] if number in WRITTEN_PRACTICE else TITLES[sid]),'fraction':round(fraction,6),'completed':fraction==1,'current':sid==visual_sid})
    # The mixed branch has one underlying skill with three successive levels.
    # Show those levels as its three milestones instead of a single giant node.
    if number==8 and branch=='mixed' and len(path)==1:
        sid=path[0];levels=sorted({c['difficulty'] for c in pool if c['skill_id']==sid})
        active_level=stack[0]['difficulty'] if stack else current['difficulty'] if current else events[-1]['difficulty'] if events else 1
        names={1:'Корни и квадраты',2:'Действия со степенями',3:'Составные выражения'}
        stages=[{'id':f'{sid}:{level}','title':names[level],
                 'fraction':units[f'{sid}:{level}']/policy.required_successes(sid,level),
                 'completed':units[f'{sid}:{level}']>=policy.required_successes(sid,level),
                 'current':level==active_level} for level in levels]
    if not any(s['current'] for s in stages):
        next((s for s in stages if not s['completed']),stages[-1])['current']=True
    current_stage=next(i for i,s in enumerate(stages) if s['current'])
    total=sum(s['fraction'] for s in stages)/len(stages)
    token=policy.sign({'purpose':'progress','number':number,'branch':branch,'units':units,**({'decimal_policy':'decimal-smooth-v1'} if number==6 and branch=='decimal' else {})})
    return {'number':number,'branch':branch,'title':('От простого к сложному' if number in (7,10,11,12) else (policy.routes['branches'][branch]['title'] if branch else 'Дроби') if number==6 else 'Координатная прямая' if number==7 else 'Расчёты по формулам' if number==12 else 'Функции и графики' if number==11 else 'Вероятность' if number==10 else (policy.branched_routes[number] if number in policy.branched_routes else policy.triangle_routes if number==15 else policy.inequality_routes if number==13 else policy.progression_routes if number==14 else policy.power_routes if number==8 else policy.equation_routes)['branches'][branch]['title']),
            'stages':stages,'percent':round(total*100),'completed_stages':sum(s['completed'] for s in stages),
            'current_stage':current_stage+1,'remedial':bool(stack),'progress_token':token}
