import json, math
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'tasks_1-25.json').read_text(encoding='utf-8'))


def test_task18_grid_linear_measurements_are_compact():
    for task in DATA:
        if task.get('task_number') != 18:
            continue
        v = task.get('visualization') or {}
        if v.get('type') != 'square_grid_geometry':
            continue
        kind = v.get('kind')
        points = v.get('points') or {}
        if points:
            xs = [p[0] for p in points.values()]
            ys = [p[1] for p in points.values()]
            assert max(xs) - min(xs) <= 12, (kind, task.get('task_number_in_subtopic'), 'x-span')
            assert max(ys) - min(ys) <= 12, (kind, task.get('task_number_in_subtopic'), 'y-span')
        if v.get('delta'):
            assert max(abs(x) for x in v['delta']) <= 12
        for key in ('width', 'height', 'length'):
            if isinstance(v.get(key), (int, float)):
                assert abs(v[key]) <= 12, (kind, task.get('task_number_in_subtopic'), key)
        if v.get('legs'):
            assert max(abs(x) for x in v['legs']) <= 12
        if v.get('bases'):
            assert max(abs(x) for x in v['bases']) <= 12


def test_task18_distance_answers_do_not_exceed_12():
    distance_kinds = {'two_points_distance','point_to_line','point_to_midpoint','right_triangle','rectangle_diagonal','slanted_segment','axis_aligned_segment','figure_side_length','triangle_midline','trapezoid_midline'}
    for task in DATA:
        if task.get('task_number') != 18:
            continue
        v = task.get('visualization') or {}
        if v.get('kind') in distance_kinds:
            assert float(task['answer']) <= 12, (v.get('kind'), task.get('task_number_in_subtopic'), task['answer'])
