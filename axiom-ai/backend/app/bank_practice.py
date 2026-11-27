"""Number and difficulty practice drawn exclusively from authored knowledge cards."""
from .decimal_practice import add_variants as add_decimal_variants,rank as decimal_rank,REVISION as DECIMAL_REVISION
from .fraction_decimal_practice import add_variants as add_fraction_decimal, rank as joint_rank, REVISION as JOINT_REVISION
from .fraction_small_mixed import enrich as small_mixed
from .fraction_answer_policy import annotate as annotate_fractions,check as check_fraction_form,REVISION as TASK6_REVISION
from .equation_probability_lessons import equation_lesson,probability_lesson
from .fraction_lessons import for_card as fraction_lesson
from .number_line_lessons import for_card as number_line_lesson
from .formula_lessons import for_card as formula_lesson
from .formula_practice import add_variants as add_formula_variants,check as check_formula,rank as formula_rank,REVISION as TASK12_REVISION
from .function_lessons import for_card as function_lesson
from .function_practice import add_variants as add_function_variants,check as check_function,rank as function_rank,REVISION as TASK11_REVISION
from .power_lessons import for_card as power_lesson
from .progression_practice import add_variants as add_progression_variants, rank as progression_rank, REVISION as TASK14_REVISION
from .progression_lessons import for_card as progression_lesson
from .inequality_practice import add_variants as add_inequality_variants, rank as inequality_rank, REVISION as TASK13_REVISION
from .inequality_lessons import for_card as inequality_lesson
from .inequality_math import check as check_inequality
from .triangle_practice import add_variants as add_triangle_variants, check as check_triangle, rank as triangle_rank, REVISION as TASK15_REVISION
from .triangle_lessons import for_card as triangle_lesson
from . import plane_practice as plane
from .plane_practice import NUMBERS as PLANE_NUMBERS
from . import algebra20_practice as algebra20

from . import word21_practice as word21
from . import graph22_practice as graph22
from . import geometry23_practice as geometry23
from . import proof24_practice as proof24
from . import geometry25_practice as geometry25

from . import applied_one_practice as applied_one
from . import applied_two_practice as applied_two
from . import applied_three_practice as applied_three
from . import applied_five_practice as applied_five
from . import applied_four_practice as applied_four

BRANCHED_NUMBERS = (applied_one.NUMBER, applied_two.NUMBER, applied_three.NUMBER, applied_four.NUMBER, applied_five.NUMBER, *PLANE_NUMBERS, algebra20.NUMBER, word21.NUMBER, graph22.NUMBER, geometry23.NUMBER, proof24.NUMBER, geometry25.NUMBER)

from collections import Counter
from copy import deepcopy
import re
import secrets
from .student_language import student_language
from .number_line_practice import add_variants as add_number_line_variants, check as check_number_line, rank as number_line_rank, REVISION as TASK7_REVISION
from .probability_practice import add_variants as add_probability_variants, rank as probability_rank, REVISION as TASK10_REVISION
from .equation_variants import add_equation_variants
from .equation_math import check as check_equation
from .equation_sampling import enrich as enrich_equations, rank as equation_rank, case_pool as equation_case_pool, REVISION as TASK9_REVISION
from .power_root_limits import REVISION as TASK8_REVISION,rank as task8_rank

from .curriculum import oge_task_numbers
from .practice_math import canonical, number
from .practice_policy import PracticePolicy, WRITTEN_PRACTICE
from .practice_variants import add_variants
from .power_root_variants import add_power_root_variants
from .power_root_math import check as check_power_root
from .practice_hint_steps import first_error
from .practice_coach import coach, HINTS, GENERAL


def practice_lesson(card):
    return applied_five.lesson(card) or applied_four.lesson(card) or applied_three.lesson(card) or applied_two.lesson(card) or applied_one.lesson(card) or geometry25.lesson(card) or proof24.lesson(card) or geometry23.lesson(card) or graph22.lesson(card) or word21.lesson(card) or algebra20.lesson(card) or plane.lesson(card) or triangle_lesson(card) or inequality_lesson(card) or progression_lesson(card) or equation_lesson(card) or probability_lesson(card) or fraction_lesson(card) or number_line_lesson(card) or power_lesson(card) or function_lesson(card) or formula_lesson(card)


