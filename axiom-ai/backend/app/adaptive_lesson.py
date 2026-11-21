"""Select a short geometry lesson from signed attempts and authored cards."""
from collections import defaultdict
from fractions import Fraction
import re
from secrets import token_hex

from .bank_practice import practice_lesson
from .lesson_topic_theory import TOPICS, topic_intro
from .circle_lessons import authored_by_card as circle_templates
from .triangle_lessons import authored_by_card as triangle_templates

BRANCHES = {15:'guided', 16:'varied'}


def event(bank,receipt):
    data=bank.policy.verify(receipt,'check')
    if not data or data.get('developer') or data.get('route_version')!=bank.policy.ROUTE_VERSION:
        return None
    card=bank.cards.get(data.get('task_id'))
    if (card and card['skill_id']==data.get('skill_id')
            and data.get('number') in card['oge_task_numbers']):
        return data
    return None


def choose_target(bank,number,path,receipts):
    latest=defaultdict(dict)
    for index,receipt in enumerate(receipts):
        attempt=event(bank,receipt)
        if not attempt or attempt['number']!=number or attempt['skill_id'] not in path:
            continue
        latest[attempt['skill_id']][attempt['task_id']]=(index,attempt)
    signals=[]
    for sid,tasks in latest.items():
        recent=sorted(tasks.values())[-5:]
        if len(recent)>=2 and all(a['correct'] and not a['assisted'] for _,a in recent[-2:]):
            continue
        trouble=[(index,a) for index,a in recent if not a['correct'] or a['assisted']]
        if trouble:
            signals.append((len(trouble)>=2,max(index for index,_ in trouble),sid))
    if not signals:
        return next((sid for sid in path if sum(a['correct'] and not a['assisted'] and a['difficulty']>=2
                    for _,a in latest[sid].values())<2),path[0]),False
    repeated,_,sid=max(signals)
    return sid,repeated


def condition_form(card):
    number=card['oge_task_numbers'][0]
    index=triangle_templates() if number==15 else circle_templates() if number==16 else {}
    authored=index.get(card['id'])
    if authored:
        return ('authored',authored['number'])
    family=card.get('triangle_family') or card.get('geometry_family') or card.get('expression_family')
    statement=re.sub(r'(?<![A-Za-z])[-−]?\d+(?:[.,]\d+)?','#',card['statement'])
    if number==18:
        statement=(statement,card['geometry_family'])
    return ('family',card['skill_id'],family or statement)


def choose_card(bank,number,branch,sid,level,seen,forms=(),related=(),minimum=1):
    cards=[c for c in bank.policy.pool(number,branch) if c['skill_id'] in (sid,*related)
           and usable(bank,c) and c['difficulty']>=minimum
           and c['id'] not in seen and condition_form(c) not in forms]
    if not cards:
        return None
    higher_forms={condition_form(c) for c in cards if c['difficulty']>level}
    return min(cards,key=lambda c:(abs(c['difficulty']-level),c['skill_id']!=sid,
                                   condition_form(c) in higher_forms,c['id']))


def public_task(bank,card,number,branch,lesson_id):
    context=bank.policy.sign(dict(purpose='context',task_id=card['id'],number=number,branch=branch,
                                  stack=[],lesson_id=lesson_id))
    return {**bank.public(card,number),'context_token':context,'practice_branch':branch}


def usable(bank,card):
    return (card['workspace_type'] in ('short','graph')
            and (not card['requires_solution'] or bank.skills.enabled)
            and (card['workspace_type']=='short' or card.get('graph22_card')))


def route(bank,number):
    policy=bank.policy
    preferred=BRANCHES.get(number,'guided' if number in (6,8,9,13,14) else None)
    branch=policy.branch(number,preferred)
    pool=policy.pool(number,branch)
    levels=defaultdict(set)
    for card in pool:
        if usable(bank,card):
            levels[card['skill_id']].add(card['difficulty'])
    path=[sid for sid in policy.path(number,branch) if {1,2,3}<=levels[sid]]
    return branch,pool,path


def lesson_topics(bank):
    groups = []
    for number in range(6, 26):
        _, pool, path = route(bank, number)
        if path:
            titles = {card['skill_id']: card['skill'] for card in pool}
            groups.append(dict(number=number, topics=[
                dict(id=skill_id, title=titles[skill_id]) for skill_id in path
            ]))
    return groups


