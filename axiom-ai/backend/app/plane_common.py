"""Общие помощники генераторов планиметрии ОГЭ 16–19: чертёж, запись чисел и добавление карточек."""
import math

import sympy as sp

R0 = 5


def on(deg, r=R0, c=(0, 0)):
    t = math.radians(deg)
    return [round(c[0] + r * math.cos(t), 4), round(c[1] + r * math.sin(t), 4)]


def figure(points, segments=(), angles=(), right=(), measures=(), arcs=(), circle=None, description=''):
    """Чертёж типа plane_figure: точки (имена с «_» не подписываются), отрезки, отметки углов, длин и дуг, окружность."""
    return dict(type='plane_figure', points=points,
                segments=[list(s) for s in segments],
                angles=[dict(vertex=v, from_=a, to=b, label=l) for v, a, b, l in angles],
                right_angles=[dict(vertex=v, from_=a, to=b) for v, a, b in right],
                measures=[dict(from_=a, to=b, label=l) for a, b, l in measures],
                arcs=[dict(start=s, end=e, label=l) for s, e, l in arcs],
                circle=dict(center=[circle[0], circle[1]], radius=round(float(circle[2]), 4)) if circle else None,
                description=description)


def dec(v):
    """Точное число в записи ответа ОГЭ: целое или конечная десятичная дробь с запятой."""
    v = sp.nsimplify(v)
    if v.is_Integer: return str(v)
    if v.is_Rational:
        q = v.q
        while q % 2 == 0: q //= 2
        while q % 5 == 0: q //= 5
        if q == 1: return (f'{float(v):.6f}'.rstrip('0').rstrip('.')).replace('.', ',')
    return str(v)


def deg(v): return f'{dec(v)}°'


def root(k, n): return rf'{k}\sqrt{{{n}}}'


def adder(cards, number, branches, branch_titles, titles, revision, plans, unit_help):
    """Функция add(sid, level, i, text, value, family, graph, spec) для генератора номера."""
    for c in cards.values(): c['oge_task_numbers'] = [n for n in c['oge_task_numbers'] if n != number]
    branch_of = {sid: b for b, stages in branches.items() for sid, _ in stages}

    def add(sid, level, i, text, value, family, graph, spec=None):
        sub = '.'.join(sid.split('.')[:3]); ident = f'kb:{sub}:P{number}-{sid.rsplit(".", 1)[-1]}-{level}-{i:02}'
        value = sp.nsimplify(value); plan = plans[family]; branch = branch_of[sid]
        cards[ident] = dict(id=ident, bank_task_id=ident, source='knowledge_bank', topic=branch_titles[branch], subtopic=titles[sid],
            subtopic_id=sub, skill_id=sid, skill=titles[sid], difficulty=level, statement=text, answer=str(value),
            solution=' '.join(plan) + f' Ответ: {dec(value)}.', requires_solution=False, requires_graph=False, graph_spec=graph,
            workspace_type='short', answer_type='number', oge_task_numbers=[number], practice_revision=revision,
            geometry_number=number, geometry_branch=branch, geometry_family=family, geometry_plan=list(plan),
            geometry_spec=spec or {}, unit_help=unit_help)
    return add


def rank(card, previous, pool):
    return (sum(c['answer'] == card['answer'] for c in previous[-6:]), sum(c.get('geometry_family') == card['geometry_family'] for c in previous[-4:]))
