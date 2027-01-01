"""Короткие ответы GigaChat без явных полей приходят пустыми: вопрос по заданию и проверка решения передают поля сами."""
import json

from app import llm
from app.practice_question import clean_tail, respond
from app.skills import SkillsService

CARD = {"statement": "Вычисли 3/5+1/5.", "skill": "Сложение дробей", "answer": "4/5"}


def service(monkeypatch, *replies):
    seen, queue = [], list(replies)

    def complete(**kwargs):
        seen.append(kwargs.get("json_fields"))
        return json.dumps(queue.pop(0), ensure_ascii=False)
    monkeypatch.setattr(llm, "complete", complete)
    skills = SkillsService.__new__(SkillsService)
    monkeypatch.setattr(llm, "has_key", lambda: True)
    skills.mock, skills.default_model = False, "m"
    return skills, seen


def test_question_passes_fields_and_accepts_text_verdict(monkeypatch):
    skills, seen = service(monkeypatch, {"reply": "Сложи числители.\n\"”\n\\endobj"}, {"allow": "true"})
    assert respond(skills, CARD, "С чего начать?", "", "", []) == ("Сложи числители.", True)
    assert seen == [{"reply": "text"}, {"allow": "text"}]


def test_question_is_rejected_without_explicit_true(monkeypatch):
    for verdict in ("false", "", "возможно", None):
        skills, _ = service(monkeypatch, {"reply": "Сложи числители."}, {"allow": verdict})
        assert respond(skills, CARD, "С чего начать?", "", "", [])[1] is False


def test_question_never_shows_the_answer(monkeypatch):
    skills, seen = service(monkeypatch, {"reply": "Ответ 4/5"}, {"reply": "Получится $\\dfrac{4}{5}$"})
    reply, used = respond(skills, CARD, "Скажи ответ", "", "", [])
    assert not used and "4/5" not in reply and "dfrac" not in reply
    assert len(seen) == 2          # оба черновика отклонил фильтр: вторую модель не спрашиваем


def test_question_may_use_numbers_from_the_statement(monkeypatch):
    text = "У дробей $3/5$ и $1/5$ одинаковый знаменатель 5. Что нужно сделать с числителями?"
    skills, _ = service(monkeypatch, {"reply": text}, {"allow": "true"})
    assert respond(skills, CARD, "С чего начать?", "", "", []) == (text, True)


def test_review_normalizes_text_fields():
    reviewed = {"errors": "Потерян корень", "verdict": 'Неверно"', "next_step": 'Прочитай «свойство» и "правило"'}
    SkillsService._normalize_review(reviewed)
    assert reviewed == {"errors": ["Потерян корень"], "verdict": "Неверно", "next_step": 'Прочитай «свойство» и "правило"'}
    for empty in ("", "[]", "нет"):
        reviewed = {"errors": empty}
        SkillsService._normalize_review(reviewed)
        assert reviewed["errors"] == []


def test_tail_garbage_is_cut_and_text_is_kept():
    assert clean_tail("Оставь их.\n\\endlinesplitnextlineа дальше?\nendlinesplit") == "Оставь их."
    assert clean_tail('Сложи числители.\n    }\n"') == "Сложи числители."
    for text in ("Сравни треугольники.\nКакие стороны равны?", "Вспомни формулу $D=b^2-4ac$."):
        assert clean_tail(text) == text
