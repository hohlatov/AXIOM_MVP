"""Replayable, server-graded task 6 diagnosis; source tags never imply gaps."""
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import re

from .task6_lessons import build_lesson

DATA = Path(__file__).resolve().parents[1] / 'data'
METHOD_NAMES = {'common_denominator': 'Общий знаменатель', 'exact_decimals': 'Точные десятичные дроби',
                'reciprocal': 'Умножение на обратную дробь', 'improper': 'Неправильные дроби',
                'place_value': 'Сложение по разрядам', 'multiply_then_divide': 'Сначала умножение, затем деление',
                'ordinary_fractions': 'Перевод в обыкновенные дроби'}


def rational(text):
    text = text.strip().replace(',', '.').replace('−', '-')
    if len(text) > 100 or not re.fullmatch(r'-?\d+(?:\.\d+)?(?:/[1-9]\d*)?', text):
        raise ValueError('Введите число или дробь a/b без округления.')
    return Fraction(text)


class Task6Diagnostics:
    def __init__(self):
        self.data = json.loads((DATA / 'diagnostics/task6_profiles.json').read_text())
        self.probes = {q['id']: q for q in self.data['probes']}
        self.checks = self.data['skill_checks']
        self.profiles = {p['source_task_id']: p for p in self.data['profiles'] if p['source_task_id']}
        self.skills = {}
        for path in (DATA / 'kb').rglob('*.json'):
            for sub in json.loads(path.read_text()).get('subtopics', []):
                for skill in sub['skills']:
                    self.skills[skill['skill_id']] = {**skill, 'subtopic_id': sub['subtopic_id']}
        links = json.loads((DATA / 'diagnostics/skill_links.json').read_text())['links']
        self.dependencies = {sid: list(dict.fromkeys(e['prerequisite_id'] for e in links
            if e['skill_id'] == sid and e['prerequisite_id'] in self.checks)) for sid in self.checks}
        # Validate the restricted diagnostic graph before replay can follow it.
        active, done = set(), set()
        def visit(sid):
            if sid in active:
                raise ValueError('Цикл диагностических зависимостей №6.')
            if sid in done:
                return
            active.add(sid)
            for child in self.dependencies[sid]:
                visit(child)
            active.remove(sid)
            done.add(sid)
        for sid in self.checks:
            visit(sid)

    def catalogue(self):
        return {'version': self.data['version'], 'task_ids': list(self.profiles),
                'routes': {tid: self._route(profile['methods'][0]) for tid, profile in self.profiles.items()},
                'mastery_claim': False}

    def _route(self, method):
        return [{'index': i, 'title': self.skills[step['skill_id']]['title'],
                 'expression': '; '.join(part.split('=')[0].strip() for part in step['expression'].split(';')), 'skill_id': step['skill_id']}
                for i, step in enumerate(method['steps'])]

    def step_lessons(self, task_id):
        if task_id not in self.profiles:
            raise ValueError('Для этого задания разбор пока не подготовлен.')
        method = self.profiles[task_id]['methods'][0]
        steps = []
        operations = {'common_denominator': 'equivalent', 'mixed_conversion': 'mixed',
                      'fraction_division': 'divide', 'different_denominators': 'add',
                      '1.3.3.s1': 'add', '1.3.4.s1': 'multiply', '1.3.4.s2': 'divide'}
        for index, step in enumerate(method['steps']):
            sid, expression = step['skill_id'], step['expression']
            operation = operations[sid]
            if sid == 'common_denominator':
                operands = [part.split('=')[0].strip() for part in expression.split(';')]
            else:
                if ' - ' in expression:
                    operation = 'subtract'
                operands = [part.strip(' ()') for part in re.split(r'\s[+*: /-]\s', expression)]
            verification = {'operation': operation, 'operands': operands}
            if 'denominator' in step:
                verification['denominator'] = step['denominator']
            probe = {'verification': verification, 'expected': step.get('expected_numerators', [step.get('expected')])}
            titles = {'common_denominator': 'Привести к общему знаменателю',
                      'different_denominators': 'Вычесть дроби' if operation == 'subtract' else 'Сложить дроби',
                      'mixed_conversion': 'Перевести смешанное число в дробь',
                      'fraction_division': 'Разделить дроби', '1.3.3.s1': 'Сложить десятичные дроби',
                      '1.3.4.s1': 'Умножить десятичные дроби', '1.3.4.s2': 'Разделить десятичные дроби'}
            steps.append({'index': index, 'title': titles[sid],
                          'explanation': build_lesson(sid, probe)})
        return {'steps': steps, 'mastery_claim': False}

    def _grade(self, probe, answer):
        kind, expected = probe['answer_type'], probe['expected']
        if kind == 'ordered_integers':
            parts = answer.split(';')
            if len(parts) != 2 or any(not re.fullmatch(r'-?\d+', x.strip()) for x in parts):
                raise ValueError('Введите два целых числителя через точку с запятой.')
            return [int(x) for x in parts] == [int(x) for x in expected]
        value = rational(answer)
        if kind == 'fraction_with_denominator':
            return '/' in answer and answer.split('/')[-1].strip() == str(probe['verification']['denominator']) and value == Fraction(expected[0])
        if kind == 'reduced_fraction':
            normalized = answer.strip().replace('−', '-')
            return normalized == str(value) and '/' in normalized and value == Fraction(expected[0])
        if kind == 'decimal_exact' and '/' in answer:
            return False
        return value == Fraction(expected[0])

    def _lesson(self, sid, pid):
        return build_lesson(sid, self.probes[pid])

    def _operation_rule(self, sid):
        raw = self.probes[self.checks[sid]['diagnostic_probe_ids'][0]]
        a, b = map(Fraction, raw['verification']['operands'])
        if sid == 'fraction_division':
            return {'statement': f'Чтобы разделить {a} на {b}, на какую дробь нужно умножить {a}? Запиши эту дробь.',
                    'answer_type': 'rational', 'expected': [str(1 / b)]}
        return {'statement': f'В произведении {a} × {b} найди числитель и знаменатель до сокращения. Какие два числа получатся? Запиши их через ;.',
                'answer_type': 'ordered_integers', 'expected': [str(a.numerator * b.numerator), str(a.denominator * b.denominator)]}

    def run(self, task_id, answers, version=None, source_answer='', source_solution='', source_assisted=False, analysis_seed=None, automatic=False):
        if task_id not in self.profiles:
            raise ValueError('Для этого задания №6 маршрут пока не размечен.')
        if version is not None and version != self.data['version']:
            raise ValueError('Версия диагностики изменилась. Начните заново.')
        if len(answers) > 100:
            raise ValueError('Превышена длина диагностической сессии.')
        profile = self.profiles[task_id]
        state = {'phase': 'method', 'method': None, 'node': None, 'stack': [], 'observations': {}, 'variant': {}, 'feedback': None, 'lesson_probes': {}, 'lesson_examples': {}}
        def probe_ids(sid):
            checks = self.checks[sid]
            prefix = 'subtraction_' if state['variant'].get(sid) == 'subtract' else ''
            return checks[prefix+'probe_ids'] if prefix else checks['diagnostic_probe_ids']
        def recheck_id(sid):
            checks = self.checks[sid]
            return checks['subtraction_after_instruction_probe_id'] if state['variant'].get(sid) == 'subtract' else checks['after_instruction_probe_id']
        def start(sid):
            if sid == 'same_denominator' and state['variant'].get('different_denominators') == 'subtract':
                state['variant'][sid] = 'subtract'
            state['node'], state['phase'] = sid, ('rule' if automatic and sid in {'fraction_multiplication', 'fraction_division'} else 'assess')
            state['observations'].setdefault(sid, {'skill_id': sid, 'title': self.skills[sid]['title'], 'status': 'no_data', 'evidence': []})
        def advance():
            if state['stack']:
                parent = state['stack'][-1]
                # Adding equal denominators does not establish the missing
                # conversion step. Check it before repairing the whole action.
                if automatic and parent == 'different_denominators' and 'common_denominator' not in state['observations']:
                    start('common_denominator')
                    return
                state['node'], state['phase'] = state['stack'].pop(), 'lesson'
            else:
                pending = next((step for step in state['method']['steps']
                                if step['skill_id'] not in state['observations']), None) if automatic else None
                if pending:
                    if pending['skill_id'] == 'different_denominators' and ' - ' in pending['expression']:
                        state['variant']['different_denominators'] = 'subtract'
                    start(pending['skill_id'])
                else:
                    state['phase'] = 'return'
        def question():
            phase, sid = state['phase'], state['node']
            if phase in {'return', 'stopped'}:
                return None
            if phase == 'method':
                return {'id': 'task6:method', 'phase': phase, 'statement': 'Как вы пытались вычислить выражение?',
                        'options': [{'value': m['id'], 'label': METHOD_NAMES[m['id']]} for m in profile['methods']],
                        'reason': 'Выбор способа определяет проверки. Другие способы проходить не нужно.'}
            if phase == 'focus':
                steps = state['method']['steps']
                return {'id': 'task6:focus', 'phase': phase, 'statement': 'На каком действии возникло затруднение?',
                        'options': [{'value': str(i), 'label': self.skills[s['skill_id']]['title']} for i, s in enumerate(steps)] + [{'value': 'unsure', 'label': 'Не знаю, с чего начать'}],
                        'reason': 'Ваш выбор — гипотеза. Проверим действие отдельно.'}
            if phase == 'rule':
                raw = self._operation_rule(sid)
                return {'id': f'task6:{sid}:rule', 'phase': phase, 'skill_id': sid, 'family_id': f'{sid}:operation_rule',
                        'statement': raw['statement'], 'input_hint': 'Два числа через ;' if raw['answer_type'] == 'ordered_integers' else 'Дробь a/b'}
            if phase == 'lesson':
                pid = state['lesson_probes'].get(sid, probe_ids(sid)[0])
                return {'id': f'task6:{sid}:lesson', 'phase': phase, 'skill_id': sid,
                        'example_statement': state['lesson_examples'].get(sid, self.probes[pid]['statement']),
                        'statement': self._lesson(sid, pid), 'reason': 'Разберём это действие и попробуем новый пример.'}
            obs = state['observations'][sid]
            pid = recheck_id(sid) if phase == 'recheck' else probe_ids(sid)[len(obs['evidence'])]
            raw = self.probes[pid]
            hint = 'Два числителя через ;' if raw['answer_type'] == 'ordered_integers' else 'Точная десятичная запись' if raw['answer_type'] == 'decimal_exact' else 'Число или дробь a/b'
            return {'id': pid, 'phase': phase, 'skill_id': sid, 'family_id': raw['family_id'], 'statement': raw['statement'],
                    'input_hint': hint, 'reason': 'Новый пример после объяснения; он не доказывает устойчивое освоение.' if phase == 'recheck' else 'Проверяем одно действие. Неверный ответ не означает пробел во всей теме.'}
        if analysis_seed is not None:
            # This internal seed must come from the server-verified analysis token.
            method = next((m for m in profile['methods'] if m['id'] == analysis_seed.get('method_id')), None)
            index = analysis_seed.get('step_index')
            if method is None or type(index) is not int or not 0 <= index < len(method['steps']):
                raise ValueError('Неизвестный шаг анализа.')
            state['method'] = method
            step = method['steps'][index]
            sid = step['skill_id']
            if sid == 'different_denominators' and ' - ' in step['expression']:
                state['variant'][sid] = 'subtract'
            if automatic and not analysis_seed.get('explicit_focus') and any(s['skill_id'] == 'mixed_conversion' for s in method['steps']):
                sid = 'mixed_conversion'
            start(sid)
            if analysis_seed.get('after_explanation'):
                state['phase'] = 'recheck'
        for event in answers:
            q = question()
            if q is None or event['question_id'] != q['id']:
                raise ValueError('Нарушена последовательность диагностики.')
            answer = event['answer'].strip()
            state['feedback'] = None
            if q['phase'] in {'method', 'focus'}:
                if answer not in {o['value'] for o in q['options']}:
                    raise ValueError('Выберите предложенный вариант.')
                if q['phase'] == 'method':
                    state['method'] = next(m for m in profile['methods'] if m['id'] == answer)
                    state['phase'] = 'focus'
                else:
                    step = state['method']['steps'][0 if answer == 'unsure' else int(answer)]
                    sid = step['skill_id']
                    if sid == 'different_denominators' and ' - ' in step['expression']:
                        state['variant'][sid] = 'subtract'
                    start(sid)
                continue
            if q['phase'] == 'lesson':
                if answer != 'continue':
                    raise ValueError('Подтвердите переход к новому примеру.')
                state['phase'] = 'recheck'
                continue
            sid = state['node']
            if q['phase'] in {'assess', 'recheck', 'rule'}:
                state['lesson_examples'][sid] = q['statement']
                if q['id'] in self.probes:
                    state['lesson_probes'][sid] = q['id']
            if answer == '__help__' and q['phase'] in {'assess', 'recheck', 'rule'}:
                # Asking for an explanation is not an incorrect answer.
                state['phase'] = 'lesson'
                continue
            if q['phase'] == 'rule':
                correct = self._grade(self._operation_rule(sid), answer)
                obs = state['observations'][sid]
                obs.setdefault('rule_evidence', []).append({'question_id': q['id'], 'correct': correct, 'source': 'operation_rule'})
                obs['status'] = 'needs_check'
                state['feedback'] = {'question_id': q['id'], 'skill_id': sid, 'phase': 'rule', 'family_id': q['family_id'],
                    'correct': correct, 'verdict': 'Верно.' if correct else 'Разберём правило.', 'skill_observations': []}
                state['phase'] = 'assess' if correct else 'lesson'
                continue
            correct = self._grade(self.probes[q['id']], answer)
            evidence = {'question_id': q['id'], 'family_id': q['family_id'], 'correct': correct,
                        'after_instruction': q['phase'] == 'recheck', 'assisted': bool(event.get('hint_used')), 'answer': answer}
            obs = state['observations'][sid]
            obs['evidence'].append(evidence)
            state['feedback'] = {'question_id': q['id'], 'skill_id': sid, 'phase': q['phase'], 'family_id': q['family_id'],
                                 'correct': correct, 'assisted': bool(event.get('hint_used')), 'verdict': 'Верно.' if correct else 'Пока неверно.',
                                 'skill_observations': [{'skill_id': sid, 'outcome': 'correct' if correct else 'incorrect', **evidence}]}
            if q['phase'] == 'recheck':
                obs['status'] = 'recheck_passed' if correct else 'needs_practice'
                if correct:
                    advance()
                else:
                    state['phase'] = 'stopped'
            elif len(obs['evidence']) == 1:
                obs['status'] = 'needs_check'
            elif all(e['correct'] and not e.get('assisted') for e in obs['evidence']):
                obs['status'] = 'supported'
                if state['stack']:
                    advance()
                elif automatic:
                    pending = next((s['skill_id'] for s in state['method']['steps']
                                    if s['skill_id'] not in state['observations']), None)
                    if pending:
                        if pending == 'different_denominators' and any(s['skill_id'] == pending and ' - ' in s['expression'] for s in state['method']['steps']):
                            state['variant'][pending] = 'subtract'
                        start(pending)
                    else:
                        state['phase'] = 'return'
                else:
                    state['phase'] = 'stopped'  # the source error remains unexplained
            elif not any(e['correct'] for e in obs['evidence']):
                obs['status'] = 'gap_supported'
                prerequisites = self.dependencies[sid]
                if automatic and sid == 'different_denominators':
                    # Separate addition itself from the conversion operation.
                    prerequisites = sorted(prerequisites, key=lambda c: c != 'same_denominator')
                child = next((c for c in prerequisites if c not in state['observations']), None)
                if child:
                    state['stack'].append(sid)
                    start(child)
                else:
                    state['phase'] = 'lesson'
            else:
                obs['status'] = 'inconclusive'
                state['phase'] = 'lesson' if automatic else 'stopped'
        phase = state['phase']
        current = state['observations'].get(state['node'], {})
        recommendation = self.skills.get(state['node']) if phase == 'stopped' and current.get('status') == 'needs_practice' else None
        summary = 'Проверка продолжается.'
        if phase == 'return':
            summary = 'Действие проверено после разбора. Вернитесь к исходному заданию и примените его самостоятельно; остальные навыки ещё не оценены.'
        elif phase == 'stopped':
            summary = 'После разбора действие требует дополнительной практики.' if recommendation else 'Причина исходного затруднения пока не подтверждена. Проверенные действия не считаются отсутствующими. Нужен разбор другого шага или порядка действий.'
        route = self._route(state['method']) if state['method'] else []
        root_skill = state['stack'][0] if state['stack'] else state['node']
        active_step = next((step['index'] for step in route if step['skill_id'] == root_skill), None)
        q = question()
        if q and state['node']:
            hints = {
                'mixed_conversion': 'Начни с целой части: умножь её на знаменатель. Затем вспомни про числитель.',
                'common_denominator': 'Раздели новый знаменатель на старый. На полученное число умножь числитель.',
                'equivalent_fractions': 'Числитель и знаменатель нужно умножить на одно и то же число.',
                'different_denominators': 'Сначала сделай знаменатели одинаковыми. Только потом выполни действие с числителями.',
                'same_denominator': 'Знаменатели уже одинаковые. Меняй только числитель.',
                'fraction_multiplication': 'Умножь верхние числа между собой, а нижние — между собой.',
                'fraction_division': 'Первую дробь оставь, вторую переверни. Теперь можно умножать.',
                '1.3.3.s1': 'Запиши запятую под запятой и складывай справа налево. Не забудь про перенос десятка.',
                '1.3.3.s2': 'Запиши запятую под запятой. Если сверху цифра меньше, займи единицу слева.',
                '1.3.4.s1': 'Сначала умножь без запятых. Затем посчитай все знаки после запятой в обоих числах.',
                '1.3.4.s2': 'Сделай делитель целым. Первое число увеличь во столько же раз.',
                '1.3.5.s1': 'Посчитай знаки после запятой: они подскажут, поставить в знаменатель 10, 100 или 1000.',
                '1.3.5.s2': 'Попробуй получить в знаменателе 10, 100 или 1000, умножив обе части дроби одинаково.',
            }
            q['hint'] = hints.get(state['node'], 'Выполни одно действие за раз.')
            q['skill_title'] = self.skills[state['node']]['title']
        context = {'steps': [{**step, 'status': state['observations'].get(step['skill_id'], {}).get('status', 'no_data')}
                             for step in route], 'active_step': active_step,
                   'prerequisite': bool(state['stack'])}
        return {'version': self.data['version'], 'phase': phase, 'question': q, 'route': context, 'last_feedback': state['feedback'],
                'observations': deepcopy(list(state['observations'].values())), 'recommendation': recommendation,
                'complete': phase == 'return', 'stopped': phase == 'stopped', 'summary': summary,
                'source_task_id': task_id, 'source_attempt': {'answer': source_answer, 'solution': source_solution, 'assisted': source_assisted},
                'selected_method': state['method']['id'] if state['method'] else None,
                'analysis_guided': analysis_seed is not None, 'mastery_claim': False}
