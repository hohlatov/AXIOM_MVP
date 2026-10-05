from app.skills import SkillsService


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
