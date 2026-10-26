"""Verify the batch's original equations with exact arithmetic and current bank answers."""
from __future__ import annotations

import ast
import json
import operator
import re
from collections import Counter
from fractions import Fraction
from math import isqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow}


def evaluate(expression: str, x: Fraction) -> Fraction:
    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return Fraction(node.value)
        if isinstance(node, ast.Name) and node.id == 'x':
            return x
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'F' and len(node.args) == 2 and not node.keywords:
            return visit(node.args[0]) / visit(node.args[1])
        raise ValueError(f'Unsupported expression: {expression}')
    return visit(ast.parse(expression, mode='eval').body)


def numbers(answer: str) -> set[Fraction]:
    value = answer.replace('$', '').replace('{,}', '.').replace('\\ ', '').strip()
    value = re.sub(r'\\(?:dfrac|frac)\{(-?\d+)\}\{(\d+)\}', r'\1/\2', value)
    return {Fraction(part.strip()) for part in value.split(';')}


def main() -> None:
    cards = {}
    ids = []
    for path in (ROOT / 'backend/data/kb').rglob('*.json'):
        doc = json.loads(path.read_text())
        for sub in doc.get('subtopics', []):
            for pool in ('examples', 'assessment_pool'):
                for card in sub.get(pool, []):
                    if card.get('id'):
                        ids.append(card['id'])
                        cards[card['id']] = card
    assert not [ident for ident, count in Counter(ids).items() if count > 1], 'Duplicate IDs'
    cases = json.loads((ROOT / 'docs/kb_checks/equations_batch_02.json').read_text())
    for case in cases:
        card = cards[case['id']]
        assert card['statement'] == case['statement'] and card['answer'] == case['answer'], case['id']
        def delta(x):
            return evaluate(case['lhs'], x) - evaluate(case['rhs'], x)
        c = delta(Fraction(0))
        a = (delta(Fraction(2)) - 2 * delta(Fraction(1)) + c) / 2
        b = delta(Fraction(1)) - a - c
        for x in (Fraction(-2), Fraction(3), Fraction(1, 2)):
            assert delta(x) == a*x*x+b*x+c, case['id']
        disc = b*b - 4*a*c
        if a:
            if disc < 0:
                roots = set()
            else:
                n, d = isqrt(disc.numerator), isqrt(disc.denominator)
                assert n*n == disc.numerator and d*d == disc.denominator
                sqrt = Fraction(n, d)
                roots = {(-b-sqrt)/(2*a), (-b+sqrt)/(2*a)}
        elif b:
            roots = {-c/b}
        else:
            assert c != 0, 'Infinite roots require a separate check'
            roots = set()
        assert roots == {Fraction(v) for v in case['roots']}, case['id']
        assert all(delta(x) == 0 for x in roots), case['id']
        mode = case['mode']
        expected = roots if mode == 'roots' else {disc} if mode == 'discriminant' else {Fraction(len(roots))} if mode == 'count' else {Fraction(case['value'])}
        if mode == 'selected_root':
            assert Fraction(case['value']) in roots, case['id']
        assert numbers(card['answer']) == expected, case['id']
        if 'diagnostic' in card:
            assert card['diagnostic']['isolates'] == card['skill_id']
            for wrong in card['diagnostic']['distractors']:
                try:
                    assert numbers(wrong['answer']) != expected, case['id']
                except ValueError:
                    assert wrong['answer'] != card['answer'], case['id']
    print(f'OK: {len(cases)} original equations and current answers; {len(ids)} unique bank IDs.')


if __name__ == '__main__':
    main()
