"""Предразбор устной записи математики (backend/app/spoken_math.py)."""
import sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from app.spoken_math import to_math
from app import misconception_dx as dx


def test_powers_and_division():
    assert "$5^8 / 5^4$" in to_math("Пять в восьмой делить на пять в четвёртой.")
    assert "$3^(-3)$" in to_math("Три в минус третьей степени — это минус 27")
    assert "$(3/4)^(-3)$" in to_math("Три четвёртых в минус третьей.")


def test_roots_and_fractions():
    assert "$4*sqrt(5) * 2*sqrt(5)$" in to_math("4 корня из 5 умножить на 2 корня из 5.")
    assert "$7*sqrt(2) - sqrt(2)$" in to_math("7 корней из 2 минус корень из 2.")
    assert "$1/4$" in to_math("Знаменатель одна четвёртая.")
    assert "1/27" in to_math("ответ одна двадцать седьмая")


def test_sequences_and_results():
    out = to_math("прогрессии 5, 9, …, 41? Беру (41 − 5) делить на 4, выходит 9.")
    assert "$5, 9, …, 41$" in out and "$(41 − 5) / 4 = 9$" in out
    assert "$a_1 = 5$" in to_math("a1 = 5, d = 3")


def test_existing_latex_untouched():
    s = "Считаю $3^2 \\cdot 3^3$: получаю $3^6 = 729$."
    assert to_math(s) == s


def test_diagnosis_on_spoken_text():
    r = dx.diagnose_text("1.5.2", "Пять в восьмой делить на пять в четвёртой. 8 делить на 4 — два, значит пять в квадрате, 25. В ответах 625.")
    assert r["status"] == "diagnosed" and r["candidates"][0]["id"] == "M-1.5.2-02"
    r = dx.diagnose_text("1.6.3", "4 корня из 5 умножить на 2 корня из 5. Четыре на два — восемь, корень остаётся, 8 корней из 5. В ответе просто 40.")
    assert r["status"] == "diagnosed" and r["candidates"][0]["id"] == "M-1.6.3-02"
