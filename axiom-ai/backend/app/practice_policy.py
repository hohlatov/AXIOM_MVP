"""Adaptive routing uses signed checks, never an LLM verdict about mastery."""
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets

from . import applied_one_practice as applied_one
from . import applied_two_practice as applied_two
from . import applied_three_practice as applied_three
from . import applied_five_practice as applied_five
from . import applied_four_practice as applied_four
from . import algebra20_practice as algebra20
from . import word21_practice as word21
from . import graph22_practice as graph22
from . import geometry23_practice as geometry23
from . import proof24_practice as proof24
from . import geometry25_practice as geometry25

WRITTEN_PRACTICE = {module.NUMBER:module for module in (algebra20,word21,graph22,geometry23,proof24,geometry25)}
from .plane_practice import NUMBERS as PLANE_NUMBERS, ROUTE_FILES as PLANE_ROUTE_FILES


class PracticePolicy:
    ROUTE_VERSION=2
    def __init__(self, cards):
        self.cards=cards
        self._guided_pools={}
        from .decimal_practice import has_decimal_operand
        self.decimal_eligible={c['id'] for c in cards.values() if has_decimal_operand(c)}
        from .practice_math import number
        self.fraction_conversion_ids=set()
        for c in cards.values():
            if c['skill_id'] in ('1.3.5.s1','1.3.5.s2'):
                try:
                    if number(c['answer']).denominator!=1:self.fraction_conversion_ids.add(c['id'])
                except (ValueError,ZeroDivisionError,OverflowError,RecursionError):pass
        seed=os.getenv('AXIOM_PRACTICE_SIGNING_KEY') or os.getenv('OPENAI_API_KEY') or secrets.token_hex(32)
        self.secret=hashlib.sha256(('axiom-bank-practice-v1:'+seed).encode()).digest()
        path=Path(__file__).resolve().parents[1]/'data/diagnostics/fraction_practice_routes.json'
        self.routes=json.loads(path.read_text())
        self.power_routes=json.loads((path.parent/'power_root_practice_routes.json').read_text())
        self.equation_routes=json.loads((path.parent/'equation_practice_routes.json').read_text())
        self.probability_routes=json.loads((path.parent/'probability_practice_routes.json').read_text())
        self.formula_routes=json.loads((path.parent/'formula_practice_routes.json').read_text())
        self.function_routes=json.loads((path.parent/'function_practice_routes.json').read_text())
        self.number_line_routes=json.loads((path.parent/'number_line_practice_routes.json').read_text())
        self.progression_routes=json.loads((path.parent/'progression_practice_routes.json').read_text())
        self.inequality_routes=json.loads((path.parent/'inequality_practice_routes.json').read_text())
        self.triangle_routes=json.loads((path.parent/'triangle_practice_routes.json').read_text())
        self.plane_routes={n:json.loads((path.parent/name).read_text()) for n,name in PLANE_ROUTE_FILES.items()}
        self.written_routes={n:json.loads((path.parent/module.ROUTE_FILE).read_text())
                             for n,module in WRITTEN_PRACTICE.items()}
        self.branched_routes={applied_one.NUMBER:applied_one.ROUTE,applied_two.NUMBER:applied_two.ROUTE,applied_three.NUMBER:applied_three.ROUTE,applied_four.NUMBER:applied_four.ROUTE,applied_five.NUMBER:applied_five.ROUTE,**self.plane_routes,**self.written_routes}
        self.progression=self.routes['progression']
        self.prerequisites_for_two=applied_two.PREREQUISITES
        self.prerequisites=self.routes['prerequisites']
        self.prerequisites.update(self.power_routes['prerequisites'])
        self.prerequisites.update(self.equation_routes['prerequisites'])
        self.prerequisites.update(self.probability_routes['prerequisites'])
        self.prerequisites.update(self.number_line_routes['prerequisites'])
        self.prerequisites.update(self.function_routes['prerequisites'])
        self.prerequisites.update(self.formula_routes['prerequisites'])
        self.prerequisites.update(self.progression_routes['prerequisites'])
        self.prerequisites.update(self.inequality_routes['prerequisites'])
        self.prerequisites.update(self.triangle_routes['prerequisites'])
        for config in self.plane_routes.values():self.prerequisites.update(config['prerequisites'])
        for edge in json.loads((path.parent/'skill_links.json').read_text())['links']:
            self.prerequisites.setdefault(edge['skill_id'],[])
            if edge['prerequisite_id'] not in self.prerequisites[edge['skill_id']]:
                self.prerequisites[edge['skill_id']].append(edge['prerequisite_id'])

    def sign(self, payload):
        raw=base64.urlsafe_b64encode(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).decode()
        return raw+'.'+hmac.new(self.secret,raw.encode(),hashlib.sha256).hexdigest()

    def verify(self,token,purpose):
        try:
            if not token or len(token)>6000:return None
            raw,signature=token.rsplit('.',1)
            if not hmac.compare_digest(signature,hmac.new(self.secret,raw.encode(),hashlib.sha256).hexdigest()):return None
            payload=json.loads(base64.urlsafe_b64decode(raw))
            return payload if payload.get('purpose')==purpose else None
        except (ValueError,TypeError,UnicodeError):return None

    def evidence(self,tokens,n,branch=None):
        result=[];seen=set()
        scope_skills={c['skill_id'] for c in self.pool(n,branch)} if n==6 else set()
        for token in tokens:
            if token in seen:continue
            seen.add(token)
            event=self.verify(token,'check')
            if event and event.get('number')==n and event.get('route_version')==self.ROUTE_VERSION and event.get('task_id') in self.cards and n in self.cards[event['task_id']]['oge_task_numbers'] and (n not in (1,2,3,4,5,6,8,9,13,14,15,*WRITTEN_PRACTICE) or event.get('branch')==self.branch(n,branch) and (n!=6 or event['skill_id'] in scope_skills) or (n==6 and branch=='ordinary' and event.get('branch')=='mixed' and event['skill_id'] in self.path(n,branch)) or (n==6 and event.get('branch') is None and event['skill_id'] in self.path(n,branch))):result.append(event)
        return result

    def independent(self,events,sid):
        first={};last_seen={}
        memory=sid in self.number_line_routes['learning_path'] or sid.startswith(('oge5.','oge4.','oge3.','oge2.','1.5.','1.6.','3.1.','3.2.','9.3.','6.2.','6.3.','4.','11.2.1.','10.'))
        gap=self.power_routes['progression'].get('spaced_retry_distinct_tasks',3)
        used_attempts=set()
        for i,event in enumerate(events):
            if event['skill_id']!=sid:continue
            ident=event['task_id'];attempt=event.get('attempt_id')
            if attempt and attempt in used_attempts:continue
            if attempt:used_attempts.add(attempt)
            old=last_seen.get(ident)
            spaced=memory and attempt and old is not None and len({e['task_id'] for e in events[old+1:i] if e['task_id']!=ident and e['skill_id']==sid})>=gap
            if ident not in first or (spaced and not event['assisted']):first[ident]=event
            last_seen[ident]=i
        return [e for e in first.values() if not e['assisted']]

    def guided_sources(self,n):
        config={6:self.routes,8:self.power_routes,9:self.equation_routes,
                13:self.inequality_routes,14:self.progression_routes}.get(n)
        if config is None:return {}
        return {sid:key for key,branch in config['branches'].items() if key!='guided'
                for sid in branch['learning_path']}

    def required_successes(self,sid,level,number=None,branch=None):
        if number==6 and (branch=='decimal' or (branch=='guided' and self.guided_sources(number).get(sid)=='decimal')):return self.routes['branches']['decimal']['progression']['stage_successes'].get(str(level),2)
        override=self.power_routes['progression'].get('stage_successes',{}).get(sid,{})
        return override.get(str(level),self.progression['independent_successes'])

    def supported(self,events,sid,level=1,number=None,branch=None):
        return sum(e['correct'] and e['difficulty']>=level for e in self.independent(events,sid))>=self.required_successes(sid,level,number,branch)

    def branch(self,n,branch=None):
        if n==6:
            if branch is not None and branch not in self.routes['branches']:raise ValueError('Неизвестная ветка подготовки №6.')
            return branch
        if n in self.branched_routes:
            config=self.branched_routes[n];branch=branch or next(iter(config['branches']))
            if branch not in config['branches']:raise ValueError(f'Неизвестная ветка подготовки №{n}.')
            return branch
        if n not in (8,9,13,14,15):return None
        config=self.triangle_routes if n==15 else self.inequality_routes if n==13 else self.progression_routes if n==14 else self.power_routes if n==8 else self.equation_routes
        branch=branch or ('guided' if n==15 else 'linear' if n==13 else 'arithmetic' if n==14 else 'powers' if n==8 else 'linear')
        if branch not in config['branches']:raise ValueError(f'Неизвестная ветка подготовки №{n}.')
        return branch

    def path(self,n,branch=None):
        if n in self.branched_routes:return self.branched_routes[n]['branches'][self.branch(n,branch)]['learning_path']
        if n in (8,9,13,14,15):return (self.triangle_routes if n==15 else self.inequality_routes if n==13 else self.progression_routes if n==14 else self.power_routes if n==8 else self.equation_routes)['branches'][self.branch(n,branch)]['learning_path']
        if n==6:return self.routes['branches'][branch]['learning_path'] if branch else self.routes['learning_path']
        if n==7:return self.number_line_routes['learning_path']
        if n==12:return self.formula_routes['learning_path']
        if n==11:return self.function_routes['learning_path']
        if n==10:return self.probability_routes['learning_path']
        return list(dict.fromkeys(c['skill_id'] for c in self.cards.values() if n in c['oge_task_numbers']))

    def prerequisites_for(self,n,sid):
        if n==5:return applied_five.PREREQUISITES.get(sid,[])
        if n==4:return applied_four.PREREQUISITES.get(sid,[])
        if n==3:return applied_three.PREREQUISITES.get(sid,[])
        if n==2:return self.prerequisites_for_two.get(sid,[])
        if n in self.written_routes:
            return self.written_routes[n]['prerequisites'].get(sid,[])
        return self.prerequisites.get(sid,[])

    def pool(self,n,branch=None):
        if branch=='guided' and n in (6,8,9,13,14):
            if n not in self._guided_pools:
                sources=self.guided_sources(n)
                self._guided_pools[n]=tuple({c['id']:c for key in dict.fromkeys(sources.values())
                    for c in self.pool(n,key) if sources.get(c['skill_id'])==key}.values())
            return self._guided_pools[n]
        if n in WRITTEN_PRACTICE:
            target_skills=set(self.path(n,branch))
            reachable=set(target_skills)
            pending=list(target_skills)
            while pending:
                for parent in self.prerequisites_for(n,pending.pop()):
                    if parent not in reachable:
                        reachable.add(parent)
                        pending.append(parent)
            filters=self.written_routes[n]['branches'][self.branch(n,branch)].get('family_filters',{})
            return [c for c in self.cards.values() if n in c['oge_task_numbers'] and c['skill_id'] in reachable
                    and (c.get(WRITTEN_PRACTICE[n].CARD_FLAG) or c.get('written_practice_probe'))
                    and (c['skill_id'] not in filters or c.get('expression_family') in filters[c['skill_id']])]
        pool=[c for c in self.cards.values() if n in c['oge_task_numbers'] and (n!=8 or c.get('practice_enabled',True)) and (n!=9 or c.get('equation_practice_enabled',False))]
        if n==6:pool=[c for c in pool if not c.get('decimal_practice_only') or branch=='decimal']
        if n==6 and branch=='decimal':pool=[c for c in pool if c['id'] in self.decimal_eligible]
        if n==6 and branch=='mixed':pool=[c for c in pool if c['skill_id'] not in ('1.3.5.s1','1.3.5.s2') or c['id'] in self.fraction_conversion_ids]
        if n==10:return [c for c in pool if c.get('probability_enabled',True)]
        if n==7:return [c for c in pool if c.get('number_line_enabled',True)]
        if n not in (6,8,9,13,14,15,*self.branched_routes) or (n==6 and branch is None):return pool
        if n in PLANE_NUMBERS and not (n in (17,18,19) and self.branch(n,branch)=='guided'):
            pool=[c for c in pool if c.get('geometry_branch')==self.branch(n,branch)]
        if n==15 and self.branch(n,branch)!='guided':pool=[c for c in pool if c.get('triangle_branch')==self.branch(n,branch)]
        if n==13:pool=[c for c in pool if c.get('inequality_branch')==self.branch(n,branch)]
        available={c['skill_id'] for c in pool};reachable=set(self.path(n,branch))
        while True:
            expanded=reachable|{p for sid in reachable for p in self.prerequisites.get(sid,[]) if p in available}
            if expanded==reachable:break
            reachable=expanded
        if n==6 and branch=='mixed':reachable.difference_update({'mixed_conversion','mixed_addition','mixed_subtraction','mixed_multiplication','mixed_division'})
        return [c for c in pool if c['skill_id'] in reachable]

    def choose(self,n,requested,tokens,restart=False,branch=None):
        pool=self.pool(n,branch)
        available={c['skill_id'] for c in pool}
        events=self.evidence(tokens,n,branch)
        path=[sid for sid in self.path(n,branch) if sid in available]
        start=next((sid for sid in path if any(c['skill_id']==sid and c['difficulty']==requested for c in pool)),None)
        if restart or not events:return start,requested,[],'' 
        last=events[-1];sid=last['skill_id'];level=last['difficulty'];stack=last.get('stack',[])
        if last.get('assessment')=='partial':return sid,level,stack,'Закрепим нужную форму ответа.' if last.get('format_issue') else 'Попробуем ещё один пример с обоснованием.'
        if not last['correct']:
            focus=last.get('focus_skill_id',sid)
            failures=sum(not e['correct'] for e in self.independent(events,sid))
            candidates=[p for p in self.prerequisites_for(n,sid) if p in available and not self.supported(events,p,number=n,branch=branch)]
            if focus in candidates:
                child=focus
            elif failures>=self.progression['failures_before_prerequisite_probe'] and candidates:
                child=candidates[0]
            else:child=None
            if child and len(stack)<self.progression['max_remedial_depth'] and child not in [x['skill_id'] for x in stack]:
                return child,1,[*stack,{'skill_id':sid,'difficulty':level}], 'Проверим одно действие отдельно.'
            return sid,max(1,level-1),stack,'Попробуем более простой пример.' if level>1 else 'Закрепим это действие.'
        if last['assisted']:
            return sid,level,stack,'Попробуй похожий пример без подсказки.'
        # Two independent examples at the current level are required to advance.
        if not self.supported(events,sid,level,number=n,branch=branch):return sid,level,stack,'Закрепим это действие.'
        if stack:
            parent=stack[-1]
            return parent['skill_id'],parent['difficulty'],stack[:-1],'Вернёмся к действию, которое вызвало трудности.'
        if level<3 and any(c['skill_id']==sid and c['difficulty']==level+1 for c in pool):
            return sid,level+1,stack,'Можно попробовать сложнее.'
        # Stay in a stable learning path: a new skill begins with its simplest cards.
        remaining=path[path.index(sid)+1:] if sid in path else path
        target=next((s for s in remaining if not self.supported(events,s,3,number=n,branch=branch)),None)
        if target:
            entry=min(c['difficulty'] for c in pool if c['skill_id']==target)
            return target,entry,stack,'Перейдём к следующему навыку, начиная с простого.'
        return sid,level,stack,'Все этапы пройдены. Закрепим последний навык.'
