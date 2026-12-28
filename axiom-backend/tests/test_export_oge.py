"""Экспорт банка ОГЭ: таблица из Markdown в условии превращается в данные задания (иначе ученик видит «| a | b |»)."""
from scripts.export_oge import split_markdown_table


def test_markdown_table_is_moved_out_of_the_condition():
    text = "Тариф в таблице.\n\n| Услуга | Цена |\n|---|---|\n| Переход | 0 руб. |\n| **Пакеты:** ||\n| SMS | 2 руб. |\n*примечание\nВопрос?"
    rest, table = split_markdown_table(text)
    assert table == {"headers": ["Услуга", "Цена"],
                     "rows": [["Переход", "0 руб."], ["Пакеты:", ""], ["SMS", "2 руб."]]}
    assert "|" not in rest and rest.startswith("Тариф в таблице.") and rest.endswith("Вопрос?")


def test_text_without_a_real_table_is_left_alone():
    for text in ("Без таблицы", "| не таблица, нет разделителя |\n| строка |", ""):
        assert split_markdown_table(text) == (text, None)


def test_answers_and_solutions_are_readable_for_students():
    r"""Ответ-список из банка («['1/3', 3]») не засчитывал верный ответ и показывался ученику как код; формулы без
    разметки в решении («\frac{1}{3}») тоже. После экспорта: «1/3; 3» и «1/3»."""
    from app.core.answer_check import task_answer_matches
    from scripts.export_oge import answer_text, plain_tex

    assert answer_text(["1/3", 3]) == "1/3; 3" and answer_text(5) == "5" and answer_text("[-4; +∞)") == "[-4; +∞)"
    assert task_answer_matches("3; 1/3", answer_text(["1/3", 3])) and task_answer_matches("1/3, 3", answer_text(["1/3", 3]))
    assert plain_tex(r"Ответ: \frac{1}{3}, 3.") == "Ответ: 1/3, 3."
    assert plain_tex(r"знаку \le, затем \(\frac{1}{2}\) и $$\sqrt{4}$$") == r"знаку ≤, затем \(\frac{1}{2}\) и $$\sqrt{4}$$"


def test_tasks_without_the_inequality_are_marked_hidden():
    """У 18 заданий №13 в банке нет самого неравенства — решить нельзя. Экспорт их помечает, импорт снимает с выдачи."""
    from scripts.export_oge import broken_reason

    assert broken_reason(13, "Решите неравенство и укажите номер рисунка, на котором изображено множество его решений.")
    assert broken_reason(13, "Решите неравенство $2x - 3 > 5$ и укажите номер рисунка.") is None
    assert broken_reason(9, "Решите уравнение") is None


def test_number_6_with_an_endless_answer_is_marked_hidden():
    r"""№6: ответ 72/7 записан как 10,285, а об округлении в условии ни слова. На ОГЭ таких ответов нет."""
    from scripts.export_oge import broken_reason

    text = r"Найдите значение выражения $$\frac{1}{\frac{1}{18} + \frac{1}{24}}$$."
    assert broken_reason(6, text, r"$$\frac{72}{7} \approx 10,285$$.\nОтвет: 10,285.")
    assert broken_reason(6, text, r"$$\frac{69}{8} = 8,625$$.\nОтвет: 8,625.") is None
    assert broken_reason(14, "Ответ округлите до целых.", r"$$x \approx 57$$") is None
