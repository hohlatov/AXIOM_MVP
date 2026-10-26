"""Integrity and behavior checks for curriculum links, not mathematical grading."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.curriculum import oge_task_numbers, exam_task_numbers
from app.main import app
from app.skills import SkillsService

DATA = Path(__file__).resolve().parents[1] / 'data'


def _topics():
    return [d for p in (DATA / 'kb').rglob('*.json') for d in [json.loads(p.read_text())] if 'subtopics' in d]


def test_every_exam_link_resolves_to_its_actual_skill_parent():
    parents = {s['skill_id']: (t['topic_id'], sub['subtopic_id']) for t in _topics() for sub in t['subtopics'] for s in sub['skills']}
    bank = json.loads((DATA/'tasks_1-25.json').read_text())
    linked = [t for t in bank if t.get('task_number') in set(range(6,26)) - {19}]
    assert len(linked) == 1904
    assert len({t['id'] for t in linked}) == len(linked)
    for task in linked:
        assert task['skill_id'] == task['skill_ids'][0]
        assert parents[task['skill_id']] == (task['topic_id'], task['subtopic_id'])
        assert set(task['subtopic_ids']) == {parents[sk][1] for sk in task['skill_ids']}
        assert set(task['topic_ids']) == {parents[sk][0] for sk in task['skill_ids']}
        assert task['task_number'] in oge_task_numbers(task['subtopic_id'])
    for task in bank:
        if task.get('task_number') == 19 or 'tasks' in task:
            assert 'skill_ids' not in task


def test_all_learning_skills_have_examples_diagnostics_and_resolvable_prerequisites():
    topics = _topics()
    known = {t['topic_id'] for t in topics}
    known.update(sub['subtopic_id'] for t in topics for sub in t['subtopics'])
    known.update(s['skill_id'] for t in topics for sub in t['subtopics'] for s in sub['skills'])
    for topic in topics:
        assert set(topic.get('prerequisites', [])) <= known
        for sub in topic['subtopics']:
            assert set(sub.get('prerequisites', [])) <= known
            local = {s['skill_id'] for s in sub['skills']}
            assert local <= {t['skill_id'] for t in sub['examples']}
            assert local <= {t['skill_id'] for t in sub['assessment_pool']}
            for task in sub['assessment_pool']:
                assert task['diagnostic']['isolates'] == task['skill_id']


def test_routes_allow_multiple_exam_numbers_and_keep_formula_and_progression_distinct():
    assert oge_task_numbers('6.2.1')[0] == 14
    assert oge_task_numbers('9.2.1')[0] == 10
    assert 14 not in oge_task_numbers('9.2.1')
    assert 12 in oge_task_numbers('2.1.1')
    assert 13 in oge_task_numbers('11.2.1')
    assert {15, 18} <= set(exam_task_numbers('10.2.4.midline'))
    assert oge_task_numbers('18.1.1') == []


def test_api_keeps_curriculum_references_without_exposing_answers():
    client = TestClient(app)
    for number in (20,21,22,25):
        response = client.get(f'/api/tasks/{number}/random')
        assert response.status_code == 200
        data = response.json()
        assert data['skill_id'] in data['skill_ids']
        assert data['subtopic_id'] in data['subtopic_ids']
        assert 'answer' not in data and 'solution' not in data
    exam = client.post('/api/exam/new').json()
    for task in exam['tasks']:
        if task['task_number'] not in {1,2,3,4,5,19}:
            assert task['skill_id'] in task['skill_ids']
    review = client.get('/api/review/13').json()['tasks']
    assert len({t['id'] for t in review}) == len(review)
    for number in (12,14):
        assert all(t['skill_ids'] for t in client.get(f'/api/review/{number}').json()['tasks'])


def test_theory_examples_do_not_switch_to_another_skill_to_match_difficulty():
    sub = {'examples': [
        {'id': 'other', 'skill_id': 'b', 'difficulty': 3},
        {'id': 'own', 'skill_id': 'a', 'difficulty': 1},
    ]}
    assert [x['id'] for x in SkillsService._select_examples(sub, 'a', 3)] == ['own']


def test_nearest_bank_level_is_reported_honestly_and_unapproved_cards_are_excluded():
    sub = {'assessment_pool': [
        {'id':'known', 'status':'authored', 'skill_id':'a', 'difficulty':1, 'statement':'Вычислите $3+4$.', 'answer':'7', 'solution':'$3+4=7$.', 'answer_type':'number'},
        {'id':'draft', 'status':'draft', 'skill_id':'a', 'difficulty':3, 'statement':'Вычислите $8+3$.', 'answer':'11', 'solution':'$8+3=11$.', 'answer_type':'number'},
    ], 'examples': []}
    assert SkillsService._available_difficulties(sub, 'a') == [1]
    selected = SkillsService._select_bank_task(sub, 'a', 3, [], 0)
    assert selected['difficulty'] == 1
    assert selected['requested_difficulty'] == 3
    assert selected['bank_task_id'] == 'known'


def test_catalogue_levels_are_actually_selectable_for_every_skill():
    service = SkillsService(DATA/'kb')
    for topic in service._topics:
        for sub in topic['subtopics']:
            for skill in sub['skills']:
                levels = service._available_difficulties(sub, skill['skill_id'])
                assert levels, skill['skill_id']
                for level in levels:
                    card = service._select_bank_task(sub, skill['skill_id'], level, [], 0)
                    assert card['difficulty'] == level
    catalogue = service.catalogue()
    for section in catalogue['sections']:
        for topic in section['topics']:
            for sub in topic['subtopics']:
                assert all('available_difficulties' in sk and 'exam_task_numbers' in sk for sk in sub['skills'])


def test_multi_number_training_preserves_the_selected_exam_context():
    service = SkillsService(DATA/'kb')
    task = service.generate('10.2.4', '10.2.4.midline', 1, oge_task_number=18)
    assert task['oge_task_number'] == 18
    assert 15 in task['oge_task_numbers']
    assert 'answer' not in task and 'solution' not in task
    import pytest
    with pytest.raises(ValueError, match='не связана'):
        service.generate('10.2.4', '10.2.4.midline', 1, oge_task_number=21)
