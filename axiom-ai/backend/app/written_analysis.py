"""Bounded exact checks of written rational-equation steps.

Untrusted text is parsed into a small AST allowlist, never eval/sympify/parse_expr.
This reports observations about written operations, not mastery or exam marks.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any

import sympy as s

VERSION = 'written-rational-v1'
MAX_LENGTH = 600


class UnsupportedMath(ValueError):
    pass


def _group(text: str, index: int):
    if index >= len(text) or text[index] != '{':
        raise UnsupportedMath('Запишите аргументы дроби в фигурных скобках.')
    depth = 1
    for end in range(index+1, len(text)):
        depth += (text[end] == '{') - (text[end] == '}')
        if depth == 0:
            return text[index+1:end], end+1
    raise UnsupportedMath('Незакрытая скобка.')


def normalize(text: str, depth: int = 0) -> str:
    if depth > 8 or len(text) > MAX_LENGTH:
        raise UnsupportedMath('Слишком сложная запись для точной проверки пилота.')
    text = text.strip().replace('−', '-').replace('²', '^2').replace('³', '^3')
    text = re.sub(r'\\(?:left|right)', '', text)
    text = re.sub(r'\\(?:cdot|times)', '*', text).replace('·', '*').replace('×', '*')
    text = text.replace(r'\,', '').replace(r'\!', '').replace('{,}', '.')
    text = re.sub(r'(?<=\d),(?=\d)', '.', text)
    while match := re.search(r'\\(?:dfrac|frac|tfrac)', text):
        num, end = _group(text, match.end())
        den, stop = _group(text, end)
        text = text[:match.start()] + '(('+normalize(num, depth+1)+')/('+normalize(den, depth+1)+'))' + text[stop:]
    text = text.replace('{', '(').replace('}', ')').replace('^', '**')
    if re.search(r'\d\s+\d', text):
        raise UnsupportedMath('Неоднозначный пробел внутри числа.')
    text = re.sub(r'\s+', '', text)
    # Spaces cannot silently turn two digits into one number.
    if not re.fullmatch(r'[0-9xyztab+*/().-]+', text or '!'):
        raise UnsupportedMath('Эта запись пока не поддерживается точным разбором.')
    text = re.sub(r'(?<=[0-9xyztab)])(?=[xyztab(])', '*', text)
    text = re.sub(r'(?<=\))(?=\d)', '*', text)
    return text


@dataclass
class Expression:
    value: Any
    denominators: list[Any]
    raw: str


def expression(text: str, variable: Any) -> Expression:
    raw = normalize(text)
    if re.search(r'\d{13,}', raw):
        raise UnsupportedMath('Слишком большие числа.')
    try:
        tree = ast.parse(raw, mode='eval')
    except (SyntaxError, RecursionError) as exc:
        raise UnsupportedMath('Не удалось разобрать формулу.') from exc
    if sum(1 for _ in ast.walk(tree)) > 110:
        raise UnsupportedMath('Слишком длинное выражение.')
    denominators = []

    def read(node, depth=0):
        if depth > 16:
            raise UnsupportedMath('Слишком глубокие скобки.')
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return s.Rational(str(node.value))
        if isinstance(node, ast.Name) and node.id == str(variable):
            return variable
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = read(node.operand, depth+1)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            left, right = read(node.left, depth+1), read(node.right, depth+1)
            if isinstance(node.op, ast.Add): value = left+right
            elif isinstance(node.op, ast.Sub): value = left-right
            elif isinstance(node.op, ast.Mult): value = left*right
            elif isinstance(node.op, ast.Div):
                if right == 0: raise UnsupportedMath('Деление на ноль в записи.')
                denominators.append(right)
                value = left/right
            elif isinstance(node.op, ast.Pow):
                if not right.is_Integer or abs(right) > 4: raise UnsupportedMath('Поддерживаются только небольшие целые степени.')
                if left == 0 and right <= 0: raise UnsupportedMath('Нулевая основа с неположительной степенью не поддерживается.')
                if right < 0: denominators.append(left)
                value = left**right
            else: raise UnsupportedMath('Недопустимая операция.')
            for part in s.fraction(s.together(value)):
                poly = s.Poly(part, variable)
                if poly.degree() > 8 or any(abs(c.p) > 10**24 or c.q > 10**24 for c in poly.all_coeffs()):
                    raise UnsupportedMath('Слишком сложное выражение.')
            return value
        raise UnsupportedMath('Разрешены числа, одна переменная и арифметические операции.')
    try:
        return Expression(read(tree.body), denominators, raw)
    except (s.PolynomialError, TypeError, ZeroDivisionError) as exc:
        raise UnsupportedMath('Нужна рациональная алгебраическая запись.') from exc


def fragments(text: str):
    """Retain original line numbers; only explicit math islands or whole math lines."""
    result = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip(): continue
        islands = re.findall(r'\$([^$]+)\$|\\\((.*?)\\\)|\\\[(.*?)\\\]', line)
        if islands:
            for island in islands:
                value = next(part for part in island if part)
                result.append((number, ('Ответ: ' if re.match(r'^\s*ответ\b', line, re.I) else '') + value))
        else:
            result.append((number, line.strip().strip('$').rstrip('.')))
    return result


def _equation(text, variable):
    parts = text.split('=')
    if len(parts) != 2: raise UnsupportedMath('Нужна одна связь равенства на шаг.')
    return expression(parts[0], variable), expression(parts[1], variable)


def _roots(expr, variable):
    numerator = s.fraction(s.together(expr))[0]
    p = s.Poly(numerator, variable)
    if p.is_zero: return None  # infinitely many solutions; outside this pilot
    if p.degree() > 2: raise UnsupportedMath('Пока проверяются уравнения не выше второй степени.')
    if p.degree() == 0: return set()
    if p.degree() == 1:
        a, b = p.all_coeffs();return {-b/a}
    a, b, c = p.all_coeffs();disc = b*b-4*a*c
    if disc < 0: return set()
    return {s.simplify((-b+s.sqrt(disc))/(2*a)), s.simplify((-b-s.sqrt(disc))/(2*a))}


def _allowed(root, denominators, variable):
    return all(s.simplify(d.subs(variable, root)) != 0 for d in denominators)


def _solutions(left, right, variable, original_denominators):
    values = _roots(left.value-right.value, variable)
    if values is None: raise UnsupportedMath('Тождество требует отдельной интерпретации.')
    return {r for r in values if _allowed(r, [*original_denominators, *left.denominators, *right.denominators], variable)}


def _base_result():
    return {'version': VERSION, 'status': 'insufficient_data', 'steps': [], 'skill_observations': [],
            'first_error': None, 'focus_skill_id': None, 'method': None, 'mastery_claim': False,
            'summary': 'Недостаточно проверяемых шагов, чтобы указать причину. Можно перейти к уточняющим пробам.'}


def analyze_solution(statement: str, solution: str, final_answer: str = '') -> dict[str, Any]:
    result = _base_result()
    if re.search(r'\b(?:ученик|ученица|ошибк\w*|исправ\w*|опроверг\w*)\b', statement, re.I):
        result.update(status='unsupported', summary='Задание о чужом рассуждении требует отдельной интерпретации; приведённые ошибки нельзя автоматически приписывать вашему решению.')
        return result
    if len(statement) > 3000 or len(solution) > 12000 or len(final_answer) > 500:
        result['summary'] = 'Запись превышает размер, поддерживаемый пилотом.';return result
    try:
        source_math = next(part for _, part in fragments(statement) if '=' in part)
        letters = set(re.findall(r'[xyztab]', normalize(source_math.split('=')[0])))
        if len(letters) != 1: raise UnsupportedMath('Нужна одна переменная.')
        variable = s.Symbol(next(iter(letters)), real=True)
        original_left, original_right = _equation(source_math, variable)
        denominators = original_left.denominators + original_right.denominators
        if not any(variable in d.free_symbols for d in denominators): raise UnsupportedMath('В условии нет рационального уравнения с переменной в знаменателе.')
        if any(s.Poly(s.fraction(s.together(d))[0], variable).degree() > 1 for d in denominators):
            raise UnsupportedMath('Пилот поддерживает линейные множители знаменателя.')
        expected = _solutions(original_left, original_right, variable, denominators)
    except (UnsupportedMath, StopIteration, s.PolynomialError, ValueError, TypeError, RecursionError) as exc:
        result.update(status='unsupported', summary='Точный разбор этого условия пока не поддерживается. Можно использовать ручную диагностику.');return result
    previous = (original_left, original_right)
    previous_degree = s.Poly(s.fraction(s.together(original_left.value-original_right.value))[0], variable).degree()
    source_num = s.fraction(s.together(original_left.value))[0]
    unverified = 0
    checked = 0
    previous_verified_text = source_math

    def record(line, text, status, message, skill=None, kind='equation', before=None):
        nonlocal checked, previous_verified_text
        step = {'line': line, 'text': text, 'status': status, 'message': message, 'kind': kind, 'skill_id': skill}
        result['steps'].append(step)
        if status in {'correct', 'incorrect'}:
            checked += 1
            if skill:
                result['skill_observations'].append({'skill_id': skill, 'outcome': status,
                    'source': 'verified_written_transition', 'line': line, 'scope': 'this_operation', 'text': text})
        if status == 'incorrect' and result['first_error'] is None:
            result['first_error'] = {**step, 'earlier_unverified_steps': unverified, 'previous_text': before or previous_verified_text}
            result['focus_skill_id'] = skill
        if status == 'correct':
            previous_verified_text = text

    def final_values(text, line):
        text = re.sub(r'^\s*(?:ответ\s*:?\s*)?', '', text, flags=re.I).strip().strip('$').rstrip('.')
        if re.fullmatch(r'(?i)(?:корней|решений)\s+нет|нет\s+(?:корней|решений)|∅|\\emptyset', text): values = set()
        else:
            text = re.sub(r'^\s*'+str(variable)+r'\s*=\s*', '', text)
            if re.search(r',\s|\s,', text):
                raise UnsupportedMath('Неоднозначная запятая в итоговом ответе; используйте ; между корнями.')
            values = set()
            for part in text.split(';'):
                parsed = expression(part.strip(), variable)
                if parsed.value.free_symbols: raise UnsupportedMath('В ответе ожидаются числа.')
                values.add(parsed.value)
        if values == expected:
            record(line, text, 'correct', 'Итоговый ответ совпадает с решениями исходного уравнения на его ОДЗ.', kind='final_answer')
        else:
            excluded = any(not _allowed(r, denominators, variable) for r in values)
            record(line, text, 'incorrect', 'В ответ включён кандидат, запрещённый исходным знаменателем.' if excluded else 'Итоговый ответ не совпадает с решениями исходного уравнения.',
                   '11.1.2.s4' if excluded else None, kind='final_answer')

    written_fragments = fragments(solution)
    solution_lines = solution.splitlines()
    for line, text in written_fragments[:60]:
        if result['first_error']: break  # later consequences are not separate gaps
        raw = text.strip()
        if re.match(r'^ответ\b', raw, re.I):
            try: final_values(raw, line)
            except UnsupportedMath as exc:
                unverified += 1;record(line, raw, 'not_verified', str(exc))
            continue
        try:
            if re.search(r'\b(?:проверим|кандидат|пусть|если|случай)\b', solution_lines[line-1], re.I):
                unverified += 1
                record(line, raw, 'candidate', 'Это условное предположение или проверка кандидата, а не утверждённый переход.', kind='candidate')
                continue
            # Explicit domain restrictions are observations, not demanded wording.
            restriction = re.fullmatch(r'(?:ОДЗ\s*:?\s*)?([xyztab])\s*(?:!=|≠|\\ne(?:q)?)\s*(.+)', raw, flags=re.I)
            if restriction:
                if restriction[1] != str(variable): raise UnsupportedMath('Другая переменная в ограничении.')
                excluded = expression(restriction[2], variable).value
                if excluded.free_symbols: raise UnsupportedMath('Нужно числовое ограничение.')
                valid = not _allowed(excluded, denominators, variable)
                # Unnecessary exclusions may be harmless if they remove no solutions;
                # do not label them a proven knowledge gap from this line alone.
                if valid: record(line, raw, 'correct', 'Указано запрещённое значение исходного знаменателя.', '2.1.2.s1', 'domain')
                else: unverified += 1;record(line, raw, 'not_verified', 'Это ограничение не следует непосредственно из исходного знаменателя.', kind='domain')
                continue
            if '=' not in raw: raise UnsupportedMath('В этом фрагменте нет однозначного равенства.')
            left, right = _equation(raw, variable)
            has_fraction = bool(left.denominators or right.denominators)
            left_matches_source = s.cancel(left.value-original_left.value) == 0
            # Factoring is an identity about a polynomial, not an equation whose
            # roots should match the original problem.
            is_factor = (s.cancel(left.value-source_num) == 0 and right.value.has(variable)
                         and s.Poly(source_num, variable).degree() == 2
                         and not right.denominators and ('*(' in right.raw or re.search(r'\)\*\*[234]', right.raw))
                         and s.Poly(right.value, variable).degree() == 2)
            is_cancel = has_fraction and left_matches_source and not right.denominators and bool(right.value.free_symbols)
            if is_factor or is_cancel:
                skill = '2.2.4.s3' if is_factor and s.Poly(source_num, variable).coeff_monomial(variable) == 0 else None if is_factor else '2.3.1.s2'
                valid = s.cancel(left.value-right.value) == 0
                record(line, raw, 'correct' if valid else 'incorrect', 'Алгебраическое тождество верно на исходном ОДЗ.' if valid else 'Левая и правая части не тождественно равны на исходном ОДЗ.', skill, 'factoring' if is_factor else 'cancellation')
                result['method'] = 'factor_cancel'
                continue
            if left.value == variable and not right.value.free_symbols and previous_degree == 2:
                # A quadratic method can list candidates (including excluded ones)
                # before filtering them. This is not a wrong final answer yet.
                unverified += 1;record(line, raw, 'candidate', 'Это запись кандидата; проверка отбора зависит от итогового ответа.', kind='candidate')
                continue
            values = _solutions(left, right, variable, denominators)
            valid = values == expected
            polynomial = s.Poly(s.fraction(s.together(left.value-right.value))[0], variable)
            degree = polynomial.degree()
            method = 'clear_denominator' if not has_fraction and degree == 2 else 'factor_cancel' if degree <= 1 else None
            if method: result['method'] = result['method'] or method
            # Identity of solution sets establishes equivalence, but only clear
            # operations get skill attribution. Otherwise probes must disambiguate.
            prior_fraction = bool(previous[0].denominators or previous[1].denominators)
            skill = '2.3.1.s2' if prior_fraction and degree <= 1 else '3.1.1.s1' if previous_degree <= 1 else None
            if not valid and method == 'clear_denominator': skill = None
            record(line, raw, 'correct' if valid else 'incorrect', 'Шаг сохраняет решения на исходном ОДЗ.' if valid else 'Этот шаг изменяет множество решений на исходном ОДЗ.', skill, before=None)
            previous = (left, right);previous_degree = degree
        except (UnsupportedMath, s.PolynomialError, ValueError, TypeError, RecursionError, OverflowError) as exc:
            unverified += 1;record(line, raw, 'not_verified', str(exc)[:200])
    if len(written_fragments) > 60 and not result['first_error']:
        unverified += 1
        record(None, 'Оставшиеся фрагменты', 'not_verified', 'Проверены первые 60 фрагментов; оставшаяся запись не оценена.')
    if final_answer.strip() and not result['first_error']:
        try: final_values(final_answer, None)
        except (UnsupportedMath, ValueError, s.PolynomialError) as exc:
            unverified += 1;record(None, final_answer, 'not_verified', str(exc))
    result['status'] = 'error_found' if result['first_error'] else 'partially_verified' if unverified and checked else 'verified_steps' if checked else 'insufficient_data'
    if result['first_error']:
        result['summary'] = 'Обнаружен неверный проверяемый переход. Связанный навык — гипотеза для уточняющих проб, а не окончательный диагноз.'
        if result['first_error']['earlier_unverified_steps']:
            result['summary'] += ' Перед ним есть фрагменты, которые не удалось проверить.'
    elif checked:
        result['summary'] = 'Проверяемые шаги согласуются с исходным уравнением. Непроверенные фрагменты и полнота обоснования требуют отдельной оценки.'
    return result


def analyze_for_task(task: dict[str, Any], solution: str | dict[str, Any], final_answer: str = ''):
    ids = task.get('skill_ids', []) + [str(task.get('skill_id', ''))]
    source = task.get('condition') or task.get('statement') or ''
    relevant = str(task.get('subtopic_id', '')).startswith('11.1.2') or any(sid.startswith('11.1.2.') for sid in ids)
    if not relevant:
        return None
    if isinstance(solution, dict):
        solution = '\n'.join(str(step.get('latex', '')) for step in solution.get('steps', []))
    return analyze_solution(source, solution, final_answer)
