"""Typed curriculum graph. Edges carry meaning and provenance, never student mastery."""
from __future__ import annotations

from collections import Counter, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from .practice_graph import ROUTE_FILES

DATA = Path(__file__).resolve().parents[1] / 'data'


@lru_cache(maxsize=1)
def dependency_links():
    links = json.loads((DATA / 'diagnostics/skill_links.json').read_text())['links']
    pilot = json.loads((DATA / 'diagnostics/rational_pilot.json').read_text())
    result = [{**link, 'provenance': 'skill_links.json'} for link in links]
    for sid, node in pilot['nodes'].items():
        for link in node['prerequisites']:
            result.append({'skill_id': sid, 'prerequisite_id': link['skill_id'],
                           'relation': link['relation'], 'scope': link['scope'],
                           'review_status': 'authored', 'provenance': 'rational_pilot.json',
                           'rationale': 'Проверка более простой основы выбранного способа в пилоте.'})
    # Preserve route prerequisites in the common graph, including dependencies
    # outside the currently selectable bank pool. Route order remains separate.
    for name,number in [('fraction_practice_routes.json',6),('power_root_practice_routes.json',8),('equation_practice_routes.json',9),('probability_practice_routes.json',10),('number_line_practice_routes.json',7),('function_practice_routes.json',11),('formula_practice_routes.json',12),('progression_practice_routes.json',14),('inequality_practice_routes.json',13),('triangle_practice_routes.json',15),*((name,n) for n,name in ROUTE_FILES.items())]:
        route=json.loads((DATA/'diagnostics'/name).read_text())
        for sid,parents in route['prerequisites'].items():
            for prerequisite in parents:
                result.append({'skill_id':sid,'prerequisite_id':prerequisite,'relation':'helpful_before',
                    'scope':f'preparation_{number}','review_status':'authored_route','diagnostic_use':True,
                    'provenance':name,'rationale':'Предварительный навык из маршрута тренировки; проверить отдельно при затруднении, не считать пробел подтверждённым.'})
    for link in json.loads((DATA/'diagnostics/preparation_skill_links.json').read_text())['links']:
        result.append({**link,'provenance':'preparation_skill_links.json'})
    # One semantic edge may be used by both the general graph and a diagnostic route.
    merged = {}
    for link in result:
        key = (link['skill_id'], link['prerequisite_id'], link['relation'])
        if key not in merged:
            merged[key] = {**link, 'contexts': [link['scope']], 'sources': [link['provenance']]}
        else:
            value = merged[key]
            value['contexts'] = list(dict.fromkeys([*value['contexts'], link['scope']]))
            value['sources'] = list(dict.fromkeys([*value['sources'], link['provenance']]))
    return list(merged.values())


