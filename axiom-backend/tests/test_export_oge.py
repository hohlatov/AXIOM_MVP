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