class BankPractice:
    def __init__(self, skills):
        self.skills=skills
        self.cards={}
        for topic in skills._topics:
            for sub in topic['subtopics']:
                numbers=oge_task_numbers(sub['subtopic_id'])
                if topic['topic_id'] not in ('1.2','1.3'):
                    numbers=[n for n in numbers if n!=6]
                if topic['topic_id'] not in ('1.5','1.6'):numbers=[n for n in numbers if n!=8]
                titles={s['skill_id']:s['title'] for s in sub['skills']}
                for raw in [*sub.get('assessment_pool',[]),*sub.get('examples',[])]:
                    card=skills._normalize_generated_result(raw)
                    if card.get('status',sub.get('content_status')) not in {'authored','legacy_latexified'}:continue
                    if card.get('difficulty') not in (1,2,3) or card.get('skill_id') not in titles:continue
                    if not skills._valid_generated_task(card) or skills._task_quality_issue(card):continue
                    card=deepcopy(card)
                    ident=f"kb:{sub['subtopic_id']}:{card.get('id')}"
                    if not card.get('id'):continue
                    card.update(id=ident,bank_task_id=ident,source='knowledge_bank',subtopic_id=sub['subtopic_id'],
                                topic=topic['topic'],subtopic=sub['title'],skill=titles[card['skill_id']],oge_task_numbers=numbers)
                    for key in ('statement','solution','answer'):card[key]=canonical(card.get(key,''))
                    card['requires_solution']=skills._requires_written_solution(card['statement'],card.get('requires_solution'))
                    card['graph_spec']=skills._normalize_graph_spec(card.get('graph_spec'),card['statement'])
                    card['workspace_type']=skills._workspace_type(sub['subtopic_id'],card.get('graph_spec'),card['statement'])
                    if sub['subtopic_id'].startswith('20.'):
                        card['requires_graph']=False;card['graph_spec']=None
                    self.cards[ident]=card

        add_variants(self.cards)
        add_power_root_variants(self.cards)
        add_equation_variants(self.cards)
        enrich_equations(self.cards)
        add_probability_variants(self.cards)
        add_number_line_variants(self.cards)
        add_function_variants(self.cards)
        add_formula_variants(self.cards)
        add_fraction_decimal(self.cards)
        small_mixed(self.cards)
        add_decimal_variants(self.cards)
        annotate_fractions(self.cards)
        add_progression_variants(self.cards)
        add_inequality_variants(self.cards)
        add_triangle_variants(self.cards)
        plane.add_variants(self.cards)
        for module in WRITTEN_PRACTICE.values():
            module.add_variants(self.cards)
        applied_one.add_variants(self.cards)
        applied_two.add_variants(self.cards)
        applied_three.add_variants(self.cards)
        applied_five.add_variants(self.cards)
        applied_four.add_variants(self.cards)
        self.policy=PracticePolicy(self.cards)
        for n,module in WRITTEN_PRACTICE.items():
            algebra20.add_prerequisite_probes(
                self.cards,self.policy.written_routes[n]['prerequisites'],task_number=n,
                revision=module.REVISION,stage_ids=module.TITLES,
            )

    def catalogue(self):
        counts={}
        for card in self.cards.values():
            for n in card['oge_task_numbers']:
                if n in WRITTEN_PRACTICE and (card.get('written_practice_probe') or not card.get(WRITTEN_PRACTICE[n].CARD_FLAG)):continue
                if n==10 and not card.get('probability_enabled',True):continue
                if n==8 and not card.get('practice_enabled',True):continue
                if n==9 and not card.get('equation_practice_enabled',False):continue
                counts.setdefault(n,Counter())[card['difficulty']]+=1
        numbers=[{'number':n,'levels':sorted(c),'counts':dict(c)} for n,c in sorted(counts.items())]
        for item in numbers:
            if item['number']==applied_five.NUMBER:
                item['practice_revision']=applied_five.REVISION
                item['branches']=[dict(id=key,title=title,levels=[1,2,3],stages=len(path),skill_ids=path)
                                  for key,(title,path) in applied_five.BRANCHES.items()]
            if item['number']==applied_four.NUMBER:
                item['practice_revision']=applied_four.REVISION
                item['branches']=[dict(id=key,title=title,levels=[1,2,3],stages=len(path),skill_ids=path)
                                  for key,(title,path) in applied_four.BRANCHES.items()]
            if item['number']==applied_three.NUMBER:
                item['practice_revision']=applied_three.REVISION
                item['branches']=[dict(id=key,title=title,levels=[1,2,3],stages=len(path),skill_ids=path)
                                  for key,(title,path) in applied_three.BRANCHES.items()]
            if item['number']==applied_two.NUMBER:
                item['practice_revision']=applied_two.REVISION
                item['branches']=[dict(id=key,title=title,levels=[1,2,3],stages=len(path),skill_ids=path)
                                  for key,(title,path) in applied_two.BRANCHES.items()]
            if item['number']==applied_one.NUMBER:
                item['practice_revision']=applied_one.REVISION
                item['branches']=[
                    dict(id=key,title=title,levels=[1,2,3],stages=len(skills),skill_ids=skills)
                    for key,(title,skills) in applied_one.BRANCHES.items()
                ]
            if item['number']==6:
                item['practice_revision']=TASK6_REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':sorted({c['difficulty'] for c in self.policy.pool(6,key)}),'stages':len(value['learning_path']),'skill_ids':value['learning_path'],**({'practice_revision':DECIMAL_REVISION} if key=='decimal' else {'practice_revision':JOINT_REVISION} if key=='mixed' else {})} for key,value in self.policy.routes['branches'].items()]
            if item['number']==15:
                item['practice_revision']=TASK15_REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':[1,2,3],'stages':len(value['learning_path']),'skill_ids':value['learning_path']} for key,value in self.policy.triangle_routes['branches'].items()]
            if item['number'] in WRITTEN_PRACTICE:
                n=item['number']
                item['practice_revision']=WRITTEN_PRACTICE[n].REVISION
                item['branches']=[
                    {'id':key,'title':value['title'],'levels':[1,2,3],
                     'stages':len(value['learning_path']),'skill_ids':value['learning_path']}
                    for key,value in self.policy.written_routes[n]['branches'].items()
                ]
            if item['number'] in PLANE_NUMBERS:
                item['practice_revision']=plane.practice(item['number']).REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':[1,2,3],'stages':len(value['learning_path']),'skill_ids':value['learning_path']} for key,value in self.policy.plane_routes[item['number']]['branches'].items()]
            if item['number']==13:
                item['practice_revision']=TASK13_REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':[1,2,3],'stages':len(value['learning_path']),'skill_ids':value['learning_path']} for key,value in self.policy.inequality_routes['branches'].items()]
            if item['number']==14:
                item['practice_revision']=TASK14_REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':[1,2,3],'stages':len(value['learning_path']),'skill_ids':value['learning_path']} for key,value in self.policy.progression_routes['branches'].items()]
            if item['number']==12:item['practice_revision']=TASK12_REVISION
            if item['number']==11:item['practice_revision']=TASK11_REVISION
            if item['number']==7:item['practice_revision']=TASK7_REVISION
            if item['number']==10:item['practice_revision']=TASK10_REVISION
            if item['number'] in (8,9):
                n=item['number'];config=self.policy.power_routes if n==8 else self.policy.equation_routes
                item['practice_revision']=TASK8_REVISION if n==8 else TASK9_REVISION
                item['branches']=[{'id':key,'title':value['title'],'levels':sorted({c['difficulty'] for c in self.policy.pool(n,key)}),'stages':len(value['learning_path'])} for key,value in config['branches'].items()]
        for item in numbers:
            if item['number'] in (7,10,11,12):
                item['route_title']='От простого к сложному'
            elif item['number'] in (6,8,9,13,14):
                for branch in item['branches']:
                    if branch['id']=='guided':branch['practice_revision']='guided-6-14-v1'
        return {'numbers':numbers,'source':'knowledge_bank'}

    def task(self, task_id):
        if task_id not in self.cards:raise ValueError('Карточка не найдена в банке знаний. Выбери новое задание.')
        return self.cards[task_id]

    def public(self, card, n):
        fields=('id','bank_task_id','statement','skill_id','skill','subtopic_id','subtopic','topic','difficulty',
                'source','requires_solution','requires_graph','graph_spec','workspace_type','answer_type','practice_revision','diagram','unit_help','option_graphs','practice_context')
        result={**{key:card.get(key) for key in fields},'oge_task_number':n}
        if n==11 and card.get('options'):
            result['statement']=result['statement'].split('\n\n1)')[0]
            result['options']=list(card['options'])
        if n==proof24.NUMBER and card.get('options'):
            result['options']=list(card['options'])
        if n==8:
            for key in ('statement','skill'):result[key]=student_language(result[key])
        return result

    def next(self, n, difficulty, previous_ids, receipts=None, restart=False, context_token=None,branch=None,dev_stage_id=None):
        branch=self.policy.branch(n,branch)
        eligible=self.policy.pool(n,branch)
        target,difficulty,stack,reason=self.policy.choose(n,difficulty,receipts or [],restart,branch)
        context=self.policy.verify(context_token,'context')
        current=self.cards.get(context.get('task_id')) if context else None
        if restart and current and context.get('number')==n and n in current['oge_task_numbers'] and (n not in (6,8,9,13,14,15,*BRANCHED_NUMBERS) or context.get('branch')==branch or (n==6 and context.get('branch') is None and current['skill_id'] in self.policy.path(n,branch))):
            if (n not in (7,10,11,12,13,14,15,*BRANCHED_NUMBERS) or current['skill_id'] in self.policy.path(n,branch)) and (n!=6 or branch is None or current['skill_id'] in self.policy.path(n,branch) or context.get('stack')):
                target=current['skill_id'];stack=context.get('stack',[])
            reason='Продолжим этот навык на выбранной сложности.'
        if n==9 and target=='3.2.1.s1' and not stack:target='3.2.1.s2'
        # Temporary developer navigation: choose a module without passing earlier ones.
        if dev_stage_id:
            if n not in (6,7,8,9,10,11,12,13,14,15,*BRANCHED_NUMBERS):raise ValueError(f'Тестовое переключение доступно для номеров 6–{max(15,*BRANCHED_NUMBERS)}.')
            target=dev_stage_id
            if n==8 and branch=='mixed' and ':' in target:
                target,level=target.rsplit(':',1)
                if level not in ('1','2','3'):raise ValueError('Неизвестный этап подготовки.')
                difficulty=int(level)
            if target not in self.policy.path(n,branch):raise ValueError('Модуль не относится к выбранной теме.')
            stack=[];reason='Тестовый просмотр выбранного модуля.'
        pool=[c for c in eligible if c['difficulty']==difficulty]
        if target:
            matched=[c for c in pool if c['skill_id']==target]
            if not matched:
                choices=[c for c in eligible if c['skill_id']==target]
                if choices:
                    difficulty=min({c['difficulty'] for c in choices},key=lambda x:abs(x-difficulty))
                    matched=[c for c in choices if c['difficulty']==difficulty]
            if matched:pool=matched
        if not pool:raise ValueError('Для этого номера на выбранной сложности пока нет карточек.')
        previous=[self.cards[i] for i in previous_ids if i in self.cards]
        if n==9:pool=equation_case_pool(pool,previous)
        seen=set(previous_ids)
        from json import dumps
        signature=lambda c:(c['statement'],dumps(c.get('graph_spec'),sort_keys=True),dumps(c.get('practice_context'),sort_keys=True)) if n in (1,2,3,4,5,7,11,18) else c['statement']
        seen_statements={signature(c) for c in previous}
        fresh=[c for c in pool if c['id'] not in seen and signature(c) not in seen_statements]
        candidates=fresh or [c for c in pool if not previous_ids or c['id']!=previous_ids[-1]] or pool
        # Within one skill, prefer direct calculations before applied and error-analysis cards.
        def complexity(card):
            statement=card['statement']
            applied=bool(re.search(r'ученик|исправ|ошиб|объясн|докаж|почему',statement,re.I))
            operations=len(re.findall(r'\\(?:cdot|times|div)|[+−:]|(?<![A-Za-z])-',statement))
            return applied,operations,len(statement)
        recent={ident:i for i,ident in enumerate(previous_ids)}
        fraction_mode=self.policy.guided_sources(n).get(target) if n==6 and branch=='guided' else branch
        chosen=min(candidates,key=lambda c:((recent.get(c['id'],-1) if (n in (7,8,9,10,11,12,*WRITTEN_PRACTICE) or n==6 and branch=='mixed') and not fresh else 0),(plane.rank(c,previous,pool) if n in PLANE_NUMBERS else task8_rank(c) if n==8 else equation_rank(c,previous,pool) if n==9 else triangle_rank(c,previous,pool) if n==15 else inequality_rank(c,previous,pool) if n==13 else progression_rank(c,previous,pool) if n==14 else probability_rank(c,previous,pool) if n==10 else number_line_rank(c,previous,pool) if n==7 else function_rank(c,previous,pool) if n==11 else formula_rank(c,previous,pool) if n==12 else decimal_rank(c,previous,pool) if n==6 and fraction_mode=='decimal' else joint_rank(c,previous,pool) if n==6 and fraction_mode=='mixed' else (not bool(c.get('expression_family')) if c['skill_id'] in ('order_of_operations','fraction_expression_parentheses','mixed_operations','complex_fraction_expression') else False,sum(p.get('expression_family')==c.get('expression_family') for p in previous[-3:]) if c.get('expression_family') else 0)),(bool(c.get('power_root_variant')) if n==8 else False),complexity(c),previous_ids.count(c['id']),c['id']))
        context=self.policy.sign({'purpose':'context','task_id':chosen['id'],'number':n,'stack':stack,**({'dev_stage_id':dev_stage_id} if dev_stage_id else {}),**({'branch':branch} if n in (6,8,9,13,14,15,*BRANCHED_NUMBERS) else {})})
        return {**self.public(chosen,n),**({'practice_revision':'guided-6-14-v1'} if branch=='guided' and n in (6,8,9,13,14) else {}),**({'practice_revision':DECIMAL_REVISION} if n==6 and branch=='decimal' else {'practice_revision':JOINT_REVISION} if n==6 and branch=='mixed' else {}),'context_token':context,'reason':reason,**({'practice_branch':branch} if n in (6,8,9,13,14,15,*BRANCHED_NUMBERS) else {})}

    def allowed(self,sid):
        allowed=[sid]
        for _ in range(2):
            for parent in list(allowed):
                for child in self.policy.prerequisites.get(parent,[]):
                    if child not in allowed and any(c['skill_id']==child for c in self.cards.values()):allowed.append(child)
        return allowed[:16]

    def check(self, task_id, answer, solution, context_token=None, help_token=None, assisted=False, dev_accept_correct=False):
        card=self.task(task_id)
        # Temporary developer shortcut: retain the normal signed progress receipt.
        if dev_accept_correct and not set(card['oge_task_numbers']).intersection({6,7,8,9,10,11,12,13,14,15,*BRANCHED_NUMBERS}):
            raise ValueError(f'Тестовый зачёт доступен только для заданий 6–{max(15,*BRANCHED_NUMBERS)}.')
        result={'assessment':'correct'} if dev_accept_correct else self._grade_check(task_id,answer,solution)
        correct=result.get('assessment')=='correct'
        context=self.policy.verify(context_token,'context')
        if context and context.get('task_id')!=task_id:raise ValueError('Контекст относится к другому заданию.')
        help_context=self.policy.verify(help_token,'help')
        assisted=False if dev_accept_correct else assisted or bool(help_context and help_context.get('task_id')==task_id)
        hint=({'hint':result['format_hint'],'focus_skill_id':card['skill_id'],'ai_used':False} if result.get('format_hint') else coach(self.skills,card,answer,solution,self.allowed(card['skill_id']))) if not correct else {}
        receipt=self.policy.sign({'purpose':'check','attempt_id':secrets.token_hex(12),'route_version':self.policy.ROUTE_VERSION,'branch':context.get('branch') if context else card.get('practice_branch'),'task_id':task_id,'number':context['number'] if context else card['oge_task_numbers'][0],
             **({'lesson_id':context['lesson_id']} if context and context.get('lesson_id') else {}),
             **({'developer':True} if dev_accept_correct else {}),
             'skill_id':card['skill_id'],'difficulty':card['difficulty'],'correct':correct,'assessment':result.get('assessment'),'format_issue':bool(result.get('format_hint')),'assisted':assisted,
             'focus_skill_id':hint.get('focus_skill_id',card['skill_id']), 'stack':context.get('stack',[]) if context else []})
        return {'correct':correct,'assessment':result.get('assessment','incorrect'),
             'verdict':'Верно!' if correct else result.get('format_hint') if result.get('format_hint') else result.get('verdict','Добавь обоснование.') if result.get('assessment')=='partial' else 'Пока неверно.',
             'hint':student_language(hint.get('hint')) if card['topic'] in ('Степени','Квадратные корни') else hint.get('hint'),'ai_used':hint.get('ai_used',False),'receipt':receipt,
             'help_token':self.policy.sign({'purpose':'help','task_id':task_id}) if hint else None,'assisted':assisted,
             'skill_observations':[],'mastery_claim':False,**({'lesson':practice_lesson(card)} if hint and practice_lesson(card) else {})}

    def _grade_check(self, task_id, answer, solution):
        card=self.task(task_id)
        if card.get(geometry25.CARD_FLAG):
            return algebra20.check(card,answer,solution,self._review,self.skills.enabled,matches=geometry25.answer_matches)
        if card.get(proof24.CARD_FLAG):
            return proof24.check(card,answer,solution,self._review,self.skills.enabled)
        if card.get(geometry23.CARD_FLAG):
            return algebra20.check(card,answer,solution,self._review,self.skills.enabled,matches=geometry23.answer_matches)
        if card.get(graph22.CARD_FLAG):
            return graph22.check(card,answer,solution)
        if card.get(word21.CARD_FLAG):
            return algebra20.check(card,answer,solution,self._review,self.skills.enabled,matches=word21.answer_matches)
        if card.get('algebra20_kind'):
            return algebra20.check(card,answer,solution,self._review,self.skills.enabled)
        if applied_five.NUMBER in card['oge_task_numbers']:
            return applied_five.check(card,answer)
        if applied_four.NUMBER in card['oge_task_numbers']:
            return applied_four.check(card,answer)
        if applied_three.NUMBER in card['oge_task_numbers']:
            return applied_three.check(card,answer)
        if applied_two.NUMBER in card['oge_task_numbers']:
            return applied_two.check(card,answer)
        if applied_one.NUMBER in card['oge_task_numbers']:
            return applied_one.check(card,answer)
        fraction_check=check_fraction_form(card,answer,solution)
        if fraction_check is not None:return fraction_check
        if card.get('geometry_number'):return plane.check(card,answer,solution)
        if card.get('triangle_practice'):return check_triangle(card,answer,solution)
        if card.get('inequality_practice'):return check_inequality(card,answer,solution)
        if card.get('formula_practice'):return check_formula(card,answer,solution)
        if card.get('function_practice'):return check_function(card,answer,solution)
        if card.get('number_line_plan'):return check_number_line(card,answer,solution)
        if card.get('equation_practice_enabled'):
            return check_equation(card,answer,solution)
        if card.get('answer_kind')=='fraction_classification' or (card['skill_id']=='proper_improper' and card.get('answer_type')=='text' and card['answer'] in ('правильная','неправильная')):
            normalized=re.sub(r'[«»".!]', '',answer.strip().lower())
            normalized=re.sub(r'\s+дробь$', '',normalized).strip()
            correct=normalized==card['answer']
            return {'correct':correct,'assessment':'correct' if correct else 'incorrect','verdict':'Верно!' if correct else 'Пока неверно.'}
        if card['topic'] in ('Степени','Квадратные корни'):
            checked=check_power_root(card,answer,solution)
            if checked is not None:
                if checked.get('correct') and card['requires_solution']:
                    if not solution.strip():return {'correct':False,'assessment':'partial','verdict':'Добавь объяснение решения.'}
                    return self._review(card,answer,solution)
                return checked
        # Exact scalar checks do not depend on an API key or a running cache.
        try:
            expected=number(card['answer'])
        except (ValueError,ZeroDivisionError,OverflowError,RecursionError):expected=None
        if not answer.strip() and solution.strip() and card['requires_solution']:
            return self._review(card,answer,solution)
        if expected is not None and card['workspace_type']=='short':
            try:correct=number(answer)==expected
            except (ValueError,ZeroDivisionError,OverflowError,RecursionError):correct=False
            value_matched=correct
            format_hint=None
            if correct:
                normalized=canonical(answer).strip('$ ')
                if card.get('answer_kind')=='target_denominator':
                    from .practice_hint_steps import fraction,read_expression
                    try:pair=fraction(read_expression(normalized))
                    except (ValueError,ZeroDivisionError,OverflowError,RecursionError):pair=None
                    correct=bool(pair and pair[1]==card['target_denominator'])
                    if not correct:format_hint=f"Значение дроби верное. Запиши её со знаменателем {card['target_denominator']}: умножь числитель и знаменатель на одинаковый множитель."
                elif re.search(r'смешанн',card['statement'],re.I) and 'представ' in card['statement'].lower():
                    from math import gcd
                    mixed=re.fullmatch(r'(-?\d+)\s+(\d+)\s*/\s*(\d+)',normalized) or re.fullmatch(r'(-?\d+)\s*\\(?:dfrac|frac)\{(\d+)\}\{(\d+)\}',normalized)
                    correct=bool(mixed and 0<int(mixed[2])<int(mixed[3]) and gcd(int(mixed[2]),int(mixed[3]))==1)
                    if not correct:format_hint='Запиши целую часть и правильную дробь рядом. В дробной части числитель должен быть меньше знаменателя; сократи её, если есть общий делитель.'
                elif card['skill_id']=='fraction_reduction' or re.search(r'несократим|^сократи',card['statement'],re.I):
                    from math import gcd
                    match=re.fullmatch(r'(-?\d+)\s*/\s*(\d+)',normalized)
                    latex=re.fullmatch(r'\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}',normalized)
                    pair=match or latex
                    correct=bool(re.fullmatch(r'-?\d+',normalized)) or bool(pair and gcd(*map(int,pair.groups()))==1)
                elif card['skill_id']=='1.3.5.s2':correct='/' not in normalized and 'frac' not in normalized
                elif card['skill_id']=='1.3.5.s1':correct='/' in normalized or 'frac' in normalized or expected.denominator==1
                elif card['skill_id']=='mixed_conversion':
                    if re.search(r'\d\s*\\(?:dfrac|frac)',card['answer']):
                        correct=bool(re.search(r'\d\s+(?:\d+/\d+)|\d\s*\\(?:dfrac|frac)',normalized))
                    elif 'неправильн' in card['statement'].lower():
                        correct=not bool(re.search(r'\d\s+\d+/|\d\s*\\(?:dfrac|frac)',normalized)) and ('/' in normalized or 'frac' in normalized)
            if value_matched and not correct and not format_hint:
                format_hint='Значение совпало. Проверь, в какой форме нужно записать ответ: несократимой, смешанной или десятичной дробью.'
            assessment='partial' if format_hint or (correct and card['requires_solution'] and not solution.strip()) else 'correct' if correct else 'incorrect'
            if correct and solution.strip() and first_error(solution)[0]:
                return {'correct':False,'assessment':'partial','verdict':'Ответ верный, но в записанном решении есть ошибка.'}
            # Written justification still uses the existing review service.
            if correct and card['requires_solution'] and solution.strip():return self._review(card,answer,solution)
            return {'correct':assessment=='correct','assessment':assessment,
                    'verdict':'Верно!' if assessment=='correct' else 'Добавь объяснение решения.' if assessment=='partial' else 'Пока неверно. Попробуй ещё раз или открой нужный шаг.',
                    'skill_observations':[], 'mastery_claim':False,'format_hint':format_hint}
        return self._review(card,answer,solution)

    def _review(self,card,answer,solution):
        if not self.skills.enabled:raise ValueError('Для проверки этого задания нужен подключённый AI.')
        self.skills._generated[card['id']]=deepcopy(card)
        result=self.skills.check(card['id'],answer,solution)
        return {'correct':result.get('correct',False),'assessment':result.get('assessment','incorrect'),
                'verdict':result.get('verdict','Ответ проверен.'),'skill_observations':[], 'mastery_claim':False}

    def hint(self,task_id,answer='',solution='',level=0):
        card=self.task(task_id)
        result=coach(self.skills,card,answer,solution,self.allowed(card['skill_id']),level)
        return {**result,**({'lesson':practice_lesson(card)} if practice_lesson(card) else {}),'help_token':self.policy.sign({'purpose':'help','task_id':task_id})}

    def ask(self,task_id,context_token,question,answer,solution,previous_questions,dialogue=None):
        from .practice_question import respond
        context=self.policy.verify(context_token,'context') or {}
        if context.get('task_id')!=task_id:
            raise ValueError('Задание изменилось. Открой новое задание и задай вопрос снова.')
        if not question.strip():
            raise ValueError('Напиши вопрос по заданию.')
        card=self.task(task_id)
        reply,used=respond(self.skills,card,question.strip(),answer,solution,previous_questions,practice_lesson(card),dialogue=dialogue)
        return {'reply':reply,'ai_used':used,
                'help_token':self.policy.sign({'purpose':'help','task_id':task_id}) if used else None}