def select_route(bank,number,receipts):
    attempts=[a for r in receipts if (a:=event(bank,r))]
    recent=defaultdict(dict)
    for i,a in enumerate(attempts):
        recent[a['number']][a['task_id']]=(i,a)
    ranking=[]
    for n,items in recent.items():
        if not 6<=n<=25:
            continue
        last=sorted(items.values())[-6:]
        trouble=defaultdict(list)
        for i,a in last:
            if not a['correct'] or a['assisted']:
                trouble[a['skill_id']].append(i)
        ranking.append((any(len(items)>=2 for items in trouble.values()),bool(trouble),
                        max((i for items in trouble.values() for i in items),default=last[-1][0]),n))
    candidates=[number] if number is not None else [x[-1] for x in sorted(ranking,reverse=True)]+[6,15,16]
    for n in dict.fromkeys(candidates):
        branch,pool,path=route(bank,n)
        if path:
            return n,branch,pool,path
    raise ValueError('Для этого маршрута пока нет полного набора заданий для занятия.')


def isosceles_solution(card):
    (vertex, first), (_, second) = card['graph_spec']['equal_sides']
    top, base, _ = map(int, card['triangle_spec']['angles'])
    steps = [
        rf'На рисунке одинаковыми штрихами отмечены стороны $ {vertex}{first}$ и $ {vertex}{second}$.',
        rf'Напротив стороны $ {vertex}{first}$ лежит угол $ {second}$, а напротив стороны $ {vertex}{second}$ лежит угол $ {first}$. Поэтому $\angle {first}=\angle {second}$.',
    ]
    foundation = card['triangle_family'] == 'foundation:isosceles'
    level = card['difficulty']
    if foundation or level == 2:
        known = card['graph_spec']['angles'][0]['vertex']
        other = first if known == second else second
        steps.append(rf'По условию $\angle {known}={base}^\circ$, поэтому $\angle {other}={base}^\circ$.')
        if not foundation:
            steps.append(rf'Вычтем оба угла при основании из суммы углов треугольника. $$\angle {vertex}=180^\circ-{base}^\circ-{base}^\circ={top}^\circ.$$')
    else:
        if level == 3:
            exterior = 180-top
            steps.append(rf'Внешний и внутренний углы при вершине $ {vertex}$ образуют развёрнутый угол. $$\angle {vertex}=180^\circ-{exterior}^\circ={top}^\circ.$$')
        if 'сумма углов' in card['statement']:
            steps.append(rf'В условии дана сумма углов $ {first}$ и $ {second}$. Она равна $ {180-top}^\circ$.')
        else:
            steps.append(rf'Вычтем угол $ {vertex}$ из суммы углов треугольника. На два угла при основании остаётся $$180^\circ-{top}^\circ={180-top}^\circ.$$')
        steps.append(rf'Оба угла равны, поэтому каждый составляет половину этой суммы. $$\angle {first}=\angle {second}={180-top}^\circ:2={base}^\circ.$$')
    return '\n'.join(steps)


