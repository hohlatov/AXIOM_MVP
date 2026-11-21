"""Regressions in the OGE variant bank: picture-choice tasks must state the inequality; rhombus heights must be exact."""
import json
import math
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'tasks_1-25.json').read_text(encoding='utf-8'))


def test_picture_choice_tasks_state_the_inequality_and_have_four_pictures():
    tasks = [t for t in DATA if t.get('task_number') == 13 and t.get('visual_options')]
    assert len(tasks) == 18
    for t in tasks:
        assert '\\(' in t['condition'] and 'номер рисунка' in t['condition'], t['id']
        assert len(t['visual_options']) == 4 and t['options'] == [f'Рисунок {i}' for i in range(1, 5)], t['id']
        assert f"Ответ: {t['answer']}." in t['solution'] and 1 <= int(t['answer']) <= 4, t['id']


def test_rhombus_height_answers_are_side_times_sine():
    tasks = [t for t in DATA if t.get('task_number') == 17 and (t.get('visualization') or {}).get('mode') == 'height_from_side_angle']
    assert tasks
    for t in tasks:
        v = t['visualization']
        assert abs(float(t['answer']) - v['side'] * math.sin(math.radians(v['angle']))) < 1e-3, t['condition']
