"""Входная диагностика: при первом входе оценивает уровень ученика по номерам 6–19 первой части ОГЭ.

Для каждого номера сначала даётся базовое задание ОГЭ из банка. Если оно решено, второе задание того же номера
другого типа проверяет устойчивость. Если нет — лёгкая карточка из начальных этапов «Отработки навыков» показывает,
есть ли основа темы. Получается 1–2 задания на номер, до 28 заданий (~20–25 минут).

Сервер не хранит сессию: клиент присылает сид и историю ответов, сервер воспроизводит выбор заданий и проверку.
Правильные ответы и решения клиенту не отдаются. Итог — предварительная оценка, а не освоение навыка
(mastery_claim=False): по одному-двум заданиям на номер уверенно судить нельзя, оценка уточняется в тренировке.
"""
from __future__ import annotations

import math
import random
import secrets
from typing import Any

from .bank_practice import BankPractice
from .exam import check_task_answer, public_standalone_task, standalone_variants

VERSION = 'placement-v1'
NUMBERS = tuple(range(6, 20))
MAX_EVENTS = 2 * len(NUMBERS)
SKIP = ''                                     # «Не знаю» — честнее, чем угадывать; считается как нерешённое
NUMBER_TITLES = {
    6: 'Вычисления с дробями', 7: 'Числа на координатной прямой', 8: 'Степени и корни', 9: 'Уравнения',
    10: 'Вероятность', 11: 'Графики функций', 12: 'Расчёты по формулам', 13: 'Неравенства', 14: 'Последовательности и прогрессии',
    15: 'Треугольники', 16: 'Окружность', 17: 'Четырёхугольники', 18: 'Фигуры на клетчатой бумаге', 19: 'Верные и неверные утверждения',
}
GEOMETRY = (15, 16, 17, 18, 19)
STATUSES = {
    'strong': dict(title='Уверенно', note='Решены оба задания номера.', probability=0.95),
    'basic': dict(title='Нестабильно', note='Одно задание номера решено, другое — нет: тип задания влияет на результат.', probability=0.7),
    'partial': dict(title='Основа есть', note='Задание ОГЭ не получилось, но более простое задание по теме решено.', probability=0.35),
    'gap': dict(title='Начать с основ', note='Не получилось ни задание ОГЭ, ни простое задание по теме.', probability=0.1),
    'not_checked': dict(title='Не проверено', note='Диагностика завершена до этого номера.', probability=None),
}
LEVELS = ((0.8, 'high', 'Высокий'), (0.6, 'good', 'Хороший'), (0.35, 'basic', 'Базовый'), (0.0, 'start', 'Начальный'))
STEP_REASONS = {
    'oge1': 'Задание в формате ОГЭ.',
    'oge2': 'Ещё одно задание этого номера — другого типа.',
    'probe': 'Более простое задание по той же теме: проверим основу.',
}


class _NeedsReview(Exception):
    pass


class _DeterministicBank:
    """Проверка карточки банка без обращения к ИИ: там, где нужна рецензия решения, ответ не засчитывается.

    Общий объект банка не меняется (параллельные проверки в «Отработке навыков» не затрагиваются).
    """

    def __init__(self, bank: BankPractice):
        self.task, self.skills = bank.task, bank.skills

    def _review(self, *args, **kwargs):
        raise _NeedsReview

    def correct(self, card_id: str, answer: str) -> bool:
        try:
            return bool(BankPractice._grade_check(self, card_id, answer, '').get('correct'))
        except (_NeedsReview, ValueError, ArithmeticError, RecursionError, TypeError, KeyError):
            return False


def _answer_text(value: Any) -> str:
    return str(value).strip()


