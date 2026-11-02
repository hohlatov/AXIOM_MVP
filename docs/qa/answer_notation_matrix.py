"""
Одна запись ответа — два проверщика: сравнение вердиктов (гипотеза E1, docs/qa/answer-notation.md).

Прогоняет одни и те же записи через серверную проверку (axiom-backend/app/core/answer_check.py — тренажёр,
быстрая проверка) и через разбор движка практики №6–15 (axiom-ai/backend/app: equation_math для нескольких
корней, practice_math для одного числа). Печатает таблицу в Markdown; строки, где проверщики расходятся
или ошибаются, помечены.

Это замер, а не тест: код не меняет и ничего не утверждает, всегда завершается с кодом 0.

Запуск из корня репозитория (нужен только sympy):
    docker run --rm -v "$PWD":/repo:ro -w /repo python:3.12-slim \
        sh -c "pip install -q sympy && python docs/qa/answer_notation_matrix.py"
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "axiom-ai" / "backend"))

# Серверный модуль грузим файлом: пакет app бэкенда тянет за собой БД и настройки, а здесь нужна только проверка.
_spec = importlib.util.spec_from_file_location("answer_check", ROOT / "axiom-backend/app/core/answer_check.py")
answer_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(answer_check)

from app.equation_math import answer_values  # noqa: E402  (движок практики, уравнения)
from app.practice_math import number  # noqa: E402  (движок практики, одно число)


def server(answer, correct):
    return answer_check.answers_match(answer, correct)


def practice_roots(answer, correct):
    try:
        return answer_values(answer) == answer_values(correct)
    except Exception:  # проверщик практики в этом случае ставит «неверно»
        return None


def practice_number(answer, correct):
    try:
        return number(answer) == number(correct)
    except Exception:
        return None


# (запись ученика, эталон, верна ли запись по смыслу, разбор практики)
CASES = [
    ("-6; 0", "-6; 0", True, practice_roots),
    ("0; -6", "-6; 0", True, practice_roots),
    ("-6, 0", "-6; 0", True, practice_roots),
    ("-6 и 0", "-6; 0", True, practice_roots),
    ("x=-6; x=0", "-6; 0", True, practice_roots),
    ("x1=-6; x2=0", "-6; 0", True, practice_roots),
    ("x₁=-6; x₂=0", "-6; 0", True, practice_roots),
    ("−6; 0", "-6; 0", True, practice_roots),
    ("-6,0", "-6; 0", None, practice_roots),
    ("-6 0", "-6; 0", None, practice_roots),
    ("-6 0", "-60", None, practice_roots),
    ("1 5", "15", None, practice_roots),
    ("2,5", "2.5", True, practice_number),
    ("2.5", "2.5", True, practice_number),
    ("5/2", "2.5", True, practice_number),
    ("2,50", "2.5", True, practice_number),
    ("2 1/2", "2.5", True, practice_number),
    ("x=2,5", "2.5", True, practice_number),
    ("2,5 см", "2.5", True, practice_number),
]

SHOW = {True: "верно", False: "неверно", None: "не разобрано → неверно"}


def main():
    print("| Запись ученика | Эталон | По смыслу | Тренажёр (сервер) | Практика | Замечание |")
    print("|---|---|---|---|---|---|")
    disagree = 0
    for answer, correct, meaning, practice in CASES:
        s, p = server(answer, correct), practice(answer, correct)
        notes = []
        if bool(s) != bool(p):
            notes.append("**вердикты расходятся**")
            disagree += 1
        if meaning is True and not (s and p):
            notes.append("верный ответ отклонён")
        if meaning is None and (s or p):
            notes.append("неоднозначная запись засчитана")
        print(f"| `{answer}` | `{correct}` | {'верно' if meaning else 'неоднозначно'} | {SHOW[s]} | {SHOW[p]} | "
              f"{'; '.join(notes)} |")
    print(f"\nВердикты расходятся в {disagree} из {len(CASES)} записей.")


if __name__ == "__main__":
    main()
