"""Входная диагностика: охват номеров 6–19, адаптивный выбор заданий, честная проверка, итог и API."""
import pytest
from fastapi.testclient import TestClient

from app.exam import check_task_answer
from app.main import app, placement
from app.placement import MAX_EVENTS, NUMBERS, VERSION

client = TestClient(app)
SECRET_KEYS = {'answer', 'solution', 'reference_solution', 'solution_graph', 'solution_diagram', 'correct_option', 'explanation'}


def right_answer(question):
    if question['kind'] == 'oge':
        return str(placement.private[question['task']['id']]['answer'])
    return str(placement.bank.task(question['task']['id'])['answer'])


def walk(strategy, seed=11):
    answers, questions = [], []
    result = placement.run(answers, seed=seed)
    while not result['complete']:
        question = result['question']; questions.append(question)
        answers.append({'question_id': question['id'], 'answer': strategy(question)})
        result = placement.run(answers, seed=seed, version=VERSION)
    return result, questions


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key; yield from keys(item)
    elif isinstance(value, list):
        for item in value: yield from keys(item)


def test_every_number_has_oge_tasks_and_foundation_probes():
    catalogue = placement.catalogue()
    assert [x['number'] for x in catalogue['numbers']] == list(NUMBERS)
    for item in catalogue['numbers']:
        assert item['oge_tasks'] >= 20 and item['probe_cards'] >= 10, item


def test_strong_student_gets_two_oge_tasks_per_number_and_high_level():
    result, questions = walk(right_answer)
    assert len(questions) == MAX_EVENTS and all(q['kind'] == 'oge' for q in questions)
    for n in NUMBERS:
        first, second = [q for q in questions if q['number'] == n]
        assert (first['step'], second['step']) == ('oge1', 'oge2') and first['task']['id'] != second['task']['id']
    # у №14 есть «сложные» варианты — второе задание берётся из них
    assert next(q for q in questions if q['number'] == 14 and q['step'] == 'oge2')['task']['difficulty'] == 'Сложный'
    res = result['result']
    assert {x['status'] for x in res['numbers']} == {'strong'} and res['level']['id'] == 'high' and res['route'] == []
    assert res['max_points'] == 14 and res['expected_points'] > 13 and res['mastery_claim'] is False


def test_unknown_answers_lead_to_foundation_probes_and_a_route():
    result, questions = walk(lambda q: '')
    assert [q['step'] for q in questions] == ['oge1', 'probe'] * len(NUMBERS)
    res = result['result']
    assert {x['status'] for x in res['numbers']} == {'gap'} and res['level']['id'] == 'start'
    # геометрия в зоне риска: геометрический номер — первым в маршруте
    assert res['geometry']['risk'] and res['route'][0]['number'] == 15 and len(res['route']) == 6
    assert 'геометри' in res['summary']


def test_probe_separates_a_topic_gap_from_the_oge_format():
    result, _ = walk(lambda q: '999999' if q['kind'] == 'oge' else right_answer(q))
    res = result['result']
    assert {x['status'] for x in res['numbers']} == {'partial'} and res['level']['id'] == 'basic'
    # одно задание из двух — «нестабильно»
    result, _ = walk(lambda q: right_answer(q) if q['step'] == 'oge1' else '999999')
    assert {x['status'] for x in result['result']['numbers']} == {'basic'}


def test_questions_never_reveal_answers_or_solutions():
    _, questions = walk(lambda q: '')
    _, strong = walk(right_answer)
    for question in questions + strong:
        assert not SECRET_KEYS & set(keys(question)), question['id']


def test_replay_is_deterministic_and_rejects_tampering():
    first = placement.run([], seed=5)['question']['id']
    assert placement.run([], seed=5)['question']['id'] == first
    assert placement.run([], seed=None)['seed'] >= 0
    with pytest.raises(ValueError):
        placement.run([{'question_id': 'oge:forged', 'answer': '1'}], seed=5)
    with pytest.raises(ValueError):
        placement.run([{'question_id': first, 'answer': '1'}], seed=None)
    with pytest.raises(ValueError):
        placement.run([], seed=5, version='placement-v0')
    _, questions = walk(lambda q: '', seed=5)
    full = [{'question_id': q['id'], 'answer': ''} for q in questions]
    with pytest.raises(ValueError):
        placement.run(full + [{'question_id': 'extra', 'answer': ''}], seed=5)


def test_finishing_early_marks_unchecked_numbers():
    question = placement.run([], seed=3)['question']
    result = placement.run([{'question_id': question['id'], 'answer': right_answer(question)}], seed=3, finish=True)
    res = result['result']
    assert result['complete'] and res['checked_numbers'] == 1 and res['max_points'] == 1
    assert res['numbers'][0]['status'] == 'basic'          # без второго задания устойчивость не подтверждена
    assert {x['status'] for x in res['numbers'][1:]} == {'not_checked'}


def test_probe_cards_are_checked_without_ai(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('диагностика не должна вызывать ИИ-рецензию')
    monkeypatch.setattr(type(placement.bank), '_review', forbidden)
    question = placement.run([], seed=9)['question']
    probe = placement.run([{'question_id': question['id'], 'answer': ''}], seed=9)['question']
    assert probe['kind'] == 'probe'
    assert placement._grade(probe, right_answer(probe)) and not placement._grade(probe, '999999')


def test_option_number_is_accepted_for_multiple_choice():
    task = {'answer': 'парабола', 'options': ['прямая', 'парабола']}
    assert check_task_answer(task, '2') and check_task_answer(task, 'парабола') and not check_task_answer(task, '1')


def test_api_runs_the_placement():
    assert client.get('/api/placement').json()['version'] == VERSION
    start = client.post('/api/placement/next', json={})
    assert start.status_code == 200
    data = start.json(); question = data['question']
    assert data['complete'] is False and question['progress']['number_index'] == 1 and question['number'] == 6
    step = client.post('/api/placement/next', json={'seed': data['seed'], 'version': data['version'],
                                                    'answers': [{'question_id': question['id'], 'answer': ''}]})
    assert step.status_code == 200 and step.json()['question']['step'] == 'probe'
    finished = client.post('/api/placement/next', json={'seed': data['seed'], 'answers': [{'question_id': question['id'], 'answer': ''}], 'finish': True})
    assert finished.status_code == 200 and finished.json()['result']['numbers'][0]['status'] == 'gap'
    forged = client.post('/api/placement/next', json={'seed': data['seed'], 'answers': [{'question_id': 'oge:x', 'answer': '1'}]})
    assert forged.status_code == 400 and 'Начните' in forged.json()['detail']
