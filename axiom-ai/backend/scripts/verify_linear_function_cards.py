"""Check linear-function cards and construction workspace routing without dependencies."""
import __future__
import ast
import json
import re
from fractions import Fraction as F
from typing import Any

from verify_authored_equations import ROOT, evaluate, numbers


def expression(answer):
    text = answer.replace('$', '').replace(' ', '').replace('{,}', '.')
    assert text.startswith('y=')
    text = text[2:]
    return re.sub(r'(\d|\))x', r'\1*x', text)


def main():
    path = next((ROOT/'backend/data/kb/05_функции_и_графики').glob('5_2*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '5.2.1')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/linear_function_batch_10.json').read_text())
    # Execute the actual pure workspace-selection method without importing optional server dependencies.
    module = ast.parse((ROOT/'backend/app/skills.py').read_text())
    cls = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'SkillsService')
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_workspace_type')
    method.decorator_list = []
    scope = {'Any': Any, 're': re}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), '<workspace>', 'exec', flags=__future__.annotations.compiler_flag), scope)
    for case in cases:
        card, m = cards[case['id']], case['model']
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        k, b, mode = F(m['k']), F(m['b']), m['mode']
        for x, y in m.get('points', []):
            assert k*F(x)+b == F(y), case['id']
        if mode in ('build', 'formula'):
            expr = expression(card['answer'])
            assert all(evaluate(expr, F(x)) == k*x+b for x in (-2, 0, 3))
        else:
            expected = -b/k if mode == 'x_intercept' else b if mode == 'y_intercept' else k*F(m['x'])+b if mode == 'value' else (F(m['target'])-b)/k
            assert numbers(card['answer']) == {expected}, case['id']
        workspace = scope['_workspace_type']('5.2.1', card.get('graph_spec'), card['statement'])
        assert workspace == ('graph' if mode == 'build' else 'short')
        if card['requires_graph']:
            spec = card['graph_spec']; assert spec['type'] == 'cartesian'
            fn = next(e for e in spec['elements'] if e['kind'] == 'function')
            assert all(evaluate(fn['expr'], F(x)) == k*x+b for x in (-2, 0, 3))
            for p in (e for e in spec['elements'] if e['kind'] == 'point'):
                assert k*F(str(p['x']))+b == F(str(p['y']))
                assert spec['x_range'][0] < p['x'] < spec['x_range'][1] and spec['y_range'][0] < p['y'] < spec['y_range'][1]
        for wrong in card.get('diagnostic', {}).get('distractors', []):
            if mode in ('build', 'formula'):
                expr = expression(wrong['answer'])
                assert any(evaluate(expr, F(x)) != k*x+b for x in (-2, 0, 3))
            else:
                assert numbers(wrong['answer']) != {expected}
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 13 new cards, graph data, distractors and actual workspace routing; levels complete.')


if __name__ == '__main__':
    main()
