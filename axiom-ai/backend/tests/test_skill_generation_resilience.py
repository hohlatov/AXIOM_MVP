from pathlib import Path

from app.skills import SkillsService


KB_DIR = Path(__file__).resolve().parents[1] / "data" / "kb"


def test_normalizes_nested_task_and_common_aliases():
    normalized = SkillsService._normalize_generated_result({
        "task": {
            "condition": "Найдите значение $2+2$.",
            "correct_answer": "4",
            "explanation": "$2+2=4$.",
            "type": "number",
        }
    })

    assert normalized["statement"] == "Найдите значение $2+2$."
    assert normalized["answer"] == "4"
    assert normalized["solution"] == "$2+2=4$."
    assert normalized["answer_type"] == "number"
    assert SkillsService._valid_generated_task(normalized)


def test_infers_answer_type_when_only_type_is_missing():
    normalized = SkillsService._normalize_generated_result({
        "statement": "Найдите значение $2+2$.",
        "answer": "4",
        "solution": "$2+2=4$.",
    })

    assert normalized["answer_type"] == "text"
    assert SkillsService._valid_generated_task(normalized)


def test_detects_error_analysis_wording():
    assert SkillsService._is_error_analysis_task(
        "Найдите и исправьте ошибку в этом рассуждении."
    )
    assert not SkillsService._is_error_analysis_task(
        "Определите, какие числа являются натуральными."
    )


def test_semantic_judge_rejects_error_task_without_an_actual_error(monkeypatch):
    service = object.__new__(SkillsService)
    monkeypatch.setattr(service, "_chat_json", lambda *args, **kwargs: {
        "well_posed": True,
        "has_valid_solution": True,
        "has_actual_error": False,
        "reference_is_consistent": False,
        "reason": "Все утверждения в рассуждении верны.",
    })

    accepted, reason = service._judge_task_semantics({
        "statement": (
            "Натуральные числа начинаются с 1. Поэтому 0 не является натуральным, "
            "а 5 является натуральным. Найдите и исправьте ошибку в рассуждении."
        ),
        "answer": "Ошибки нет.",
        "solution": "Все утверждения верны.",
    })

    assert accepted is False
    assert "верны" in reason


def test_rejects_fill_the_gap_task_without_a_gap():
    issue = SkillsService._task_quality_issue({
        "statement": "Заполните пропуски в утверждении: натуральные числа начинаются с 1.",
        "answer": "1",
        "solution": "Первое натуральное число — 1.",
    })
    assert "пропуск" in issue


def test_semantic_judge_rejects_task_without_a_valid_natural_solution(monkeypatch):
    service = object.__new__(SkillsService)
    monkeypatch.setattr(service, "_chat_json", lambda *args, **kwargs: {
        "well_posed": True,
        "has_valid_solution": False,
        "has_actual_error": True,
        "reference_is_consistent": False,
        "reason": "$4x=x+8$ даёт $x=8/3$, натурального решения нет.",
    })
    accepted, reason = service._judge_task_semantics({
        "statement": "Натуральное число $x$, умноженное на 4, на 8 больше $x$. Найдите $x$.",
        "answer": "2",
        "solution": "$x=2$.",
    })
    assert accepted is False
    assert "8/3" in reason


def test_solves_linear_equation_and_rejects_wrong_reference():
    statement = "Решите уравнение $5(x-2)+3=2(x+1)+2x$."

    assert str(SkillsService._solve_simple_linear_equation(statement)) == "9"
    issue = SkillsService._task_quality_issue({
        "statement": statement,
        "answer": "$x=-1$",
        "solution": "После преобразования получаем $x=-1$.",
    })
    assert "x = 9" in issue


def test_exact_linear_check_overrides_incorrect_llm_verdict(monkeypatch):
    service = object.__new__(SkillsService)
    service.mock = False
    service._generated = {
        "task": {
            "statement": "Решите уравнение $5(x-2)+3=2(x+1)+2x$.",
            "answer": "$x=-1$",
            "solution": "Ошибочный старый эталон.",
            "answer_type": "number",
            "requires_solution": False,
            "skill": "Линейные уравнения",
        }
    }

    class PedagogyStub:
        @staticmethod
        def safe_format_context(_query):
            return ""

    service.pedagogy = PedagogyStub()
    monkeypatch.setattr(service, "_chat_json", lambda *args, **kwargs: {
        "correct": False,
        "assessment": "incorrect",
        "verdict": "Ответ неверен.",
        "errors": ["x=9 вместо x=-1"],
        "explanation": "Ошибочная проверка модели.",
        "next_step": "Решите заново.",
    })

    reviewed = service.check("task", "x=9", "")

    assert reviewed["correct"] is True
    assert reviewed["assessment"] == "correct"
    assert reviewed["errors"] == []


