"""Verify observed frequencies, pooled samples and expectation estimates exactly."""
import json
from fractions import Fraction as F

from verify_authored_equations import ROOT, numbers


def checked_ratio(successes, total):
    assert 0 <= successes <= total and total > 0
    return F(successes, total)


def expected(case):
    d, mode = case['data'], case['mode']
    if mode in ('pooled', 'pooled_complement'):
        assert len(d['successes']) == len(d['totals'])
        for a, b in zip(d['successes'], d['totals']):
            checked_ratio(a, b)
        ratio = checked_ratio(sum(d['successes']), sum(d['totals']))
        return 1-ratio if mode.endswith('complement') else ratio
    if mode == 'categories':
        assert len(set(d['selected'])) == len(d['selected'])
        return checked_ratio(sum(d['counts'][i] for i in d['selected']), sum(d['counts']))
    if mode == 'remainder':
        return checked_ratio(d['total']-sum(d['known']), d['total'])
    if mode in ('compare', 'pooled_compare'):
        if mode == 'compare':
            values = [checked_ratio(a, b) for a, b in zip(d['successes'], d['totals'])]
        else:
            values = [checked_ratio(sum(a), sum(b)) for a, b in zip(d['successes'], d['totals'])]
        assert values.count(max(values)) == 1
        return d['labels'][values.index(max(values))]
    if mode == 'expected_complement':
        return d['future']*(1-checked_ratio(d['successes'], d['total']))
    assert mode == 'guarantee'
    # For a compatible Bernoulli model with probability equal to observed frequency,
    # zero future successes has positive probability; the claimed count is not guaranteed.
    probability = checked_ratio(d['successes'], d['total'])
    predicted = probability*d['future']
    assert predicted > 0 and (1-probability)**d['future'] > 0
    return 'нет'


def assert_answer(answer, value):
    if isinstance(value, str):
        assert answer == value
    else:
        assert numbers(answer.replace('\\,', '')) == {value}


def main():
    path = next((ROOT/'backend/data/kb/09_статистика_и_вероятность').glob('9_3*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '9.3.2')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/frequency_batch_07.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        assert_answer(card['answer'], expected(case))
    assert F(12, 400) > F(20, 800)
    assert F(18, 20) > F(42, 50)
    assert max((F(84, 100), F(119, 140), F(162, 180))) == F(162, 180)
    diagnostic_expected = {
        1: F(35, 500), 2: F(12, 6+12+7), 3: 'на фабрике Б',
        4: 1500*F(2, 100), 5: 1200*(1-F(9, 10)), 6: F(276, 400),
        7: F(10+4, 18+8+10+4), 8: F(105+75, 120+105+75),
        9: 'у игрока А', 10: 'на станке В', 11: 500*F(4, 100),
        12: F((150-138)+(350-322), 150+350),
    }
    codes = {e['error_code'] for e in sub['common_errors']}
    for i, value in diagnostic_expected.items():
        card = cards[f'A-9.3.2-{i:02}']
        assert_answer(card['answer'], value)
        assert card['diagnostic']['isolates'] == card['skill_id']
        for wrong in card['diagnostic']['distractors']:
            assert wrong['error_code'] in codes
            if isinstance(value, str):
                assert wrong['answer'] != value
            else:
                assert numbers(wrong['answer'].replace('\\,', '')) != {value}
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 8 new cards, all 12 diagnostic answers and distractors; exact ratios and complete level coverage.')


if __name__ == '__main__':
    main()
