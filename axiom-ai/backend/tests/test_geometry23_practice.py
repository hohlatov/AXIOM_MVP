"""Задачи №23 «Стороны трапеции через общую высоту»: на рисунке настоящая трапеция, данные условия совпадают с чертежом."""
import math
import re

from app import geometry23_practice as g23
from app.main import bank_practice


def cards():
    found = [c for c in bank_practice.cards.values() if c['skill_id'] == '14.3.1.s4' and 'P23-' in c['id'] and c['difficulty'] >= 2]
    assert len(found) == 16
    return found


def angle(points, vertex, a, b):
    v, p, q = points[vertex], points[a], points[b]
    u, w = (p[0] - v[0], p[1] - v[1]), (q[0] - v[0], q[1] - v[1])
    return math.degrees(math.acos((u[0] * w[0] + u[1] * w[1]) / math.hypot(*u) / math.hypot(*w)))


def test_figure_is_a_real_trapezoid():
    for card in cards():
        spec = card['graph_spec']
        points = [spec['points'][s[0]] for s in spec['segments'][:4]]
        sides = [(points[(k + 1) % 4][0] - points[k][0], points[(k + 1) % 4][1] - points[k][1]) for k in range(4)]
        parallel = [abs(sides[k][0] * sides[k + 2][1] - sides[k][1] * sides[k + 2][0]) < 1e-6 for k in range(2)]
        assert sum(parallel) == 1, card['id']          # ровно одна пара параллельных сторон — не параллелограмм


def test_statement_matches_figure_and_answer():
    for card in cards():
        points, text = card['graph_spec']['points'], card['statement']
        pair = re.search(r'углы ([A-Z]{3}) и ([A-Z]{3}) равны (\d+)° и (\d+)°', text)
        given = [(pair[1], int(pair[3])), (pair[2], int(pair[4]))] if pair else \
            [(name, int(value)) for name, value in re.findall(r'угол ([A-Z]{3}) равен (\d+)°', text)]
        assert given, card['id']
        for name, value in given:
            assert abs(angle(points, name[1], name[0], name[2]) - value) < 1e-6, (card['id'], name)
        side = re.search(r'([A-Z]{2})=(\d+)√(\d)', text)
        assert abs(math.dist(points[side[1][0]], points[side[1][1]]) - int(side[2]) * math.sqrt(int(side[3]))) < 1e-6, card['id']
        if card['difficulty'] == 3:   # искомая боковая сторона — по рисунку
            asked = re.search(r'Найди ([A-Z]{2})\.', text)[1]
            assert abs(math.dist(points[asked[0]], points[asked[1]]) - float(card['answer'])) < 1e-6, card['id']
        else:                         # высота трапеции — расстояние между параллельными сторонами на рисунке
            spec = card['graph_spec']
            quad = [points[s[0]] for s in spec['segments'][:4]]
            k = next(k for k in range(2) if abs((quad[k + 1][0] - quad[k][0]) * (quad[(k + 3) % 4][1] - quad[k + 2][1])
                                                - (quad[k + 1][1] - quad[k][1]) * (quad[(k + 3) % 4][0] - quad[k + 2][0])) < 1e-6)
            p, q, r = quad[k], quad[k + 1], quad[k + 2]
            height = abs((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])) / math.dist(p, q)
            assert abs(height - float(card['answer'])) < 1e-6, card['id']
        assert g23.answer_matches(card, card['answer']) and not g23.answer_matches(card, '999'), card['id']
