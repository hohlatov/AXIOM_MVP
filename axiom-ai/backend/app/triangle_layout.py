"""Consistent vertex names and varied metric layouts for triangle practice."""
import math
import re

VERTICES = ('ABC', 'BCA', 'CAB', 'ACB', 'CBA', 'BAC')
ROTATIONS = (0, 67, 147, 222, 291, 35, 111, 178, 251, 324, 91, 204)
POINT_KEYS = ('vertex', 'from_', 'to', 'via')


def vary_layout(level, index, text, plan, graph, *, vertex_pattern="A-FHKLM"):
    # Pair diagrams retain their correspondence and stay side-by-side.
    pair = graph.get('type') == 'triangle_practice' and 'F' in graph['points']
    order = VERTICES[(index + level - 1) % len(VERTICES)]
    names = dict(zip('ABC', order))
    if pair:
        names.update(zip('DEF', ('DEF'['ABC'.index(v)] for v in order)))

    def rename(value):
        return re.sub(rf'(?<![A-Za-z\\])[{vertex_pattern}]+(?![A-Za-z])',
                      lambda m: ''.join(names.get(k, k) for k in m[0]), value)

    if graph['type'] == 'cartesian':
        return rename(text), [rename(step) for step in plan], {
            **graph, 'elements': [
                {**e, 'label': names.get(e['label'], e['label'])} if 'label' in e else e
                for e in graph['elements']
            ],
        }

    angle = ROTATIONS[(index + 3*(level-1)) % len(ROTATIONS)]
    if pair:
        angle = (angle % 31) - 15
    rad = math.radians(angle)
    cs, sn = math.cos(rad), math.sin(rad)

    def turn(p):
        x, y = p
        if index % 4 >= 2 and not pair:
            y = -y
        return [cs*x-sn*y, sn*x+cs*y]

    graph = {**graph, 'points': {names.get(k, k): turn(p) for k,p in graph['points'].items()}}
    for field in ('segments', 'equal_sides'):
        graph[field] = [[names.get(k,k) for k in line] for line in graph[field]]
    for field in ('angles', 'right_angles', 'bisectors', 'measures'):
        if field not in graph:
            continue
        graph[field] = [
            {k: names.get(v,v) if k in POINT_KEYS else rename(v) if k=='label' else v
             for k,v in mark.items()} for mark in graph[field]
        ]
    if graph['circle']:
        graph['circle'] = {**graph['circle'], 'center': turn(graph['circle']['center'])}
    return rename(text), [rename(step) for step in plan], graph
