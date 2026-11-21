"""Deterministic internal snapshot: hierarchy, prerequisites and training routes."""
from collections import Counter

from .practice_graph import ROUTE_FILES

RELATIONS={
 'contains':'Раздел → тема → подтема → навык.',
 'helpful_before':'Навык → полезная предварительная основа; кандидат для проверки, а не доказанный пробел.',
 'requires':'Заявленная зависимость конкретного способа решения; учитывать её область применения.',
 'course_before':'Порядок курса из банка; не использовать как подтверждение диагностической зависимости.',
 'diagnostic_prerequisite':'Что проверить отдельно при затруднении в текущем маршруте.',
 'route_stage':'Позиция навыка в маршруте конкретной подготовки и ветки.',
 'has_level':'Уровни тренировки навыка и доступное количество карточек.',
 'harder':'Переход к следующему уровню того же навыка.',
 'next_skill':'Порядок обучения; не равен обязательной зависимости навыков.',
 'advances_to':'Переход к первому уровню следующего навыка после самостоятельных успехов.',
 'available_at':'Карточка доступна на уровне маршрута; целевой навык не означает изолирующую диагностическую пробу.',
}

def export_preparation_graph(graph,numbers=(6,8,9),include_tasks=False):
    numbers=tuple(numbers)
    selected={nid for nid,n in graph.nodes.items() if n['kind'] in ('practice_path','practice_level') and n.get('task_number') in numbers}
    declared_sources={name for number,name in [(6,'fraction_practice_routes.json'),(8,'power_root_practice_routes.json'),(9,'equation_practice_routes.json')] if number in numbers}
    if any(n in numbers for n in (6,8,9)):declared_sources.add('preparation_skill_links.json')
    if 10 in numbers:declared_sources.add('probability_practice_routes.json')
    if 7 in numbers:declared_sources.add('number_line_practice_routes.json')
    if 12 in numbers:declared_sources.add('formula_practice_routes.json')
    if 15 in numbers:declared_sources.add('triangle_practice_routes.json')
    declared_sources.update(name for n,name in ROUTE_FILES.items() if n in numbers)
    if 13 in numbers:declared_sources.add('inequality_practice_routes.json')
    if 14 in numbers:declared_sources.add('progression_practice_routes.json')
    if 11 in numbers:declared_sources.add('function_practice_routes.json')
    for edge in graph.edges.values():
        if edge['relation'] in ('helpful_before','requires') and declared_sources.intersection(edge.get('sources',[])):
            selected.update((edge['source'],edge['target']))
        if edge['source'] in selected and edge['relation']=='route_stage':selected.add(edge['target'])
        if edge['target'] in selected and edge['relation']=='has_level':selected.add(edge['source'])
    while True:
        expanded=set(selected)
        for e in graph.edges.values():
            if e['source'] in selected and e['relation'] in ('helpful_before','requires','diagnostic_prerequisite'):expanded.add(e['target'])
            if e['target'] in selected and e['relation']=='contains':expanded.add(e['source'])
        if expanded==selected:break
        selected=expanded
    if include_tasks:
        selected.update(e['source'] for e in graph.edges.values()
                        if e['relation']=='available_at' and e['target'] in selected
                        and e['task_number'] in numbers)
    nodes=sorted((graph.nodes[nid] for nid in selected),key=lambda n:n['id'])
    edges=sorted((e for e in graph.edges.values() if e['relation'] in RELATIONS and e['source'] in selected and e['target'] in selected),key=lambda e:e['id'])
    routes=[r for r in graph.practice_metadata['routes'] if r['number'] in numbers]
    return {'metadata':{'version':'preparation-graph-v1','numbers':list(numbers),
            'internal_only':True,'mastery_claim':False,'relation_semantics':RELATIONS,
            'nodes':dict(sorted(Counter(n['kind'] for n in nodes).items())),
            'edges':dict(sorted(Counter(e['relation'] for e in edges).items())),
            'routes':routes,
            'source_policy':'Generated snapshot. Edit route configs, knowledge-bank hierarchy or preparation_skill_links.json, then regenerate. No student history, answers or solutions.'},
            'nodes':nodes,'edges':edges}