class KnowledgeGraph:
    def __init__(self, topics, bank, practice=None):
        self.practice_metadata = practice.get('metadata') if practice else None
        self.nodes = {}
        self.edges = {}
        def node(kind, key, title, **attrs):
            nid = f'{kind}:{key}'
            value = dict(id=nid, kind=kind, source_id=str(key), title=title, **attrs)
            if nid in self.nodes and self.nodes[nid] != value:
                raise ValueError(f'Конфликт узлов {nid}')
            self.nodes[nid] = value
            return nid
        def edge(source, target, relation, **attrs):
            raw = dict(source=source, target=target, relation=relation, **attrs)
            eid = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
            self.edges[eid] = dict(id=eid, **raw)
        ref = {}
        for topic in topics:
            section = node('section', topic['section_id'], topic['section'])
            tid = node('topic', topic['topic_id'], topic['topic'])
            ref[topic['topic_id']] = tid
            edge(section, tid, 'contains', source_file='kb')
            for sub in topic['subtopics']:
                subid = node('subtopic', sub['subtopic_id'], sub['title'])
                ref[sub['subtopic_id']] = subid
                edge(tid, subid, 'contains', source_file='kb')
                for sk in sub['skills']:
                    sid = node('skill', sk['skill_id'], sk['title'])
                    ref[sk['skill_id']] = sid
                    edge(subid, sid, 'contains', source_file='kb')
                for category in ('examples', 'assessment_pool'):
                    for index, card in enumerate(sub.get(category, [])):
                        key = f"{sub['subtopic_id']}:{category}:{card.get('id', index)}"
                        cid = node('learning_task', key, card.get('statement', ''),
                                   category=category, difficulty=card.get('difficulty'), bank_task_id=card.get('id'))
                        edge(cid, f"skill:{card['skill_id']}", 'practices', source_file='kb')
                        isolated = card.get('diagnostic', {}).get('isolates')
                        if isolated:
                            edge(cid, f'skill:{isolated}', 'probes', source_file='kb', review_status='bank_declared')
        for topic in topics:
            for obj, key in [(topic, 'topic_id'), *[(s, 'subtopic_id') for s in topic['subtopics']]]:
                for prerequisite in obj.get('prerequisites', []):
                    edge(ref[obj[key]], ref[prerequisite], 'course_before',
                         source_file='kb.prerequisites', review_status='legacy',
                         diagnostic_use=False)
        for link in dependency_links():
            attrs = {k: v for k, v in link.items() if k not in {'skill_id', 'prerequisite_id', 'relation'}}
            edge(f"skill:{link['skill_id']}", f"skill:{link['prerequisite_id']}", link['relation'], **attrs)
        for index, group in enumerate(bank):
            tasks = group.get('tasks', [group])
            for j, task in enumerate(tasks):
                # Deferred 1–5 have no stable flat ID; namespace their block position.
                key = task.get('id') or f"block-{index}-item-{j}"
                deferred = task.get('task_number') in {1, 2, 3, 4, 5, 19}
                eid = node('exam_task', key, task.get('condition') or task.get('statement') or task.get('text', ''),
                           task_number=task.get('task_number'), mapping_status='deferred' if deferred else 'bank_tagged')
                for sid in task.get('skill_ids', []):
                    edge(eid, f'skill:{sid}', 'uses', source_file='tasks_1-25.json',
                         review_status='bank_tagged', diagnostic_use=False)
        pilot = json.loads((DATA / 'diagnostics/rational_pilot.json').read_text())
        for sid, item in pilot['nodes'].items():
            for probe in item['probes']:
                pid = node('probe', probe['id'], probe['statement'], family_id=probe['family_id'])
                edge(pid, f'skill:{sid}', 'probes', source_file='rational_pilot.json', review_status='authored')
        routes = pilot.get('method_routes', {})
        for key, route in routes.items():
            mid = node('method', key, {'factor_cancel': 'Разложение и сокращение', 'clear_denominator': 'Умножение на знаменатель', 'cancel_linear': 'Сокращение готовых множителей', 'numerator_zero': 'Нули числителя и отбор'}[key], scope='rational_equation_pilot', combination='all_of')
            for sid in route:
                edge(mid, f'skill:{sid}', 'uses', source_file='rational_pilot.json', scope='rational_equation_pilot')
        for case_id, case in pilot['cases'].items():
            for category in ('root', 'transfer'):
                raw = case[category]
                cid = node('diagnostic_task', raw['id'], raw['statement'], case_id=case_id, category=category)
                for method in dict.fromkeys(case['methods']):
                    edge(cid, f'method:{method}', 'allows_method', combination='any_of', source_file='rational_pilot.json')
        for profile in pilot.get('exam_profiles', []):
            for method in profile['methods']:
                edge(f"exam_task:{profile['task_id']}", f'method:{method}', 'allows_method',
                     combination=profile['combination'], review_status=profile['review_status'],
                     rationale=profile['rationale'], source_file='rational_pilot.json.exam_profiles')
        if practice:
            for item in practice['nodes']:self.nodes[item['id']]=item
            for item in practice['edges']:self.edges[item['id']]=item
        self.validate()
        self.adj = {nid: [] for nid in self.nodes}
        for value in self.edges.values():
            self.adj[value['source']].append(value)
            self.adj[value['target']].append(value)

    def validate(self):
        for edge in self.edges.values():
            if edge['source'] not in self.nodes or edge['target'] not in self.nodes:
                raise ValueError(f'Неизвестный узел: {edge}')
        # Hierarchy and skill dependencies are DAGs; never mix them with reverse relations.
        for relations in ({'contains'}, {'helpful_before', 'requires'}, {'next_skill'}, {'harder', 'advances_to'}, {'diagnostic_prerequisite'}):
            children = {}
            for e in self.edges.values():
                if e['relation'] in relations:
                    children.setdefault(e['source'], []).append(e['target'])
            active, done = set(), set()
            def visit(nid):
                if nid in active:
                    raise ValueError(f'Цикл графа: {nid}')
                if nid in done:
                    return
                active.add(nid)
                for child in children.get(nid, []):
                    visit(child)
                active.remove(nid)
                done.add(nid)
            for nid in self.nodes:
                visit(nid)

    def metadata(self):
        skill_ids = {e['source'] for e in self.edges.values() if e['relation'] in {'helpful_before', 'requires'}}
        return {'version': 'curriculum-graph-v2', 'practice': self.practice_metadata, 'nodes': dict(Counter(n['kind'] for n in self.nodes.values())),
                'edges': dict(Counter(e['relation'] for e in self.edges.values())),
                'skills_with_outgoing_dependencies': len(skill_ids),
                'skills_without_outgoing_dependencies': sum(n['kind'] == 'skill' and n['id'] not in skill_ids for n in self.nodes.values()),
                'mastery_claim': False,
                'policy': 'Отсутствие зависимостей означает отсутствие разметки. Связь не доказывает пробел ученика. uses — существующая разметка банка, а не проверенная Q-матрица. course_before — порядок курса, не диагностическая зависимость.'}

    def export(self):
        return {'metadata': self.metadata(), 'nodes': list(self.nodes.values()), 'edges': list(self.edges.values())}

    def neighborhood(self, nid, depth=1, relations=None, direction='both', limit=80):
        if nid not in self.nodes:
            raise KeyError(nid)
        selected, queue = {nid}, deque([(nid, 0)])
        truncated = False
        while queue:
            current, distance = queue.popleft()
            if distance >= depth:
                continue
            for edge in self.adj[current]:
                if relations and edge['relation'] not in relations:
                    continue
                outgoing = edge['source'] == current
                if direction == 'out' and not outgoing or direction == 'in' and outgoing:
                    continue
                other = edge['target'] if outgoing else edge['source']
                if other in selected:
                    continue
                if len(selected) >= limit:
                    truncated = True
                    continue
                selected.add(other)
                queue.append((other, distance + 1))
        edges = [e for e in self.edges.values() if e['source'] in selected and e['target'] in selected and (not relations or e['relation'] in relations)]
        return {'root': nid, 'nodes': [self.nodes[n] for n in sorted(selected)], 'edges': edges,
                'truncated': truncated, 'mastery_claim': False}