class PlacementDiagnostic:
    def __init__(self, raw_tasks: list[dict[str, Any]], bank: BankPractice):
        self.bank = bank
        self.checker = _DeterministicBank(bank)
        self.oge: dict[int, list[dict[str, Any]]] = {}
        self.private: dict[str, dict[str, Any]] = {}
        for n, variants in standalone_variants(raw_tasks).items():
            if n not in NUMBERS: continue
            usable = []
            for task in variants:
                public, stored = public_standalone_task(task)
                # Только задания, которые проверка ОГЭ гарантированно принимает по эталонному ответу.
                if task.get('answer') in (None, '') or not check_task_answer(stored, _answer_text(task['answer'])):
                    continue
                if check_task_answer(stored, '123456789'): continue
                self.private[public['id']] = stored
                usable.append(public)
            self.oge[n] = usable
        self.probes = {n: self._probe_pool(n) for n in NUMBERS}
        missing = [n for n in NUMBERS if not self.oge.get(n)]
        if missing:
            raise ValueError(f'Нет заданий ОГЭ для входной диагностики: {missing}')

    def _probe_pool(self, n: int) -> list[dict[str, Any]]:
        """Лёгкие карточки первых этапов маршрута номера, которые проверяются без ИИ."""
        policy = self.bank.policy
        try:
            branch = policy.branch(n, None)
            path = list(policy.path(n, branch))
            pool = list(policy.pool(n, branch))
        except (ValueError, KeyError):
            return []
        foundation = set(path[:max(1, math.ceil(len(path) / 3))])
        for level in (1, 2):
            chosen = []
            for card in pool:
                if card['skill_id'] not in foundation or card.get('difficulty') != level: continue
                if card.get('workspace_type') != 'short' or card.get('requires_solution') or card.get('requires_graph'): continue
                if not self.checker.correct(card['id'], _answer_text(card.get('answer', ''))): continue
                if self.checker.correct(card['id'], '123456789'): continue
                chosen.append(card)
            if chosen:
                return sorted(chosen, key=lambda c: c['id'])
        return []

    # --- выбор заданий -------------------------------------------------------------------------------------
    def _rng(self, seed: int, n: int, step: str) -> random.Random:
        return random.Random(f'{VERSION}:{seed}:{n}:{step}')

    def _question(self, seed: int, n: int, step: str, first_id: str | None = None) -> dict[str, Any] | None:
        rng = self._rng(seed, n, step)
        if step == 'oge1':
            basic = [t for t in self.oge[n] if t.get('difficulty') != 'Сложный'] or self.oge[n]
            task = rng.choice(basic)
            return self._oge_question(task, n, step)
        if step == 'oge2':
            first = next((t for t in self.oge[n] if t['id'] == first_id), None)
            others = [t for t in self.oge[n] if t['id'] != first_id]
            hard = [t for t in others if t.get('difficulty') == 'Сложный']
            other_type = [t for t in others if first is None or t.get('subtopic_id') != first.get('subtopic_id')]
            pool = hard or other_type or others
            return self._oge_question(rng.choice(pool), n, step) if pool else None
        cards = self.probes.get(n) or []
        if not cards: return None
        card = rng.choice(cards)
        task = self.bank.public(card, n)
        return {'id': f'probe:{card["id"]}', 'kind': 'probe', 'number': n, 'step': step, 'reason': STEP_REASONS[step],
                'number_title': NUMBER_TITLES[n], 'task': task}

    def _oge_question(self, task: dict[str, Any], n: int, step: str) -> dict[str, Any]:
        return {'id': f'oge:{task["id"]}', 'kind': 'oge', 'number': n, 'step': step, 'reason': STEP_REASONS[step],
                'number_title': NUMBER_TITLES[n], 'task': task}

    def _grade(self, question: dict[str, Any], answer: str) -> bool:
        if not answer.strip(): return False
        if question['kind'] == 'oge':
            return check_task_answer(self.private[question['task']['id']], answer)
        return self.checker.correct(question['task']['id'], answer)

    # --- прохождение -----------------------------------------------------------------------------------------
    def run(self, answers: list[dict[str, Any]], seed: int | None = None, version: str | None = None, finish: bool = False) -> dict[str, Any]:
        if version is not None and version != VERSION:
            raise ValueError('Версия диагностики изменилась. Начните проверку заново.')
        if seed is None:
            if answers: raise ValueError('Для продолжения диагностики нужен её номер (seed).')
            seed = secrets.randbelow(2 ** 31)
        if len(answers) > MAX_EVENTS:
            raise ValueError('Слишком длинная диагностическая сессия.')
        results: dict[int, dict[str, Any]] = {}
        queue = list(NUMBERS)
        current_n, step, first_id = queue.pop(0), 'oge1', None
        question = self._question(seed, current_n, step)
        events = list(answers)
        while question is not None:
            if not events: break
            event = events.pop(0)
            if event.get('question_id') != question['id']:
                raise ValueError('История диагностики нарушена. Начните проверку заново.')
            answer = str(event.get('answer') or '')
            correct = self._grade(question, answer)
            record = results.setdefault(current_n, {'number': current_n, 'items': []})
            record['items'].append({'step': step, 'kind': question['kind'], 'correct': correct, 'skipped': not answer.strip(),
                                    'subtopic_id': question['task'].get('subtopic_id'), 'subtopic': question['task'].get('subtopic')})
            if step == 'oge1':
                first_id = question['task']['id']
                step = 'oge2' if correct else 'probe'
                question = self._question(seed, current_n, step, first_id)
                if question is not None: continue
            # номер закончен — следующий
            if not queue:
                question = None; break
            current_n, step, first_id = queue.pop(0), 'oge1', None
            question = self._question(seed, current_n, step)
        if events:
            raise ValueError('История диагностики длиннее, чем сама проверка. Начните заново.')
        complete = question is None or finish
        answered = len(answers)
        payload = {'version': VERSION, 'seed': seed, 'answered': answered, 'complete': complete, 'mastery_claim': False,
                   'question': None if complete else self._public_question(question, results, answered)}
        if complete:
            payload['result'] = self._result(results)
        return payload

    def _public_question(self, question: dict[str, Any], results: dict[int, dict[str, Any]], answered: int) -> dict[str, Any]:
        index = NUMBERS.index(question['number'])
        return {**question, 'progress': {'number_index': index + 1, 'numbers_total': len(NUMBERS), 'answered': answered,
                                         'max_questions': MAX_EVENTS}}

    # --- итог ------------------------------------------------------------------------------------------------
    def _status(self, record: dict[str, Any] | None) -> str:
        if not record: return 'not_checked'
        items = {item['step']: item for item in record['items']}
        first = items.get('oge1')
        if not first: return 'not_checked'
        if first['correct']:
            second = items.get('oge2')
            # без второго задания (проверку прервали) устойчивость не подтверждена
            return 'strong' if second and second['correct'] else 'basic'
        probe = items.get('probe')
        return 'partial' if probe and probe['correct'] else 'gap'

    def _result(self, results: dict[int, dict[str, Any]]) -> dict[str, Any]:
        numbers = []
        for n in NUMBERS:
            record = results.get(n)
            status = self._status(record)
            info = STATUSES[status]
            numbers.append({'number': n, 'title': NUMBER_TITLES[n], 'status': status, 'status_title': info['title'], 'note': info['note'],
                            'items': (record or {}).get('items', [])})
        checked = [x for x in numbers if x['status'] != 'not_checked']
        expected = sum(STATUSES[x['status']]['probability'] for x in checked)
        share = expected / len(checked) if checked else 0.0
        level_id, level_title = next((key, title) for threshold, key, title in LEVELS if share >= threshold)
        geometry = [x for x in checked if x['number'] in GEOMETRY]
        geometry_expected = sum(STATUSES[x['status']]['probability'] for x in geometry)
        order = {'gap': 0, 'partial': 1, 'basic': 2}
        route = sorted((x for x in numbers if x['status'] in order), key=lambda x: (order[x['status']], x['number']))
        # Для отметки «3» на ОГЭ нужны баллы по геометрии: если она в зоне риска, один геометрический номер — в начало маршрута.
        geometry_risk = bool(geometry) and geometry_expected < 2
        if geometry_risk:
            first_geometry = next((x for x in route if x['number'] in GEOMETRY), None)
            if first_geometry:
                route.remove(first_geometry); route.insert(0, first_geometry)
        return {
            'numbers': numbers,
            'checked_numbers': len(checked),
            'expected_points': round(expected, 1),
            'max_points': len(checked),
            'level': {'id': level_id, 'title': level_title, 'share': round(share, 2)},
            'geometry': {'expected_points': round(geometry_expected, 1), 'checked': len(geometry), 'risk': geometry_risk},
            'route': [{'number': x['number'], 'title': x['title'], 'status': x['status'], 'status_title': x['status_title']} for x in route[:6]],
            'summary': self._summary(level_title, expected, len(checked), geometry_risk),
            'mastery_claim': False,
        }

    @staticmethod
    def _summary(level: str, expected: float, checked: int, geometry_risk: bool) -> str:
        if not checked:
            return 'Диагностика завершена до первого ответа. Пройдите её, чтобы получить персональный маршрут.'
        text = (f'Предварительный уровень — «{level}». По результатам проверки вы, вероятно, решите около {expected:.0f} '
                f'из {checked} проверенных заданий первой части (номера 6–19). Это оценка по одному-двум заданиям на номер: '
                'она уточнится, когда вы начнёте тренироваться.')
        if geometry_risk:
            text += ' Обратите внимание на геометрию: для положительной отметки на ОГЭ нужны баллы за геометрические задания.'
        return text

    def catalogue(self) -> dict[str, Any]:
        return {'version': VERSION, 'numbers': [{'number': n, 'title': NUMBER_TITLES[n], 'oge_tasks': len(self.oge[n]),
                                                 'probe_cards': len(self.probes[n])} for n in NUMBERS],
                'max_questions': MAX_EVENTS, 'minutes': '20–25',
                'statuses': {key: {k: v for k, v in value.items() if k != 'probability'} for key, value in STATUSES.items()}}
