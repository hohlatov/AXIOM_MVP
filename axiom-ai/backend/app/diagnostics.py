"""Replayable pilot diagnosis: observations -> prerequisite probes -> repair -> transfer.

No mastery is inferred from an exam score, an unobserved step or a prerequisite.
The server grades and replays every event; client-supplied skill states are unused.
"""
from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

PILOT_PATH = Path(__file__).resolve().parents[1] / 'data/diagnostics/rational_pilot.json'


@lru_cache(maxsize=1)
def pilot_data() -> dict[str, Any]:
    return json.loads(PILOT_PATH.read_text(encoding='utf-8'))


def skill_dependencies(skill_id: str) -> list[dict[str, str]]:
    return pilot_data()['nodes'].get(skill_id, {}).get('prerequisites', [])


class DiagnosticPilot:
    def __init__(self):
        self.data = pilot_data()
        self.nodes = self.data['nodes']
        self._validate_graph()

    def _validate_graph(self):
        active, done = set(), set()
        def visit(sid):
            if sid in active:
                raise ValueError('Цикл зависимостей навыков пилота.')
            if sid in done:
                return
            active.add(sid)
            for edge in self.nodes[sid]['prerequisites']:
                visit(edge['skill_id'])
            active.remove(sid)
            done.add(sid)
        for sid, node in self.nodes.items():
            if len(node['probes']) != 4 or len({q['id'] for q in node['probes']}) != 4:
                raise ValueError('Для навыка нужны три пробы и отдельная проверка после разбора.')
            visit(sid)
        for case in self.data['cases'].values():
            for method in case['methods']:
                if not set(self.data['method_routes'][method]) <= self.nodes.keys():
                    raise ValueError('Неизвестный навык способа решения.')

    def _advance(self, state):
        if state['parents']:
            parent = state['parents'][-1]
            siblings = [e['skill_id'] for e in self.nodes[parent]['prerequisites']
                        if state['observations'][e['skill_id']]['status'] == 'no_data']
            if siblings:
                state.update(node=siblings[0], phase='assess')
            else:
                state.update(node=state['parents'].pop(), phase='lesson')
            return
        while state['pending']:
            sid = state['pending'].pop(0)
            if state['observations'][sid]['status'] == 'no_data':
                state.update(node=sid, phase='assess')
                return
        state.update(node=None, phase='transfer')

    def _question(self, state):
        phase, sid = state['phase'], state['node']
        if phase in {'complete', 'stopped'}:
            return None
        if phase == 'method':
            return {'id': 'method', 'phase': phase, 'skill_id': None, 'family_id': 'method_choice',
                    'statement': 'Каким способом вы решали уравнение?',
                    'options': self.data['cases'][state['case_id']]['method_options'],
                    'reason': 'Для разных способов нужны разные навыки. Выбор способа не оценивается как ошибка.'}
        if phase in {'root', 'transfer'}:
            raw = self.data['cases'][state['case_id']][phase]
            return {**raw, 'id': f"{raw['id']}:{state.get('transfer_attempt', 0)}" if phase == 'transfer' else raw['id'], 'phase': phase, 'skill_id': None,
                    'reason': 'Проверим применение навыков вместе. По одному ответу не определяем причину ошибки.'}
        node = self.nodes[sid]
        if phase == 'lesson':
            return {'id': f'{sid}:lesson', 'phase': phase, 'skill_id': sid,
                    'statement': node['lesson'], 'options': [], 'family_id': sid+':instruction',
                    'reason': 'Разберём действие, на котором возникло затруднение. Затем будет новый пример.'}
        index = 3 if phase == 'recheck' else (len(state['observations'][sid]['evidence']) + state.get('probe_offsets', {}).get(sid, 0)) % 3
        raw = node['probes'][index]
        reason = 'Проверим один шаг отдельно, чтобы отличить возможные причины ошибки.'
        if state['parents']:
            parent = self.nodes[state['parents'][-1]]['title']
            reason = f'Проверим более простую основу навыка «{parent}». Ошибка в сложном действии ещё не означает пробел здесь.'
        if phase == 'recheck':
            reason = 'Проверим новый пример после разбора. Этот результат ещё не означает устойчивое освоение.'
        return {**raw, 'phase': phase, 'skill_id': sid, 'reason': reason}

    def run(self, answers: list[dict[str, Any]], version: str | None = None, analysis_context: dict[str, Any] | None = None, case_id: str | None = None) -> dict[str, Any]:
        if version is not None and version != self.data['version']:
            raise ValueError('Версия диагностики изменилась. Начните проверку заново.')
        if len(answers) > self.data['evidence_policy']['max_events']:
            raise ValueError('Слишком длинная диагностическая сессия.')
        case_id = case_id or 'difference_squares'
        if case_id not in self.data['cases']:
            raise ValueError('Неизвестный тип диагностического уравнения.')
        case = self.data['cases'][case_id]
        state = {'case_id': case_id, 'phase': 'root', 'node': None, 'pending': self.data['screening_order'].copy(), 'parents': [],
                 'observations': {sid: {'skill_id': sid, 'title': n['title'], 'status': 'no_data', 'evidence': []}
                                  for sid, n in self.nodes.items()}}
        source_analysis = None
        seeded_focus = None
        if analysis_context:
            from .written_analysis import analyze_solution
            source_analysis = analyze_solution(analysis_context['statement'], analysis_context.get('student_solution', ''), analysis_context.get('final_answer', ''))
            focus = source_analysis.get('focus_skill_id')
            first_error = source_analysis.get('first_error') or {}
            if focus in self.nodes and not first_error.get('earlier_unverified_steps'):
                method = source_analysis.get('method') or 'factor_cancel'
                state['method'] = method
                state['node'] = focus
                seeded_focus = focus
                state['probe_offsets'] = {focus: 1}  # begin with a different example from the written root case
                state['phase'] = 'assess'
                state['pending'] = self.data['method_routes'][method].copy()
                # These observations concern this written operation only. They do
                # not count as two isolated probes or mark the whole skill mastered.
                for written in source_analysis['skill_observations']:
                    sid = written['skill_id']
                    if sid in state['observations'] and written['outcome'] == 'correct' and sid != focus:
                        state['observations'][sid].update(status='observed_in_solution', evidence=[written])
                if state['pending'] and focus not in state['pending']:
                    state['pending'].insert(0, focus)
        last_feedback = None
        for event in answers:
            question = self._question(state)
            if question is None or event['question_id'] != question['id']:
                raise ValueError('История диагностики нарушена. Начните проверку заново.')
            phase, sid = state['phase'], state['node']
            answer = str(event['answer']).strip()
            if phase == 'method':
                if answer not in {'1', '2', '3'}:
                    raise ValueError('Выберите способ решения.')
                method = case['methods'][int(answer)-1]
                state['method'] = method
                state['pending'] = self.data['method_routes'][method].copy()
                self._advance(state)
                last_feedback = None
                continue
            if phase == 'lesson':
                if answer != 'continue':
                    raise ValueError('Подтвердите переход к контрольному примеру.')
                state['phase'] = 'recheck'
                last_feedback = None
                continue
            if answer not in {str(i+1) for i in range(len(question['options']))}:
                raise ValueError('Выберите один из предложенных ответов.')
            correct = answer == question['correct_option']
            # Screening feedback deliberately withholds worked solutions until the
            # diagnosis or repair stage; it cannot coach the next screening item.
            last_feedback = {'question_id': question['id'], 'correct': correct, 'phase': phase,
                             'family_id': question['family_id'], 'skill_id': question['skill_id'],
                             'assessment': 'correct' if correct else 'incorrect',
                             'verdict': 'Верно.' if correct else 'Пока неверно.',
                             'skill_observations': []}
            if phase in {'root', 'transfer', 'recheck'}:
                last_feedback['explanation'] = question['explanation'] if phase == 'recheck' or (phase == 'transfer' and not state['pending']) else ''
            if phase == 'root':
                if correct:
                    state['phase'] = 'transfer'
                else:
                    state['phase'] = 'method'
            elif phase == 'transfer':
                state['transfer_attempt'] = state.get('transfer_attempt', 0) + 1
                if not correct and state['pending']:
                    state['phase'] = 'method'
                else:
                    state.update(phase='complete' if correct else 'stopped', transfer_passed=correct, transfer_failed=not correct)
            else:
                observation = state['observations'][sid]
                evidence = {'question_id': question['id'], 'family_id': question['family_id'],
                            'correct': correct, 'after_instruction': phase == 'recheck'}
                observation['evidence'].append(evidence)
                last_feedback['skill_observations'] = [{'skill_id': sid, 'outcome': 'correct' if correct else 'incorrect',
                                                       'source': 'isolating_probe', **evidence}]
                if phase == 'recheck':
                    observation['status'] = 'recheck_passed' if correct else 'needs_practice'
                    if correct:
                        self._advance(state)
                    else:
                        state.update(phase='stopped', recommendation=sid)
                else:
                    good = sum(e['correct'] for e in observation['evidence'])
                    bad = len(observation['evidence']) - good
                    if good >= 2:
                        observation['status'] = 'supported'
                        self._advance(state)
                    elif bad >= 2:
                        observation['status'] = 'gap_supported'
                        prerequisites = [e['skill_id'] for e in self.nodes[sid]['prerequisites']
                                         if state['observations'][e['skill_id']]['status'] == 'no_data']
                        if prerequisites:
                            state['parents'].append(sid)
                            state.update(node=prerequisites[0], phase='assess')
                        else:
                            state['phase'] = 'lesson'
                    else:
                        observation['status'] = 'needs_check'
        question = self._question(state)
        if question:
            question = {k: v for k, v in question.items() if k not in {'correct_option', 'explanation'}}
        observed = [deepcopy(o) for o in state['observations'].values() if o['status'] != 'no_data']
        recommendation = self.nodes.get(state.get('recommendation', ''), {})
        summary = 'Проверка продолжается.'
        if state['phase'] == 'complete':
            summary = 'Новое рациональное уравнение решено верно. Сохранены наблюдения по проверенным действиям; устойчивое освоение требует повторения.'
        elif state.get('transfer_failed'):
            summary = 'Пробел пока не локализован достаточно точно: перенос на целое уравнение требует отдельного разбора. Проверенные ранее действия не считаются ошибочными автоматически.'
        elif state['phase'] == 'stopped':
            summary = 'После разбора действие ещё вызывает затруднение. Начните с отмеченного навыка, затем вернитесь к исходной задаче.'
        return {'version': self.data['version'], 'title': self.data['title'], 'phase': state['phase'],
                'question': question, 'last_feedback': last_feedback, 'observations': observed,
                'summary': summary, 'complete': state['phase'] == 'complete',
                'stopped': state['phase'] == 'stopped', 'transfer_passed': state.get('transfer_passed', False),
                'recommendation': ({k: recommendation[k] for k in ('skill_id', 'subtopic_id', 'title')} if recommendation else None),
                'event_count': len(answers), 'case_id': case_id, 'mastery_claim': False, 'selected_method': state.get('method'), 'source_analysis': source_analysis, 'analysis_focus_skill_id': seeded_focus}

    def catalogue(self):
        return {'version': self.data['version'], 'title': self.data['title'], 'scope': self.data['scope'],
                'evidence_policy': self.data['evidence_policy'],
                'cases': [{'id': key, 'title': value['title']} for key, value in self.data['cases'].items()],
                'nodes': [{k: node[k] for k in ('skill_id', 'title', 'topic_id', 'subtopic_id', 'prerequisites')}
                          for node in self.nodes.values()]}
