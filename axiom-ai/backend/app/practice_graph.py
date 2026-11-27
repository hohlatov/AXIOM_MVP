"""Export the actual practice policy as a typed graph, without student evidence."""
from collections import Counter
import hashlib
import json

from .applied_one_practice import TITLES as APPLIED_ONE_TITLES
from .applied_two_practice import TITLES as APPLIED_TWO_TITLES
from .applied_three_practice import TITLES as APPLIED_THREE_TITLES
from .applied_five_practice import TITLES as APPLIED_FIVE_TITLES
from .applied_four_practice import TITLES as APPLIED_FOUR_TITLES
from .plane_practice import ROUTE_FILES as PLANE_ROUTE_FILES
from .practice_policy import WRITTEN_PRACTICE

ROUTE_FILES = {**PLANE_ROUTE_FILES, **{n:module.ROUTE_FILE for n,module in WRITTEN_PRACTICE.items()}}


def practice_graph(cards,policy,number=6,branch=None):
    branch=policy.branch(number,branch)
    config=policy.branched_routes[number] if number in policy.branched_routes else policy.triangle_routes if number==15 else policy.inequality_routes if number==13 else policy.progression_routes if number==14 else policy.power_routes if number==8 else policy.equation_routes if number==9 else policy.probability_routes if number==10 else policy.number_line_routes if number==7 else policy.formula_routes if number==12 else policy.function_routes if number==11 else policy.routes
    pool=policy.pool(number,branch)
    index={c['skill_id']:c for c in pool}
    path=[sid for sid in policy.path(number,branch) if sid in index]
    reachable=set(path)
    while True:
        expanded=reachable|{p for sid in reachable for p in policy.prerequisites_for(number,sid) if p in index}
        if expanded==reachable:break
        reachable=expanded
    counts=Counter((c['skill_id'],c['difficulty']) for c in pool)
    levels={s:sorted(level for sid,level in counts if sid==s) for s in reachable}
    rules=config['progression'] if number in (8,9,11,12,13,14,15,*ROUTE_FILES) else policy.progression
    if number==6 and branch=='decimal':rules={**rules,**config['branches']['decimal']['progression']}
    scope=f'{number}:{branch}' if branch else str(number)
    root=f'practice_path:{scope}'
    nodes=[{'id':root,'kind':'practice_path','source_id':str(number),'title':f'Маршрут подготовки №{number}'+(' · '+config['branches'][branch]['title'] if branch else ''),'task_number':number,'rules':dict(rules),'route_version':config['version']}]
    edges=[]
    def edge(source,target,relation,**attrs):
        value={'source':source,'target':target,'relation':relation,'source_file':ROUTE_FILES[number] if number in ROUTE_FILES else 'applied_five_practice.py' if number==5 else 'applied_four_practice.py' if number==4 else 'applied_three_practice.py' if number==3 else 'applied_two_practice.py' if number==2 else 'applied_one_practice.py' if number==1 else 'triangle_practice_routes.json' if number==15 else 'inequality_practice_routes.json' if number==13 else 'progression_practice_routes.json' if number==14 else 'power_root_practice_routes.json' if number==8 else 'equation_practice_routes.json' if number==9 else 'probability_practice_routes.json' if number==10 else 'number_line_practice_routes.json' if number==7 else 'formula_practice_routes.json' if number==12 else 'function_practice_routes.json' if number==11 else 'fraction_practice_routes.json',**({'branch':branch} if branch else {}),**attrs}
        ident=hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]
        edges.append({'id':ident,**value})
    def stage(sid,level):return f'practice_level:{scope}:{sid}:{level}'
    for sid in sorted(reachable):
        for level in levels[sid]:
            description=next(x for x in config['difficulty_levels'] if x['level']==level)
            nid=stage(sid,level)
            nodes.append({'id':nid,'kind':'practice_level','source_id':f'{scope}:{sid}:{level}',
                          'title':index[sid]['skill'],'skill_id':sid,'task_number':number,'difficulty':level,
                          'level_title':description['title'],'description':description['description'],
                          'task_count':counts[sid,level],'path_position':path.index(sid)+1 if sid in path else None,'remedial_only':sid not in path})
            edge(f'skill:{sid}',nid,'has_level',task_number=number)
        for lower,higher in zip(levels[sid],levels[sid][1:]):
            edge(stage(sid,lower),stage(sid,higher),'harder',condition={'independent_successes':policy.required_successes(sid,lower,number,branch),'assisted':False,'distinct_tasks':True,'remediation_stack_empty':True},
                 rationale=f"После {policy.required_successes(sid,lower,number,branch)} самостоятельных успехов на разных заданиях — следующий уровень того же навыка.")
        for prerequisite in policy.prerequisites_for(number,sid):
            if prerequisite in reachable:
                edge(f'skill:{sid}',f'skill:{prerequisite}','diagnostic_prerequisite',diagnostic_use=True,mastery_claim=False,
                     entry_level=min(levels[prerequisite]),return_to='saved_parent_skill_and_level',
                     condition={'any_of':[{'grounded_focus_on_prerequisite':True},{'independent_failures':rules['failures_before_prerequisite_probe']}],'prerequisite_not_yet_supported':True},
                     rationale='При затруднении проверить этот навык отдельно. Связь не означает, что пробел уже подтверждён.')
    for i,sid in enumerate(path):edge(root,f'skill:{sid}','route_stage',order=i+1,task_number=number)
    for before,after in zip(path,path[1:]):
        edge(f'skill:{before}',f'skill:{after}','next_skill',rationale='Следующий этап обучения; это порядок маршрута, а не обязательная математическая зависимость.')
        edge(stage(before,max(levels[before])),stage(after,min(levels[after])),'advances_to',
             condition={'independent_successes':policy.required_successes(before,max(levels[before]),number,branch),'assisted':False,'distinct_tasks':True,'remediation_stack_empty':True},
             rationale='После закрепления сложного уровня — следующий навык с простого уровня. При временном спуске сначала вернуться к исходному навыку.')
    return {'nodes':nodes,'edges':edges,'metadata':{'number':number,'branch':branch,'route_version':config['version'],'ordered_skills':path,'entry_node':stage(path[0],min(levels[path[0]])),
             'rules':dict(rules),'stage_count':len(path),'skills_including_remediation':len(reachable),'mastery_claim':False}}


