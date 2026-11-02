import json
from pathlib import Path

from app import llm
from app.ai_tutor import AITutorService, _answer_from_broken_json

# Так ответил GigaChat 02.11: «\\frac» экранирован, «\cdot» — нет. Из-за «\c» JSON не разбирался, и ученик видел
# сырой ответ: «\\frac» рисовался как «frac23», а в конце висели «\n\nЖду твоего ответа!", "visual_spec": null}».
RAW = (r'{"answer": "Умножаем: $\\frac{2}{3}\cdot\\frac{4}{5}=\\frac{8}{15}$.\n\nХочешь разобрать ещё пример '
       r'или другую тему?\n\nЖду твоего ответа!", "visual_spec": null}')
FORMULA = r"$\frac{2}{3}\cdot\frac{4}{5}=\frac{8}{15}$"


def test_invalid_latex_escape_is_repaired_and_parsed():
    data = json.loads(llm.extract_json_object(RAW))
    assert FORMULA in data["answer"]
    assert "\n\nЖду твоего ответа!" in data["answer"] and "visual_spec" not in data["answer"]


def test_commands_that_look_like_json_escapes_are_kept():
    # \frac, \text, \neq, \right, \beta начинаются с допустимых \f \t \n \r \b — их тоже удваиваем
    raw = r'{"answer": "$\frac{1}{2}$, $x\neq 0$, $\text{см}$, $\left(a\right)$, $\beta$"}'
    answer = json.loads(llm.repair_latex_escapes(raw))["answer"]
    assert answer == r"$\frac{1}{2}$, $x\neq 0$, $\text{см}$, $\left(a\right)$, $\beta$"


def test_valid_json_and_real_escapes_are_untouched():
    valid = json.dumps({"answer": "Строка\nдругая, \"кавычки\", $\\frac12$, \u0434"}, ensure_ascii=True)
    assert llm.extract_json_object(valid) == valid
    assert llm.repair_latex_escapes(r'"a\nThe\tb\\c\u0441"') == r'"a\nThe\tb\\c\u0441"'


def test_mangled_frac_from_otherwise_valid_json_is_restored():
    # «{"answer": "$\frac12$"}» разбирается без ошибки, но \f становится переводом страницы
    parsed = json.loads('{"answer": "$\\frac12$ и \\ttab"}')["answer"]
    assert llm.restore_mangled_latex(parsed) == "$\\frac12$ и \ttab"


def test_answer_is_extracted_from_truncated_json():
    assert _answer_from_broken_json('{"answer": "Привет\\n\\nмир, $\\cdot$') == "Привет\n\nмир, $\\cdot$"
    assert _answer_from_broken_json("просто текст без JSON") == "просто текст без JSON"


def test_tutor_never_shows_raw_json(monkeypatch):
    tutor = AITutorService(Path(__file__).resolve().parents[1] / "data" / "kb")
    monkeypatch.setattr(tutor, "mock", False)
    monkeypatch.setattr(tutor.pedagogy, "search", lambda *a, **k: [])
    monkeypatch.setattr(llm, "complete", lambda **kw: RAW)
    answer = tutor.ask(message="Как умножить дроби 2/3 и 4/5?", history=[], subtopic_id=None)["answer"]
    assert FORMULA in answer and "\\n" not in answer and "visual_spec" not in answer and not answer.endswith('"')


def test_json_debris_at_the_end_of_answer_is_trimmed():
    # 02.11, ассистент: «…Какова координата точки C?\n    ',»
    assert llm.trim_answer_tail("Какова координата точки C?\n    ',") == "Какова координата точки C?"
    assert llm.trim_answer_tail("Ответ готов.\n  \",\n  }\n") == "Ответ готов."
    assert llm.trim_answer_tail('Слово "координата"') == 'Слово "координата"'   # кавычка в тексте — не обломок


def test_text_field_keeps_closing_dollar_and_drops_field_tail():
    fields = {"answer": "text", "visual_spec": "json"}
    assert llm._text_field("Ответ: $-5$", fields) == "Ответ: $-5$"
    assert llm._text_field("Точка C левее нуля на 5.\n    ',\n    'visual_spec': None", fields) == "Точка C левее нуля на 5."
