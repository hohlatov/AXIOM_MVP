"""Уроки по темам: каталог покрывает маршруты 6–19, урок собирается из банка, подбор учитывает историю ученика."""
import json
import re

from fastapi.testclient import TestClient

from app import adaptive_lesson as al
from app.lessons import CATALOG_PATH, DAY_MS, PART2, LessonCatalog
from app.main import app, bank_practice, lesson_catalog

client = TestClient(app)
RAW = json.loads(CATALOG_PATH.read_text(encoding='utf-8'))
NOW = 1_800_000_000_000


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key; yield from keys(item)
    elif isinstance(value, list):
        for item in value: yield from keys(item)


def all_tasks(lesson):
    return lesson['warmup'] + lesson['final'] + [t for s in lesson['stages'] for b in s['blocks'] for t in b['tasks']]


def check(task, correct):
    card = bank_practice.task(task['id'])
    answer = str(card['answer']) if correct else '999999'
    return bank_practice.check(task['id'], answer, '', task['context_token'])['receipt']


def test_catalog_covers_every_route_stage_once_in_order(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test')       # маршруты второй части видны, только когда проверка решений доступна
    by_number = {}
    for lesson in RAW['lessons']:
        by_number.setdefault(lesson['number'], []).append(lesson)
    assert sorted(by_number) == list(range(6, 26))
    for number, lessons in by_number.items():
        _, _, path = al.route(bank_practice, number)
        assert [sid for lesson in lessons for sid in lesson['stages']] == path, number
        assert [l['id'] for l in lessons] == [f'{number}-{i:02d}' for i in range(1, len(lessons) + 1)]
        for lesson in lessons:
            assert 2 <= len(lesson['stages']) <= (3 if number >= PART2 else 4), lesson['id']


def test_lesson_texts_are_complete_and_well_formed():
    for lesson in RAW['lessons']:
        opening = lesson['opening']
        assert all(opening[k].strip() for k in ('situation', 'question', 'answer', 'bridge')), lesson['id']
        assert len(opening['situation'] + opening['question']) <= 420 and len(opening['answer']) <= 360, lesson['id']
        assert 2 <= len(lesson['intro']) <= 3 and len(lesson['summary']) == 3 and lesson['mistake'].strip(), lesson['id']
        texts = [lesson['title'], lesson['goal'], lesson['mistake'], *opening.values(), *lesson['summary'],
                 *(s['title'] for s in lesson['intro']), *(s['text'] for s in lesson['intro'])]
        if lesson['number'] >= PART2:
            model = lesson['model_solution']
            assert model['statement'] and len(model['solution']) >= 3 and model['answer'], lesson['id']
            assert any(s['title'] == 'Как оформить решение' for s in lesson['intro']), lesson['id']
            texts += [model['statement'], *model['solution'], model['answer']]
        for text in texts:
            assert text.replace('$$', '').count('$') % 2 == 0 and text.count('$$') % 2 == 0, (lesson['id'], text)
            assert 'пицц' not in text.lower(), lesson['id']


def test_every_lesson_builds_with_theory_tasks_and_no_answers():
    for lesson_id in lesson_catalog.order:
        lesson = lesson_catalog.build(lesson_id, seed=1)
        assert lesson['stages'] and len(lesson['final']) >= 1, lesson_id
        for stage in lesson['stages']:
            assert stage['theory'] and stage['theory']['steps'], (lesson_id, stage['skill_id'])
            basic, harder = stage['blocks']
            assert len(basic['tasks']) >= 2 and len(harder['tasks']) >= 1, (lesson_id, stage['skill_id'])
        tasks = all_tasks(lesson)
        assert len({t['id'] for t in tasks}) == len(tasks), lesson_id          # внутри урока задачи не повторяются
        assert not {'answer', 'solution'} & set(keys(tasks)), lesson_id
        assert all(bank_practice.policy.verify(t['context_token'], 'context')['lesson_id'] == lesson['plan_id'] for t in tasks)


def test_part_two_lessons_build_with_short_practice_and_written_tasks(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test')
    catalog = LessonCatalog(bank_practice)
    part2 = [i for i in catalog.order if catalog.lessons[i]['number'] >= PART2]
    assert {catalog.lessons[i]['number'] for i in part2} == set(range(20, 26))
    for lesson_id in part2:
        lesson = catalog.build(lesson_id, seed=1)
        assert lesson['part2'] and lesson['model_solution'] and len(lesson['final']) == 1, lesson_id
        for stage in lesson['stages']:
            basic, written = stage['blocks']
            assert basic['advance_after'] == 2 and written['advance_after'] == 1
            assert basic['tasks'] and not any(bank_practice.task(t['id'])['requires_solution'] for t in basic['tasks']), (lesson_id, stage['skill_id'])
            assert written['tasks'] and all(bank_practice.task(t['id'])['difficulty'] == 3 for t in written['tasks']), (lesson_id, stage['skill_id'])
        assert not {'answer', 'solution'} & set(keys(all_tasks(lesson))), lesson_id
    # ученику, уверенно решившему всю первую часть на диагностике, предлагается вторая часть
    result = catalog.recommend(placement={'numbers': {str(n): 'strong' for n in range(6, 20)}}, now_ms=NOW)
    assert result['recommended']['id'] == '20-01'


def test_without_history_lessons_go_in_order():
    first = lesson_catalog.order[0]
    result = lesson_catalog.recommend(now_ms=NOW)
    assert result['recommended']['id'] == first and first.startswith('6-')
    assert set(result['states'].values()) == {'new'}


def test_placement_gaps_and_geometry_risk_shape_the_choice():
    placement = {'numbers': {'6': 'strong', '9': 'gap', '16': 'partial'}, 'geometry_risk': True}
    result = lesson_catalog.recommend(placement=placement, now_ms=NOW)
    assert result['recommended']['id'] == '9-01' and 'диагностики' in result['recommended']['reasons'][0]
    assert result['alternatives'][0]['id'] == '16-01'


def test_errors_in_a_lesson_topic_bring_it_forward():
    target = lesson_catalog.by_number[13][1]
    lesson = lesson_catalog.build(target, seed=3)
    tasks = lesson['stages'][0]['blocks'][0]['tasks']
    attempts = [{'receipt': check(t, correct=False), 'ts': NOW - DAY_MS} for t in tasks[:2]]
    result = lesson_catalog.recommend(attempts, now_ms=NOW)
    assert result['recommended']['id'] == target and 'ошибки' in result['recommended']['reasons'][0]
    # ошибки в вариантах ОГЭ поднимают первый непройденный урок номера
    result = lesson_catalog.recommend(oge=[{'number': 11, 'correct': False, 'ts': NOW - DAY_MS}] * 2, now_ms=NOW)
    assert result['recommended']['id'] == '11-01'


def test_completed_lessons_rest_and_then_come_back_for_review():
    first = lesson_catalog.order[0]
    done = [{'lesson_id': first, 'completed_at': NOW - DAY_MS, 'correct': 3, 'total': 3}]
    result = lesson_catalog.recommend(completed=done, now_ms=NOW)
    assert result['states'][first] == 'done' and result['recommended']['id'] != first
    assert result['recommended']['id'] == lesson_catalog.by_number[6][1]       # следующий урок того же номера
    later = lesson_catalog.recommend(completed=done, now_ms=NOW + 4 * DAY_MS)
    assert later['states'][first] == 'review'
    assert any(item['id'] == first for item in [later['recommended'], *later['alternatives']])


def test_mastered_lesson_is_not_offered():
    target = lesson_catalog.by_number[7][0]
    lesson = lesson_catalog.build(target, seed=5)
    attempts = []
    for stage in lesson['stages']:
        harder = stage['blocks'][1]['tasks'] + [t for t in lesson['final'] if bank_practice.task(t['id'])['skill_id'] == stage['skill_id']]
        for task in harder[:2]:
            attempts.append({'receipt': check(task, correct=True), 'ts': NOW - DAY_MS})
    result = lesson_catalog.recommend(attempts, now_ms=NOW)
    assert result['states'][target] == 'mastered' and result['recommended']['id'] != target


def test_api_serves_catalogue_recommendation_and_lesson():
    catalogue = client.get('/api/lessons').json()
    assert [g['number'] for g in catalogue['numbers']][:14] == list(range(6, 20))
    rec = client.post('/api/lessons/recommend', json={'placement': {'numbers': {'10': 'gap'}}})
    assert rec.status_code == 200 and rec.json()['recommended']['id'] == '10-01'
    built = client.post('/api/lessons/build', json={'lesson_id': '10-01'})
    assert built.status_code == 200 and built.json()['opening']['question']
    assert client.post('/api/lessons/build', json={'lesson_id': 'nope'}).status_code == 422
    assert re.fullmatch(r'\d+-\d{2}', rec.json()['recommended']['id'])


def test_graph22_statements_read_correctly():
    """Задачи №22 показываются и в уроках: без «имеет … ни одной», единичных множителей 1(…), 1x и «(x)(…)»."""
    cards = [c for c in bank_practice.cards.values() if 22 in c['oge_task_numbers'] and c.get('graph22_card')]
    assert cards
    for card in cards:
        for text in (card['statement'], card.get('solution') or ''):
            assert not re.search(r'(?<!не )имеет с графиком ни', text), card['id']
            assert not re.search(r'(?<![\d.,}\w])1(?:x\b|\()', text) and '(x)(' not in text, (card['id'], text)


def test_topic_practice_serves_tasks_of_the_chosen_stage_and_level():
    """«Задачи по темам»: темы уроков с этапами; задача выбранного этапа и уровня, без повторов, проверка как в банке."""
    data = client.get('/api/topics').json()
    assert [g['number'] for g in data['numbers']][:14] == list(range(6, 20))
    stage = data['numbers'][0]['topics'][0]['stages'][0]
    assert stage['title'] and set(stage['levels']) <= {'1', '2', '3'}
    seen = []
    for _ in range(3):
        r = client.post('/api/topics/next', json={'skill_id': stage['skill_id'], 'difficulty': 1, 'previous_ids': seen})
        assert r.status_code == 200
        task = r.json()
        assert task['skill_id'] == stage['skill_id'] and task['difficulty'] == 1 and task['id'] not in seen
        assert not {'answer', 'solution'} & set(keys(task))
        seen.append(task['id'])
    card = bank_practice.task(task['id'])
    checked = client.post('/api/practice/bank/check', json={'task_id': task['id'], 'answer': str(card['answer']),
                                                             'solution': '', 'context_token': task['context_token']}).json()
    assert checked['correct'] and checked['receipt']
    any_level = client.post('/api/topics/next', json={'skill_id': stage['skill_id']}).json()
    assert any_level['skill_id'] == stage['skill_id']
    assert client.post('/api/topics/next', json={'skill_id': 'nope'}).status_code == 422
