"""Уроки по темам: каталог, сборка урока из банка карточек и подбор следующего урока по истории ученика.

Урок — тема из 2–4 подряд идущих этапов маршрута номера ОГЭ (25–30 минут). Тексты урока (вступление «зачем это
нужно», вводная теория, типичная ошибка, итог) написаны заранее и проверены: `data/lessons/catalog.json`.
Правило и простой разобранный пример каждого этапа берутся из готовых разборов банка (`practice_lesson`), задачи —
из банка карточек «Отработки навыков» (проверка и подписанные квитанции те же). Модель во время урока не нужна.

Структура урока: зачем это нужно → вводная теория → разминка по прошлой теме → для каждого этапа: правило и простой
пример → тренировка базового уровня → разбор задачи посложнее → тренировка посложнее → итоговая проверка вперемешку
→ итог. Тренировочный блок завершается после двух верных ответов подряд (это решает клиент), поэтому сильный
ученик проходит урок быстрее, а у слабого остаются запасные задачи.

Подбор урока учитывает подписанные квитанции «Отработки навыков» (ошибки и освоенные этапы), ошибки в вариантах
ОГЭ, итоги входной диагностики и пройденные уроки (с интервальным повторением). Пройденные уроки и итоги
диагностики присылает клиент: это данные самого ученика для подсказки, а не оценка.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from secrets import token_hex
from typing import Any

from . import adaptive_lesson as al
from .bank_practice import practice_lesson

CATALOG_PATH = Path(__file__).resolve().parents[1] / 'data' / 'lessons' / 'catalog.json'
DAY_MS = 86_400_000
REVIEW_DAYS = (3, 7, 21)                       # повторение после 1-го, 2-го и последующих прохождений
RECENT_DAYS = 30
PART2 = 20                                     # с этого номера — задания с полной записью решения
PLACEMENT_WEIGHT = {'gap': 6, 'partial': 4, 'basic': 2}
PLACEMENT_REASON = {'gap': 'по итогам входной диагностики номер нужно начать с основ',
                    'partial': 'по итогам входной диагностики основа есть, но задания ОГЭ пока не получаются',
                    'basic': 'по итогам входной диагностики номер решается нестабильно'}


class LessonCatalog:
    def __init__(self, bank, path: Path = CATALOG_PATH):
        self.bank = bank
        data = json.loads(path.read_text(encoding='utf-8'))
        self.version = data['version']
        self.routes = {}
        self.lessons: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        for raw in data['lessons']:
            number = raw['number']
            if number not in self.routes:
                self.routes[number] = al.route(bank, number)
            _, pool, path_ = self.routes[number]
            titles = {c['skill_id']: c['skill'] for c in pool}
            # Маршруты банка меняются; этап, которого больше нет в маршруте, пропускается, а урок без этапов скрывается.
            stages = [sid for sid in raw['stages'] if sid in path_]
            if not stages:
                continue
            lesson = {**raw, 'stages': stages, 'stage_titles': [titles[s] for s in stages]}
            self.lessons[raw['id']] = lesson
            self.order.append(raw['id'])
        self.by_number: dict[int, list[str]] = defaultdict(list)
        for lesson_id in self.order:
            self.by_number[self.lessons[lesson_id]['number']].append(lesson_id)

    # --- каталог -------------------------------------------------------------------------------------------
    def summary(self, lesson_id: str) -> dict[str, Any]:
        lesson = self.lessons[lesson_id]
        return {'id': lesson_id, 'number': lesson['number'], 'title': lesson['title'], 'goal': lesson['goal'],
                'stages': [{'skill_id': s, 'title': t} for s, t in zip(lesson['stages'], lesson['stage_titles'])],
                'minutes': self.minutes(lesson['number'], len(lesson['stages']))}

    @staticmethod
    def minutes(number: int, stages: int) -> int:
        # во второй части каждая задача с записью решения занимает 5–10 минут
        return 12 + 10 * stages if number >= PART2 else 10 + 6 * stages

    def catalogue(self) -> dict[str, Any]:
        return {'version': self.version,
                'numbers': [{'number': n, 'lessons': [self.summary(i) for i in ids]} for n, ids in sorted(self.by_number.items())]}

    # --- задачи по темам ------------------------------------------------------------------------------------
    def topics(self) -> dict[str, Any]:
        """Темы для свободной практики: темы уроков и их этапы с числом задач каждого уровня."""
        numbers = []
        for n, ids in sorted(self.by_number.items()):
            _, pool, _ = self.routes[n]
            counts: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
            for card in pool:
                if al.usable(self.bank, card):
                    counts[card['skill_id']][card['difficulty']] += 1
            topics = []
            for lesson_id in ids:
                lesson = self.lessons[lesson_id]
                stages = [{'skill_id': sid, 'title': title, 'levels': {str(k): v for k, v in sorted(counts[sid].items())}}
                          for sid, title in zip(lesson['stages'], lesson['stage_titles']) if counts[sid]]
                if stages:
                    topics.append({'id': lesson_id, 'title': lesson['title'], 'stages': stages})
            if topics:
                numbers.append({'number': n, 'part2': n >= PART2, 'topics': topics})
        return {'version': self.version, 'numbers': numbers}

    def topic_task(self, skill_id: str, level: int | None = None, previous_ids: list[str] | None = None,
                   seed: int | None = None) -> dict[str, Any]:
        """Следующая задача этапа выбранного уровня (или любого, если уровень не задан): сначала нерешённые,
        другой формы, чем последние; когда новые кончились — давно решённые. Проверка и квитанции — как в уроках."""
        lesson_id = next((i for i in self.order if skill_id in self.lessons[i]['stages']), None)
        if lesson_id is None:
            raise ValueError('Такой темы нет. Выбери тему из списка.')
        number = self.lessons[lesson_id]['number']
        branch, pool, _ = self.routes[number]
        cards = [c for c in pool if c['skill_id'] == skill_id and al.usable(self.bank, c)]
        if level is not None:
            cards = [c for c in cards if c['difficulty'] == level]
        if not cards:
            raise ValueError('Для этой темы на выбранном уровне задач нет. Выбери другой уровень.')
        previous = [i for i in previous_ids or [] if isinstance(i, str)][-200:]
        seen = {i: k for k, i in enumerate(previous)}
        recent_forms = {al.condition_form(self.bank.cards[i]) for i in previous[-3:] if i in self.bank.cards}
        rng = random.Random(seed)
        order = {c['id']: rng.random() for c in cards}
        card = min(cards, key=lambda c: (c['id'] in seen, seen.get(c['id'], -1), al.condition_form(c) in recent_forms, order[c['id']]))
        return al.public_task(self.bank, card, number, branch, f'topic:{skill_id}')

    # --- сборка урока ---------------------------------------------------------------------------------------
    def build(self, lesson_id: str, receipts: list[str] | None = None, seed: int | None = None) -> dict[str, Any]:
        if lesson_id not in self.lessons:
            raise ValueError('Такого урока нет. Выбери урок из списка.')
        lesson = self.lessons[lesson_id]
        number = lesson['number']
        branch, pool, path_ = self.routes[number]
        bank = self.bank
        receipts = [r.get('receipt') if isinstance(r, dict) else r for r in receipts or []]
        recent = list(dict.fromkeys(a['task_id'] for r in receipts if (a := al.event(bank, r)) and a['number'] == number))[-60:]
        seen: list[str] = list(recent)
        forms: set = set()
        plan_id = token_hex(10)
        rng = random.Random(seed if seed is not None else plan_id)

        def take(sid: str, level: int, minimum: int = 1, exact: bool = False) -> dict[str, Any] | None:
            card = al.choose_card(bank, number, branch, sid, level, seen, forms, (), minimum)
            if card is None:      # новых карточек нет — допускаем уже решённые раньше, но не повторяем внутри урока
                inside = set(seen[len(recent):])
                card = al.choose_card(bank, number, branch, sid, level, inside, (), (), minimum)
            if card is None or (exact and card['difficulty'] != level):
                return None
            seen.append(card['id']); forms.add(al.condition_form(card))
            return card

        def public(card):
            return al.public_task(bank, card, number, branch, plan_id)

        stages = []
        for sid, title in zip(lesson['stages'], lesson['stage_titles']):
            cards = [c for c in pool if c['skill_id'] == sid and al.usable(bank, c)]
            theory, theory_task = self._stage_theory(lesson, sid, cards, seen, number)
            if number >= PART2:   # тренировка второй части — только задачи с коротким ответом, без записи решения
                basic = self._short_tasks(cards, seen, forms, recent)
            else:
                basic = [c for c in (take(sid, 1), take(sid, 1), take(sid, 1)) if c]
            # разбор задачи посложнее: карточка уровня 3 (или 2) с готовым решением
            worked_card = next((c for level in (3, 2) for c in sorted(cards, key=lambda c: c['id'])
                                if c['difficulty'] == level and c['id'] not in seen and al.worked_solution(c)), None)
            worked = None
            if worked_card:
                seen.append(worked_card['id']); forms.add(al.condition_form(worked_card))
                shown = bank.public(worked_card, number)
                solution = al.worked_solution(worked_card)
                worked = {'statement': shown['statement'], 'options': shown.get('options'), 'solution': solution,
                          'steps': [s for s in solution.split('\n') if s.strip()], 'answer': worked_card['answer'],
                          'graph_spec': shown.get('graph_spec'), 'diagram': shown.get('diagram')}
            part2 = number >= PART2
            if part2:     # вторая часть: две задачи с полной записью решения, достаточно одной верной
                harder = [c for c in (take(sid, 3, minimum=2), take(sid, 3, minimum=2)) if c]
            else:
                harder = [c for c in (take(sid, 2, minimum=2), take(sid, 3, minimum=2), take(sid, 3, minimum=2)) if c]
            stages.append({'skill_id': sid, 'title': title, 'theory': theory, 'theory_task': theory_task, 'worked': worked,
                           'blocks': [{'level': 'basic', 'title': 'Тренировка', 'advance_after': 2, 'tasks': [public(c) for c in basic]},
                                      {'level': 'harder', 'title': 'Решение с записью' if part2 else 'Задачи посложнее',
                                       'advance_after': 1 if part2 else 2, 'tasks': [public(c) for c in harder]}]})
        if number >= PART2:      # итог второй части — одна задача уровня ОГЭ по любой теме урока
            order = list(lesson['stages']); rng.shuffle(order)
            final = next(([c] for sid in order if (c := take(sid, 3, minimum=3))), [])
        else:
            final = [c for sid in lesson['stages'] if (c := take(sid, 3, minimum=2))]
            rng.shuffle(final)
        warmup = self._warmup(lesson_id, take)
        return {'version': self.version, 'lesson_id': lesson_id, 'plan_id': plan_id, 'number': number,
                'title': lesson['title'], 'goal': lesson['goal'], 'opening': lesson['opening'], 'intro': lesson['intro'],
                'mistake': lesson.get('mistake'), 'summary': lesson.get('summary', []), 'model_solution': lesson.get('model_solution'),
                'minutes': self.minutes(number, len(stages)), 'part2': number >= PART2, 'warmup': [public(c) for c in warmup], 'stages': stages,
                'final': [public(c) for c in final], 'next': self._next_in_order(lesson_id)}

    @staticmethod
    def _short_tasks(cards, seen, forms, recent, count=3):
        chosen = []
        candidates = sorted((c for c in cards if not c['requires_solution'] and c['difficulty'] <= 2 and c['id'] not in seen),
                            key=lambda c: (c['id'] in recent, c['difficulty'], al.condition_form(c) in forms, c['id']))
        for card in candidates:
            if len(chosen) == count: break
            form = al.condition_form(card)
            if form in forms and len(candidates) > count: continue
            chosen.append(card); seen.append(card['id']); forms.add(form)
        return chosen

    def _stage_theory(self, lesson, sid, cards, seen, number):
        """Правило этапа. Общее правило (одинаковое у многих карточек) показывается как есть. Если правила собраны
        под конкретную карточку (в шагах её числа), правило показывается вместе с этой задачей — как разбор простой
        задачи, а сама карточка в тренировку уже не попадает. Ошибочные правила банка переопределяет каталог."""
        override = (lesson.get('stage_theory') or {}).get(sid)
        if override:
            return override, None
        guides, first = {}, {}
        for card in sorted(cards, key=lambda c: (c['difficulty'], c['id'])):
            guide = practice_lesson(card)
            if not guide:
                continue
            key = json.dumps({k: guide.get(k) for k in ('title', 'steps', 'rule')}, ensure_ascii=False, sort_keys=True)
            guides[key] = guides.get(key, 0) + 1
            first.setdefault(key, (guide, card))
        if not guides:
            return None, None
        key, count = max(guides.items(), key=lambda item: item[1])
        if count >= max(3, 0.2 * len(cards)):
            return first[key][0], None
        card = next((c for c in sorted(cards, key=lambda c: (c['difficulty'], c['id'])) if c['id'] not in seen and practice_lesson(c)), None)
        if card is None:
            return first[key][0], None
        seen.append(card['id'])
        shown = self.bank.public(card, number)
        task = {k: shown.get(k) for k in ('statement', 'options', 'graph_spec', 'diagram')}
        return practice_lesson(card), task

    def _warmup(self, lesson_id: str, take) -> list[dict[str, Any]]:
        """Разминка: две задачи по предыдущему уроку того же номера (интервальное повторение пройденного)."""
        lesson = self.lessons[lesson_id]
        ids = self.by_number[lesson['number']]
        index = ids.index(lesson_id)
        if index == 0:
            return []
        previous = self.lessons[ids[index - 1]]['stages']
        picks = [previous[-1], previous[0]] if len(previous) > 1 else previous
        return [c for sid in picks if (c := take(sid, 2))]

    def _next_in_order(self, lesson_id: str) -> dict[str, Any] | None:
        ids = self.by_number[self.lessons[lesson_id]['number']]
        index = ids.index(lesson_id)
        return self.summary(ids[index + 1]) if index + 1 < len(ids) else None

    # --- подбор урока ---------------------------------------------------------------------------------------
    def _skill_stats(self, attempts: list[Any]) -> dict[tuple[int, str], list[dict[str, Any]]]:
        """Попытки по этапам из подписанных квитанций; время попытки присылает клиент (в квитанции его нет)."""
        stats: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
        for item in attempts:
            receipt, ts = (item.get('receipt'), item.get('ts')) if isinstance(item, dict) else (item, None)
            attempt = al.event(self.bank, receipt)
            if attempt:
                stats[(attempt['number'], attempt['skill_id'])].append({**attempt, 'ts': ts})
        return stats

    @staticmethod
    def _mastered(attempts: list[dict[str, Any]]) -> bool:
        last = attempts[-5:]
        independent = [a for a in last if a['correct'] and not a.get('assisted') and a.get('difficulty', 1) >= 2]
        return len(independent) >= 2 and bool(last) and last[-1]['correct']

    @staticmethod
    def _trouble(attempts: list[dict[str, Any]]) -> int:
        return sum(1 for a in attempts[-5:] if not a['correct'] or a.get('assisted'))

    def recommend(self, receipts: list[Any] | None = None, oge: list[dict[str, Any]] | None = None,
                  placement: dict[str, Any] | None = None, completed: list[dict[str, Any]] | None = None,
                  now_ms: int | None = None) -> dict[str, Any]:
        import time
        now = now_ms if now_ms is not None else int(time.time() * 1000)
        stats = self._skill_stats(receipts or [])
        completions: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in completed or []:
            if item.get('lesson_id') in self.lessons:
                completions[item['lesson_id']].append(item)
        placement = placement or {}
        statuses = {int(k): v for k, v in (placement.get('numbers') or {}).items() if str(k).isdigit()}
        geometry_risk = bool(placement.get('geometry_risk'))
        oge_errors: dict[int, int] = defaultdict(int)
        for item in oge or []:
            if not item.get('correct') and now - int(item.get('ts') or 0) <= RECENT_DAYS * DAY_MS:
                oge_errors[int(item.get('number') or 0)] += 1

        states: dict[str, dict[str, Any]] = {}
        for lesson_id in self.order:
            lesson = self.lessons[lesson_id]
            n = lesson['number']
            stage_stats = [stats.get((n, sid), []) for sid in lesson['stages']]
            mastered = all(self._mastered(s) for s in stage_stats)
            trouble = [(self._trouble(s), title) for s, title in zip(stage_stats, lesson['stage_titles']) if self._trouble(s)]
            done = completions.get(lesson_id, [])
            last_done = max((int(x.get('completed_at') or 0) for x in done), default=0)
            # новые ошибки после прохождения урока снова делают его актуальным
            fresh_trouble = sum(t for t, _ in trouble) if not done else sum(
                1 for s in stage_stats for a in s[-5:] if (not a['correct'] or a.get('assisted')) and int(a.get('ts') or now) > last_done)
            interval = REVIEW_DAYS[min(len(done), len(REVIEW_DAYS)) - 1] if done else None
            review_due = bool(done) and now - last_done >= interval * DAY_MS
            state = 'mastered' if mastered else 'review' if review_due else 'done' if done else 'new'
            states[lesson_id] = {'state': state, 'trouble': trouble, 'fresh_trouble': fresh_trouble, 'done': bool(done)}

        scored = []
        for n, ids in self.by_number.items():
            first_open = next((i for i in ids if states[i]['state'] == 'new'), None)
            for position, lesson_id in enumerate(ids):
                st = states[lesson_id]
                if st['state'] in ('mastered',) and not st['fresh_trouble']:
                    continue
                if st['state'] == 'done' and not st['fresh_trouble']:
                    continue
                score, reasons = 0.0, []
                if st['trouble'] and (not st['done'] or st['fresh_trouble']):
                    weight = min(sum(t for t, _ in st['trouble']), 4)
                    score += 3 * weight
                    reasons.append('были ошибки в задачах: ' + ', '.join(f'«{title}»' for _, title in st['trouble'][:2]))
                if lesson_id == first_open:
                    status = statuses.get(n)
                    if status in PLACEMENT_WEIGHT:
                        score += PLACEMENT_WEIGHT[status]; reasons.append(f'№{n}: {PLACEMENT_REASON[status]}')
                    if oge_errors.get(n):
                        score += 2 * min(oge_errors[n], 2); reasons.append(f'были ошибки в задании №{n} в вариантах ОГЭ')
                    if geometry_risk and 15 <= n <= 19:
                        score += 1; reasons.append('геометрия в зоне риска — без неё не получить положительную отметку')
                    if status != 'strong':      # номер, решённый на диагностике уверенно, не тянем в начало
                        score += 0.5
                if st['state'] == 'review':
                    score += 2; reasons.append('пора повторить: урок пройден несколько дней назад')
                # основа раньше продолжения: более поздний урок номера, пока ранний не пройден, отодвигается
                earlier_open = any(states[i]['state'] == 'new' for i in ids[:position])
                if earlier_open and not st['trouble']:
                    score -= 3
                if score <= 0:
                    continue
                scored.append((score, -n, -position, lesson_id, reasons))
        scored.sort(reverse=True)
        if not scored:
            # сигналов нет — идём по порядку: первый непройденный урок, начиная с №6
            lesson_id = next((i for i in self.order if states[i]['state'] == 'new'), self.order[0])
            scored = [(0, 0, 0, lesson_id, ['начнём по порядку — с первого урока, который ты ещё не проходил'])]
        top = [{**self.summary(lesson_id), 'reasons': reasons or ['следующий урок по порядку'], 'state': states[lesson_id]['state']}
               for _, _, _, lesson_id, reasons in scored[:4]]
        return {'version': self.version, 'recommended': top[0], 'alternatives': top[1:],
                'states': {lesson_id: st['state'] for lesson_id, st in states.items()}}