def test_evaluates_substitution_and_reads_last_calculation_result():
    statement = "Найдите значение выражения $2x-(3-4y)+y^2$ при $x=-1$, $y=-2$."
    expected = SkillsService._evaluate_substitution_task(statement)

    assert str(expected) == "-9"
    assert SkillsService._answer_matches_value("-2 - 3 - 8 + 4 = -13 + 4 = -9", expected)
    issue = SkillsService._task_quality_issue({
        "statement": statement,
        "answer": "-1",
        "solution": "Ошибочный эталон.",
    })
    assert "-9" in issue


def test_omitted_domain_restriction_cannot_be_graded_correct(monkeypatch):
    service = object.__new__(SkillsService)
    service.mock = False
    service._generated = {
        "task": {
            "statement": "Сократите дробь $\\frac{2x^2-8}{x^2-4}$ и укажите ОДЗ.",
            "answer": "$2$, $x\\ne\\pm2$",
            "solution": "$x\\ne\\pm2$, дробь равна $2$.",
            "answer_type": "text",
            "requires_solution": True,
            "skill": "Алгебраические дроби",
        }
    }

    class PedagogyStub:
        @staticmethod
        def safe_format_context(_query):
            return ""

    service.pedagogy = PedagogyStub()
    monkeypatch.setattr(service, "_chat_json", lambda *args, **kwargs: {
        "correct": True,
        "assessment": "correct",
        "verdict": "Ответ верный.",
        "errors": [],
        "explanation": "Дробь сокращена, ОДЗ якобы указано.",
        "next_step": "Дальше.",
    })

    reviewed = service.check("task", "", "2(x^2-4)/(x^2-4)=2")

    assert reviewed["assessment"] == "partial"
    assert reviewed["correct"] is False
    assert "ОДЗ" in reviewed["errors"][0]


def test_rejects_ambiguous_two_question_probability_wording():
    issue = SkillsService._task_quality_issue({
        "statement": (
            "В урне 12 шаров. Сколько равновозможных исходов, если случайным образом "
            "выбираются 3 шара? Найдите вероятность того, что все они белые."
        ),
        "answer": "7/44",
        "solution": "Используем сочетания.",
    })

    assert "неоднозначна" in issue


def test_rejects_undefined_equally_likely_outcomes():
    issue = SkillsService._task_quality_issue({
        "statement": (
            "В урне 10 шаров: 4 красных, 3 синих и 3 зелёных. "
            "Сколько равновозможных исходов при случайном выборе одного шара?"
        ),
        "answer": "10",
        "solution": "Каждый шар задаёт исход.",
    })

    assert "элементарного исхода" in issue


def test_rejects_urn_task_without_replacement_rule():
    issue = SkillsService._task_quality_issue({
        "statement": "В урне 7 белых и 5 чёрных шаров. Выбираются 3 шара. Найдите вероятность получить три белых.",
        "answer": "7/44",
        "solution": "Используем сочетания.",
    })

    assert "способ выбора" in issue


def test_bank_selection_prefers_exact_level_and_avoids_placeholders():
    subtopic = {
        "content_status": "authored",
        "assessment_pool": [
            {"id": "bad", "skill_id": "s1", "difficulty": 2, "status": "placeholder", "statement": "B", "answer": "2", "solution": "B", "answer_type": "number"},
            {"id": "near", "skill_id": "s1", "difficulty": 1, "status": "authored", "statement": "A", "answer": "1", "solution": "A", "answer_type": "number"},
            {"id": "exact", "skill_id": "s1", "difficulty": 2, "status": "authored", "statement": "C", "answer": "3", "solution": "C", "answer_type": "number"},
        ],
        "examples": [],
    }

    selected = SkillsService._select_bank_task(subtopic, "s1", 2, [], 0)

    assert selected["bank_task_id"] == "exact"
    assert selected["source"] == "bank"


def test_first_part_mapping_matches_oge_formats():
    assert SkillsService._oge_task_number("1.1.4") == 7
    assert SkillsService._oge_task_number("1.5.2") == 8
    assert SkillsService._oge_task_number("1.6.3") == 8
    assert SkillsService._oge_task_number("2.3.1") == 8
    assert SkillsService._oge_task_number("5.3.1") == 11


def test_graph_construction_uses_editor_but_graph_reading_does_not():
    graph = {"type": "cartesian", "elements": []}

    assert SkillsService._workspace_type(
        "5.2.1", graph, "Постройте график функции $y=2x-1$."
    ) == "graph"
    assert SkillsService._workspace_type(
        "5.2.1", graph, "На рисунке изображён график функции."
    ) == "short"