def triangle_angle_solution(card):
    family = card.get('triangle_family')
    if family in ('isosceles', 'foundation:isosceles'):
        return isosceles_solution(card)
    if family == 'extra_acute_separate':
        angle = card['triangle_spec']['angle']
        return (
            r'Прямой угол равен $90^\circ$. Из суммы углов треугольника $180^\circ$ на два острых угла остаётся $90^\circ$.'
            '\n'
            rf'Один острый угол известен. Вычтем его из $90^\circ$ и получим второй угол. $$90^\circ-{angle}^\circ={90-angle}^\circ.$$'
        )
    if family == 'extra_acute_ratio':
        angle = card['triangle_spec']['angle']
        other = 90-angle
        smaller = min(angle,other)
        return (
            r'Два острых угла в сумме дают $90^\circ$. Числа в отношении показывают, сколько равных частей занимает каждый угол.'
            '\n'
            rf'Всего частей $$ {angle}+{other}=90. $$ Одна часть равна $90^\circ:90=1^\circ$.'
            '\n'
            rf'Берём число частей меньшего угла. $$1^\circ\cdot{smaller}={smaller}^\circ.$$'
        )
    if family == 'extra_acute_difference':
        difference = card['triangle_spec']['difference']
        remaining = 90-difference
        return (
            r'Два острых угла в сумме дают $90^\circ$. Больший состоит из меньшего угла и ещё нескольких градусов.'
            '\n'
            rf'Вычтем эту добавку. Останутся два одинаковых меньших угла. $$90^\circ-{difference}^\circ={remaining}^\circ.$$'
            '\n'
            rf'Разделим остаток пополам. $$ {remaining}^\circ:2={remaining//2}^\circ.$$'
        )
    statement = card['statement']
    degrees = re.findall(r'(\d+)°', statement)
    if family == 'angle_sum' and len(degrees) == 2:
        a,b = map(int,degrees)
        return (rf'Сумма углов треугольника равна $180^\circ$. '
                rf'Сначала сложим два известных угла. $$ {a}^\circ+{b}^\circ={a+b}^\circ. $$ '
                rf'Оставшиеся градусы приходятся на искомый угол. '
                rf'$$ 180^\circ-{a+b}^\circ={180-a-b}^\circ. $$')
    if family == 'angle_double' and len(degrees) == 1:
        a = int(degrees[0])
        return (rf'«Вдвое больше» означает умножить на $2$. Так найдём второй угол. '
                rf'$$ {a}^\circ\cdot 2={2*a}^\circ. $$ '
                rf'Теперь вычтем оба известных угла из суммы углов треугольника. '
                rf'$$ 180^\circ-({a}^\circ+{2*a}^\circ)={180-3*a}^\circ. $$')
    ratio = re.search(r'\$(\d+):(\d+):(\d+)\$', statement)
    if family == 'angle_ratio' and ratio:
        parts = tuple(map(int,ratio.groups()))
        total = sum(parts)
        largest = max(parts)
        value = Fraction(180*largest,total)
        angle = (str(value.numerator) if value.denominator == 1 else
                 rf'\frac{{{value.numerator}}}{{{value.denominator}}}')
        addition = '+'.join(map(str,parts))
        return (rf'Числа в отношении показывают, сколько равных частей приходится на каждый угол. '
                rf'Всего частей $ {addition}={total}$. '
                rf'Все части вместе дают $180^\circ$, поэтому одна часть равна $180^\circ:{total}$. '
                rf'Наибольшему углу соответствуют $ {largest}$ частей. '
                rf'$$ \frac{{180^\circ\cdot {largest}}}{{{total}}}={angle}^\circ. $$')
    return None


def statement_pattern(card):
    statement = re.sub(r'(?<![A-Za-z])\d+(?:[.,]\d+)?', '#', card['statement'])
    statement = statement.replace(r'\dfrac',r'\frac').replace('−','-')
    if card.get('triangle_practice') or card.get('geometry_number'):
        statement = re.sub(r'\b[A-Z]+\b', lambda m: 'X'*len(m[0]), statement)
    return statement


def worked_solution(card):
    angles = triangle_angle_solution(card)
    if angles:
        return angles
    if card.get('solution'):
        return card['solution']
    if card['skill_id'] == '10.4.1.s1' and card.get('geometry_number') == 16:
        statement = card['statement']
        value = re.search(r'\$([^$]+)\$', statement)
        if value:
            given = value[1]
            answer = card['answer'].replace('.', '{,}')
            if 'Радиус' in statement:
                return rf'Диаметр вдвое больше радиуса. $$d=2\cdot {given}={answer}.$$'
            reason = ('Хорда проходит через центр, поэтому она является диаметром. '
                      if 'Хорда' in statement else '')
            return reason + rf'Радиус равен половине диаметра. $$r={given}:2={answer}.$$'
    if card['skill_id'] != 'same_denominator':
        return None

    math = re.search(r'\$([^$]+)\$', card['statement'])
    if not math:
        return None
    fraction = r'\\d?frac\{(\d+)\}\{(\d+)\}'
    expression = re.sub(r'\s+', '', math[1]).replace('−', '-')
    if not re.fullmatch(rf'[+-]?{fraction}(?:[+-]{fraction})+', expression):
        return None
    terms = re.findall(rf'([+-]?){fraction}', expression)
    if len({denominator for _, _, denominator in terms}) != 1:
        return None
    numerator = ''.join(sign + value for sign, value, _ in terms)
    denominator = int(terms[0][2])
    total = sum(int(sign + value) for sign, value, _ in terms)
    answer = Fraction(total, denominator)
    result = (str(answer.numerator) if answer.denominator == 1
              else rf'\frac{{{answer.numerator}}}{{{answer.denominator}}}')
    return (r'Знаменатель сохраняем, с числителями выполняем те же действия. '
            rf'$$\frac{{{numerator}}}{{{denominator}}}=\frac{{{total}}}{{{denominator}}}={result}.$$')