def all_practice_graphs(cards,policy):
    result=practice_graph(cards,policy)
    result['nodes'].extend(
        dict(id=f'skill:{skill}',kind='skill',source_id=skill,title=title)
        for skill,title in {**APPLIED_ONE_TITLES,**APPLIED_TWO_TITLES,**APPLIED_THREE_TITLES,**APPLIED_FOUR_TITLES,**APPLIED_FIVE_TITLES}.items()
    )
    result['metadata']['routes']=[dict(result['metadata'])]
    for branch in policy.routes['branches']:
        extra=practice_graph(cards,policy,6,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    for branch in policy.power_routes['branches']:
        extra=practice_graph(cards,policy,8,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    for branch in policy.equation_routes['branches']:
        extra=practice_graph(cards,policy,9,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    extra=practice_graph(cards,policy,10)
    result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
    result['metadata']['routes'].append(extra['metadata'])
    extra=practice_graph(cards,policy,7)
    result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
    result['metadata']['routes'].append(extra['metadata'])
    extra=practice_graph(cards,policy,11)
    result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
    result['metadata']['routes'].append(extra['metadata'])
    extra=practice_graph(cards,policy,12)
    result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
    result['metadata']['routes'].append(extra['metadata'])
    for branch in policy.progression_routes['branches']:
        extra=practice_graph(cards,policy,14,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    for branch in policy.inequality_routes['branches']:
        extra=practice_graph(cards,policy,13,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    for branch in policy.triangle_routes['branches']:
        extra=practice_graph(cards,policy,15,branch)
        result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
        result['metadata']['routes'].append(extra['metadata'])
    for number,config in policy.branched_routes.items():
        for branch in config['branches']:
            extra=practice_graph(cards,policy,number,branch)
            result['nodes'].extend(extra['nodes']);result['edges'].extend(extra['edges'])
            result['metadata']['routes'].append(extra['metadata'])
    # Preserve the exact selectable pool, including generated variants. A card's
    # target skill is a training tag, not proof that it isolates that skill.
    card_nodes = {}
    stage_ids = {n['id'] for n in result['nodes'] if n['kind'] == 'practice_level'}
    for route in result['metadata']['routes']:
        number, branch = route['number'], route['branch']
        scope = f'{number}:{branch}' if branch else str(number)
        for card in policy.pool(number, branch):
            nid = f"practice_task:{card['id']}"
            card_nodes[nid] = dict(id=nid, kind='practice_task', source_id=card['id'],
                bank_task_id=card['id'], title=card['statement'], skill_id=card['skill_id'],
                difficulty=card['difficulty'], subtopic_id=card['subtopic_id'])
            raw = dict(source=nid, target=f"practice_level:{scope}:{card['skill_id']}:{card['difficulty']}",
                relation='available_at', task_number=number, branch=branch,
                source_file='BankPractice.policy.pool', diagnostic_use=False,
                review_status='practice_target_not_isolation')
            # Only stages represented in the actual route can be selected here.
            if raw['target'] in stage_ids:
                ident = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
                result['edges'].append(dict(id=ident, **raw))
    result['nodes'].extend(card_nodes.values())
    return result
