"""Materialize conservative, reproducible family links on the local exam bank.

Only skills implied by the stated question/family are linked. This is a
preparation map, not a claim that a wrong answer diagnoses every linked skill.
Numbers 1–5 and 19 are deliberately left untouched.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.exam import _task_id


def task_skills(task):
    n, family, text = task['task_number'], task['subtopic'], task['condition']
    lower = text.lower()
    if n == 6:
        return ['order_of_operations'] if 'обыкновенными' in family else ['1.3.6.s1']
    if n == 7:
        if 'Координатная' in family:
            return ['coordinate_from_position', '4.1.1.s1']
        return ['1.6.1.s2'] if '\\sqrt' in text else ['1.3.5.s4']
    if n == 8:
        return ['1.6.3.s4'] if 'корнями' in family else ['1.5.1.s1', '1.5.2.s2']
    if n == 9:
        return ['3.1.1.s1'] if family == 'Линейные уравнения' else ['3.2.2.s2']
    if n == 10:
        if 'противоположн' in lower:
            return ['9.3.1.s4']
        if any(word in lower for word in ['частот', 'по результатам', 'испытани', 'провели']):
            return ['9.3.2.s1']
        return ['9.3.1.s3']
    if n == 11:
        graph = task.get('graph') or {}
        family_type = str((graph.get('expression') or {}).get('family') or graph.get('function_type') or graph.get('family') or '')
        if 'ax^2' in text or family_type in {'quadratic', 'parabola'}:
            return ['5.3.2.s4']
        if 'kx+b' in text or family_type == 'linear':
            return ['5.2.1.s4']
        if family_type == 'inverse':
            return ['5.4.1.s4']
        return ['5.1.1.s4']
    if n == 12:
        return ['2.1.1.s1'] if family == 'Расчёты по формуле' else ['3.1.1.s1']
    if n == 13:
        if 'изображён' in lower and 'промежуток' in lower:
            return ['4.2.1.s3']
        return {'Линейные неравенства': ['4.2.1.s1'], 'Квадратные неравенства': ['11.2.1.s2'], 'Системы неравенств': ['4.2.2.s2']}[family]
    if n == 14:
        is_sum = 'сумм' in str(task.get('solution', '')).lower()
        return [('6.2.2.s2' if is_sum else '6.2.1.s2')] if family == 'Арифметическая прогрессия' else [('6.3.2.s2' if is_sum else '6.3.1.s2')]
    if n == 15:
        return {
            'Сумма углов треугольника': ['10.2.1.s1'],
            'Биссектриса': ['10.2.1.s4'], 'Углы равнобедренного треугольника': ['10.2.1.s3'],
            'Внешний угол': ['10.2.1.s2'], 'Острые углы прямоугольного треугольника': ['10.2.1.s1'],
            'Гипотенуза': ['10.2.3.s3'], 'Катет': ['10.2.3.s2'],
            'Синус угла': ['10.2.3.sin_ratio'], 'Тангенс угла': ['10.2.3.tan_ratio'],
            'Описанная окружность': ['10.2.3.circumradius'],
            'Медиана': ['10.2.3.s1'], 'Средняя линия': ['10.2.4.midline'],
            'Высота': ['10.2.1.s1'], 'Координаты': ['10.2.4.midline', '10.5.1.s1'],
        }[family]
    if n == 16:
        if family == 'Центральные и вписанные углы': return ['10.4.2.s4']
        if family == 'Касательная, хорда, секущая, радиус':
            if 'пересека' in lower and 'хорд' in lower: return ['10.4.1.chord_products']
            if 'секущ' in lower: return ['10.4.3.secant_product']
            if 'две касательн' in lower or 'касательные' in lower: return ['10.4.3.s2']
            return ['10.4.3.s1']
        return ['10.4.1.inscribed_circumscribed']
    if n == 17:
        if family == 'Параллелограмм': return ['10.3.1.s4'] if 'площад' in lower else ['10.3.1.s1']
        if family == 'Трапеция':
            return ['10.3.3.s3'] if 'площад' in lower else ['10.3.3.s2'] if 'средн' in lower else ['10.3.3.s1']
        return ['10.3.2.s3'] if 'площад' in lower else ['10.3.2.s4']
    if n == 18:
        visual = task.get('visualization') or {}; kind = visual.get('kind')
        if family == 'Средняя линия': return ['10.3.3.s2'] if kind == 'trapezoid_midline' else ['10.2.4.midline']
        if family == 'Теорема Пифагора': return ['10.2.3.s1']
        if family == 'Площади': return ['10.5.1.grid_area']
        if family == 'Расстояние между точками и от точки до прямой':
            return ['10.5.1.point_line_distance'] if kind == 'point_to_line' else ['10.5.1.s1']
        return ['10.1.1.s1'] if kind in {'axis_aligned_segment', 'figure_side_length'} else ['10.2.3.s1']
    if n == 20:
        if family == 'Системы уравнений': return ['11.1.4.s4', '11.1.4.s1']
        if family == 'Неравенства':
            return ['11.2.2.s3'] if '\\frac' in text or '\\dfrac' in text else ['11.2.1.s2']
        if '\\frac' in text or '\\dfrac' in text: return ['11.1.2.s3', '11.1.2.s1']
        return ['11.1.3.s1'] if '^4' in text or '^{4}' in text else ['3.2.2.s2']
    if n == 21:
        return {
            'Движение по прямой': ['12.1.1.s1'], 'Задачи на движение по воде': ['7.1.3.s3'],
            'Задачи на совместную работу': ['12.1.2.s2'],
            'Задачи на проценты, сплавы и смеси': ['12.1.3.s1'],
        }[family]
    if n == 22:
        if family == 'Параболы': return ['13.1.3.s4', '13.1.2.s2']
        if family == 'Гиперболы': return ['13.1.2.s4', '13.1.2.s2']
        return ['13.1.1.s4', '13.1.1.s1']
    if n == 23: return ['14.1.1.s4']
    if n == 24: return ['14.2.2.s4'] if family == 'Окружности и их элементы' else ['14.2.1.s4']
    if n == 25:
        return ['14.3.2.s4'] if family in {'Окружности', 'Комбинация многоугольников и окружностей'} else ['14.3.1.s4']
    raise ValueError((n, family))


def link_bank():
    index = {}
    for path in (BACKEND/'data/kb').rglob('*.json'):
        topic = json.loads(path.read_text())
        for sub in topic.get('subtopics', []):
            for skill in sub['skills']:
                index[skill['skill_id']] = (topic['topic_id'], sub['subtopic_id'])
    path = BACKEND/'data/tasks_1-25.json'; bank = json.loads(path.read_text()); count = 0
    for task in bank:
        if task.get('task_number') not in set(range(6,26)) - {19}: continue
        ids = list(dict.fromkeys(task_skills(task)))
        assert ids and all(sk in index for sk in ids), ids
        identity = {key: task.get(key) for key in ('subtopic', 'task_number_in_subtopic', 'graph', 'visualization', 'options', 'points', 'range', 'axis_marks')}
        task['id'] = _task_id(task['task_number'], task['condition'], json.dumps(identity, ensure_ascii=False, sort_keys=True))
        task['skill_id'] = ids[0]; task['skill_ids'] = ids
        task['topic_id'], task['subtopic_id'] = index[ids[0]]
        task['topic_ids'] = list(dict.fromkeys(index[sk][0] for sk in ids))
        task['subtopic_ids'] = list(dict.fromkeys(index[sk][1] for sk in ids))
        task['curriculum_mapping'] = {'version': 1, 'method': 'curated_family_rules', 'primary_skill_id': ids[0], 'supporting_skill_ids': ids[1:]}
        count += 1
    path.write_text(json.dumps(bank, ensure_ascii=False, indent=2)+'\n')
    print(f'Linked {count} exam tasks; numbers 1–5 and 19 unchanged.')

if __name__ == '__main__': link_bank()