def start_from_beginning(bank, number, branch, pool, target, recent, lesson_id):
    cards = [c for c in pool if c['skill_id'] == target and usable(bank,c)]
    stages = []
    intro_examples = []
    used_forms = set()
    used_examples = set()
    def inputs(card):
        return card['statement'], card.get('graph_spec'), card.get('diagram'), card.get('options')

    for level in (1, 2, 3):
        candidates = [c for c in cards if c['difficulty'] == level]
        forms = {card['id']: condition_form(card) for card in candidates}
        patterns = {card['id']: statement_pattern(card) for card in candidates}
        options = []
        for example in candidates:
            theory = practice_lesson(example)
            solution = worked_solution(example)
            if not solution and not (theory and theory.get('example')):
                continue
            form = forms[example['id']]
            pattern = patterns[example['id']]
            ordered = sorted(candidates,key=lambda task:(
                patterns[task['id']] != pattern, forms[task['id']] != form,
                task['id'] in recent, task['answer'] == example['answer']))
            chosen = []
            seen_inputs = [inputs(example)]
            for task in ordered:
                key = inputs(task)
                if key in seen_inputs:
                    continue
                chosen.append(task)
                seen_inputs.append(key)
                if len(chosen) == 3:
                    break
            repeated_example = not solution and repr(theory['example']) in used_examples
            rank = (sum(patterns[t['id']] != pattern for t in chosen),
                    sum(forms[t['id']] != form for t in chosen), repeated_example,
                    form in used_forms, not bool(theory), not bool(solution),
                    sum(t['id'] in recent for t in chosen))
            if len(chosen) == 3:
                options.append((rank, example, chosen, theory, solution))
        if not options:
            raise ValueError('Для этого уровня пока нет разбора и трёх задач для закрепления.')
        _, example, chosen, theory, solution = min(options, key=lambda option: option[0])
        used_forms.add(condition_form(example))
        intro_example = None
        if theory and theory.get('example'):
            lines = [
                line if isinstance(line,str)
                else '$$' + '{top}{operator}{bottom}={result}'.format(**line).replace(',', '{,}') + '$$'
                for line in theory['example']
            ]
            candidate = dict(title=theory['title'], text='\n'.join(lines))
            if candidate not in intro_examples:
                intro_example = candidate
        if solution:
            shown = bank.public(example,number)
            worked = dict(statement=shown['statement'], options=shown.get('options'),
                          solution=solution, steps=re.split(r'(?:\n+|(?<=\.)\s*;\s*|(?<=[.!?])\s+(?=[А-ЯЁ]))', solution), answer=example['answer'],
                          graph_spec=shown.get('graph_spec'), diagram=shown.get('diagram'))
            if intro_example is None:
                intro_example = dict(
                    title=(theory or {}).get('title',shown['skill']),
                    text='\n'.join((shown['statement'], *worked['steps'], f'Ответ — {worked["answer"]}.')),
                    graph_spec=worked['graph_spec'], diagram=worked['diagram'],
                )
            if theory:
                theory = {**theory, 'example': []}
                if example.get('triangle_family') in ('isosceles', 'foundation:isosceles'):
                    theory['steps'] = [{'action': step} for step in example['triangle_plan']]
        else:
            used_examples.add(repr(theory['example']))
            worked = None
        if intro_example:
            intro_examples.append(intro_example)
        tasks = [public_task(bank,task,number,branch,lesson_id) for task in chosen]
        stages.append(dict(theory=theory,worked=worked,task=tasks[0],tasks=tasks))
    fallback_rules = []
    if target not in TOPICS:
        checked_skills = {target}
        for card in pool:
            skill = card['skill_id']
            if skill in checked_skills:
                continue
            theory = practice_lesson(card)
            if theory and theory.get('rule'):
                checked_skills.add(skill)
                if theory['rule'] not in fallback_rules:
                    fallback_rules.append(theory['rule'])
            if len(fallback_rules) == 5:
                break
    return dict(number=number,target=cards[0]['skill'],stages=stages,
                intro=topic_intro(target,stages,fallback_rules,intro_examples))


def start(bank,number,receipts,from_beginning=False,skill_id=None):
    if skill_id is not None and (number is None or not from_beginning):
        raise ValueError('Для выбора темы укажи номер задания и начни новый урок.')
    number,branch,pool,path=select_route(bank,number,receipts)
    if skill_id is not None and skill_id not in path:
        raise ValueError('Эта тема недоступна для выбранного номера.')
    policy=bank.policy
    target,repeated=(skill_id,False) if skill_id else choose_target(bank,number,path,receipts)
    available={c['skill_id'] for c in pool if usable(bank,c)}
    prerequisite=next((p for p in policy.prerequisites_for(number,target) if p in available and p!=target),None)
    recent=list(dict.fromkeys(a['task_id'] for r in receipts if (a:=event(bank,r)) and a['number']==number))[-36:]
    lesson_id=token_hex(10)
    if from_beginning:
        return start_from_beginning(bank,number,branch,pool,target,recent,lesson_id)
    diagnostics=[]
    for sid in (prerequisite,target):
        if sid:
            card=choose_card(bank,number,branch,sid,1,recent)
            if not card:
                raise ValueError('Для диагностики нет новой карточки.')
            diagnostics.append(public_task(bank,card,number,branch,lesson_id))
            recent.append(card['id'])
    token=policy.sign(dict(purpose='adaptive_lesson',lesson_id=lesson_id,number=number,branch=branch,target=target,
                           prerequisite=prerequisite,diagnostics=[t['id'] for t in diagnostics],recent=recent[-50:]))
    return dict(token=token,number=number,diagnostics=diagnostics,target=diagnostics[-1]['skill'],repeated=repeated)


