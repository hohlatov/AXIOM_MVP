"""Enumerate elementary outcomes and verify the probability enrichment batch."""
import json
from fractions import Fraction as F
from itertools import combinations, permutations, product

from verify_authored_equations import ROOT, numbers


def enumerate_case(case):
    p, kind = case['params'], case['kind']
    if kind == 'given_complement':
        probability = F(p['probability'])
        assert 0 <= probability <= 1
        return 1-probability
    if kind == 'divisibility':
        outcomes = list(range(1, p['n']+1))
        favorable = [x for x in outcomes if any(x % d == 0 for d in p['divisors'])]
    elif kind == 'dice_difference':
        outcomes = list(product(range(1, p['sides']+1), repeat=2))
        favorable = [pair for pair in outcomes if abs(pair[0]-pair[1]) == p['difference']]
    elif kind == 'objects':
        outcomes = list(range(sum(p['groups'])))
        favorable = []
    elif kind == 'draw_without_replacement':
        outcomes = list(permutations(range(1, p['n']+1), p['draws']))
        favorable = []
    elif kind == 'coins_exact_heads':
        outcomes = list(product((0, 1), repeat=p['tosses']))
        favorable = [seq for seq in outcomes if sum(seq) == p['heads']]
    else:
        assert kind == 'dice_at_least_odd'
        outcomes = list(product(range(1, p['sides']+1), repeat=p['tosses']))
        favorable = [seq for seq in outcomes if any(x % 2 for x in seq)]
        opposite = [seq for seq in outcomes if all(x % 2 == 0 for x in seq)]
        assert len(favorable)+len(opposite) == len(outcomes)
        assert F(len(favorable), len(outcomes)) == 1-F(len(opposite), len(outcomes))
    assert len(outcomes) <= 36 and len(outcomes) == len(set(outcomes))
    if case['mode'] == 'total':
        return F(len(outcomes))
    if case['mode'] == 'favorable':
        return F(len(favorable))
    assert case['mode'] == 'probability'
    return F(len(favorable), len(outcomes))


def main():
    path = next((ROOT/'backend/data/kb/09_статистика_и_вероятность').glob('9_3*'))
    sub = next(s for s in json.loads(path.read_text())['subtopics'] if s['subtopic_id'] == '9.3.1')
    cards = {e['id']: e for pool in ('examples', 'assessment_pool') for e in sub[pool]}
    cases = json.loads((ROOT/'docs/kb_checks/probability_batch_06.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer']
        expected = enumerate_case(case)
        assert numbers(card['answer']) == {expected}, case['id']
    dice = list(product(range(1, 7), repeat=2))
    coin = list(product((0, 1), repeat=2))
    pairs = list(combinations(range(8), 2))
    # Independent checks for all 12 existing assessment cards, including the changed diagnostics.
    expected = {
        1: {F(sum(x % 3 == 0 for x in range(1, 13)), 12)},
        2: {F(12, 30)},
        3: {1-F(85, 100)},
        4: {F(len(dice)), F(sum(pair == (6, 6) for pair in dice), len(dice))},
        5: {F(5+7, 8+5+7)},
        6: {F(sum(x % 4 == 0 or x % 5 == 0 for x in range(1, 21)))},
        7: {F(sum(sum(pair) > 9 for pair in dice))},
        8: {F(len((0, 1)))},
        9: {F(len(list(product(range(1, 7), (0, 1)))))},
        10: {F(sum(a < 5 and b < 5 for a, b in pairs), len(pairs))},
        11: {1-F(12, 100)},
        12: {F(sum(6 in pair for pair in dice), len(dice))},
    }
    for i, value in expected.items():
        card = cards[f'A-9.3.1-{i:02}']
        assert numbers(card['answer']) == value, card['id']
        assert card['diagnostic']['isolates'] == card['skill_id']
        for wrong in card['diagnostic']['distractors']:
            assert numbers(wrong['answer']) != value, card['id']
    assert len(coin) == 4
    for pool in ('examples', 'assessment_pool'):
        for skill in sub['skills']:
            assert {e['difficulty'] for e in sub[pool] if e['skill_id'] == skill['skill_id']} == {1, 2, 3}
    print('OK: 7 new cards and all 12 diagnostic answers; elementary outcomes enumerated; levels complete.')


if __name__ == '__main__':
    main()
