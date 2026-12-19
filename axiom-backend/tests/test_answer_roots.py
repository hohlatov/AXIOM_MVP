"""Ответы с корнями (app/core/answer_roots.py): банк ОГЭ хранит их как «6√3» или приближённо — «5.196152»."""
import re

import pytest

from app.content.oge_import import load_bank
from app.core.answer_check import answers_match


@pytest.mark.parametrize("answer, correct, ok", [
    # эталон — приближение: точная запись и верные округления
    ("3√3", "5.196152", True), ("√27", "5.196152", True), ("3*sqrt(3)", "5.196152", True), (r"3\sqrt{3}", "5.196152", True),
    ("6√3/2", "5.196152", True), ("9/√3", "5.196152", True), (r"\frac{6\sqrt{3}}{2}", "5.196152", True), ("h = 3√3", "5.196152", True),
    ("2√13", "7.211103", True), ("√52", "7.211103", True), ("6√2", "8.485281", True),
    ("5,196", "5.196152", True), ("5,20", "5.196152", True), ("5,2", "5.196152", True), ("2", "1.999959", True), ("0,33", "0.333333", True),
    ("3√2", "5.196152", False), ("-3√3", "5.196152", False), ("5,19", "5.196152", False), ("5", "5.196152", False), ("0,3", "0.333333", False),
    # эталон с корнем
    ("6√3", "6√3", True), ("√108", "6√3", True), ("6*√3", "6√3", True), (r"6\sqrt3", "6√3", True), ("18/√3", "6√3", True), ("6 √ 3", "6√3", True),
    ("3√6", "6√3", False), ("6", "6√3", False), ("10,39", "6√3", False), ("√58", "√58", True),
    # «упростите»: нужен именно такой вид
    ("2√2", r"$2\sqrt{2}$", True), ("5√2", r"$5\sqrt2$", True), ("√50", r"$5\sqrt2$", False), ("√44", r"$\sqrt{44}$", True),
    ("2√11", r"$\sqrt{44}$", False), ("√5/5", r"$\dfrac{\sqrt5}{5}$", True), ("2√3<√13", r"$2\sqrt{3} < \sqrt{13}$", True),
    # не наш случай и мусор
    ("√4", "2", False), ("√", "5.196152", False), ("3√(", "5.196152", False), ("√(-3)", "5.196152", False), ("1/√0", "5.196152", False),
    ("(" * 79 + "√", "5.196152", False), ("√" * 5000, "5.196152", False),
])
def test_roots(answer, correct, ok):
    assert answers_match(answer, correct) is ok


def test_every_irrational_answer_of_the_bank_accepts_a_root():
    """№17 и №18: у каждого такого эталона есть запись √n, и она засчитывается."""
    found = 0
    for t in load_bank()["tasks"]:
        if t["oge_number"] in (17, 18) and re.fullmatch(r"\d+\.\d{6,}", t["answer"]):
            assert answers_match(f"√{round(float(t['answer']) ** 2)}", t["answer"]), t["external_id"]
            found += 1
    assert found == 14