def prepare(bank,token,receipts):
    plan=bank.policy.verify(token,'adaptive_lesson')
    if not plan:
        raise ValueError('План занятия устарел. Начни новое занятие.')
    number=plan['number']
    branch=plan['branch'] if 'branch' in plan else BRANCHES.get(number)
    attempts={}
    for receipt in receipts:
        attempt=event(bank,receipt)
        if (attempt and attempt.get('lesson_id')==plan['lesson_id']
                and attempt['task_id'] in plan['diagnostics']):
            attempts.setdefault(attempt['task_id'],attempt)
    if set(attempts)!=set(plan['diagnostics']):
        raise ValueError('Сначала проверь ответ на каждую диагностическую задачу.')
    prerequisite=plan['prerequisite']
    target=plan['target']
    needs_base=bool(prerequisite and not attempts[plan['diagnostics'][0]]['correct'])
    fluent=all(a['correct'] and not a['assisted'] for a in attempts.values())
    focus=prerequisite if needs_base else target
    seen=list(plan['recent'])
    forms={condition_form(bank.cards[ident]) for ident in plan['diagnostics']}
    policy=bank.policy
    path=policy.path(number,branch)
    def take(sid,level,transfer=False,minimum=1,include_base=False):
        related=()
        if transfer:
            # A directly dependent skill is a transfer task for the same method.
            related=tuple(other for other in path if sid in policy.prerequisites_for(number,other))
        if include_base:
            related=(*related,*policy.prerequisites_for(number,sid))
        card=choose_card(bank,number,branch,sid,level,seen,forms,related,minimum)
        if card:
            seen.append(card['id'])
            forms.add(condition_form(card))
        return card

    # Reserve a new exam-level task before filling practice.
    final=take(target,3,transfer=True)
    if not final or final['difficulty']!=3:
        final=choose_card(bank,number,branch,target,3,seen,minimum=3)
        if final:
            seen.append(final['id'])
            forms.add(condition_form(final))
    if not final:
        raise ValueError('Для итоговой проверки нет нового вида задачи.')
    first=take(focus,2 if fluent else 1,transfer=True,include_base=True)
    if not first:
        first=choose_card(bank,number,branch,focus,2 if fluent else 1,seen)
        if first:
            seen.append(first['id'])
            forms.add(condition_form(first))
    if not first:
        raise ValueError('Для закрепления нет нового вида задачи.')
    theory=practice_lesson(first)
    worked=next((c for sid in (first['skill_id'],focus,target) for c in policy.pool(number,branch)
                 if usable(bank,c) and c['skill_id']==sid and c['id'] not in seen and c.get('solution')),None)
    if not theory and worked:
        theory=practice_lesson(worked)
    if worked and (not theory or not theory.get('example')):
        from .arithmetic_progression_lessons import template
        steps=[step['action'] for step in theory['steps']] if theory else (
            worked.get('geometry_plan') or ['Выдели данные и искомую величину. Проследи переходы в примере.'])
        theory=template(worked['skill'],steps,'',
                        [worked['statement'],worked['solution']],theory['rule'] if theory else
                        'Примени тот же способ к следующим заданиям.')
        if worked.get('graph_spec'):
            theory['example_graph_spec']=worked['graph_spec']
        seen.append(worked['id'])
    if not theory:
        raise ValueError('Для этого навыка пока нет разбора.')
    practice=[first]
    second=take(target,2,transfer=True,minimum=first['difficulty'],include_base=True)
    if second:
        practice.append(second)
    third=take(target,3,transfer=True,minimum=practice[-1]['difficulty'])
    if third:
        practice.append(third)
    return dict(version=3,theory=theory,fluent=fluent,needs_base=needs_base,focus=first['skill'],
                practice=[public_task(bank,c,number,branch,plan['lesson_id']) for c in practice],
                final=public_task(bank,final,number,branch,plan['lesson_id']))
