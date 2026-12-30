"""Диагностика заблуждений по подписям каталога (backend/app/misconception_dx.py)."""
import json
from pathlib import Path

from app import misconception_dx as dx

ROOT = Path(__file__).resolve().parents[2]


def test_catalog_loads_and_covers_subtopics():
    items = dx.entries()
    assert len(items) >= 515
    assert len({m["id"] for m in items}) == len(items)
    kb = {sub["subtopic_id"] for f in (ROOT / "backend/data/kb").glob("[01][0-9]_*/*.json") if f.parent.name[:2] <= "14"
          for sub in json.loads(f.read_text(encoding="utf-8"))["subtopics"] if sub.get("common_errors")}
    assert kb <= {m["subtopic_id"] for m in items}          # разделы ОГЭ (1–14) покрыты целиком


def test_template_unify_binds_numbers():
    t = dx.template("(a^m)^n"); e = dx.parse_struct("(2^3)^2")
    assert dx.unify(t, e, {}) == {"a": 2, "m": 3, "n": 2}
    assert dx.template("n") is None            # голый параметр — не шаблон
    assert dx.template("S_n") is None


def test_text_power_of_power():
    r = dx.diagnose_text("1.5.2", "Задание: найди значение $(2^3)^2$. Показатели складываем, $3 + 2 = 5$, получается $2^5 = 32$. А в ответах 64.")
    assert r["status"] == "diagnosed" and r["candidates"][0]["id"] == "M-1.5.2-03"


def test_text_quadratic_roots_sign_of_b():
    r = dx.diagnose_text("3.2.2", "Решаю $x^2 - 5x + 6 = 0$. $D = 1$. Корни: $x = \\frac{-5 \\pm 1}{2}$, то есть $-2$ и $-3$. В ответе $2$ и $3$.")
    assert r["status"] == "diagnosed" and r["candidates"][0]["id"] == "M-3.2.2-01"


def test_text_abstains_without_computation():
    r = dx.diagnose_text("1.6.2", "Привет! Не понимаю, зачем вообще нужны корни. Можешь объяснить, где они в жизни?")
    assert r["status"] == "abstain" and r["candidates"] == []


def test_text_abstains_when_value_is_correct():
    r = dx.diagnose_text("1.5.2", "Вычислил $(2^3)^2 = 2^6 = 64$, правильно?")
    assert r["status"] == "abstain"


NEW_SUBTOPICS = ("1.2.", "1.4.", "2.2.", "2.3.", "3.1.")   # для остальных пример подписи проверен при добавлении


def test_new_value_signatures_diagnose_wrong_answer_only():
    """Ошибочный ответ из примера подписи даёт ровно это заблуждение, верный — ни одного."""
    checked = 0
    for m in dx.entries():
        if not m["subtopic_id"].startswith(NEW_SUBTOPICS) or m["signature"]["kind"] != "value":
            continue
        ex = m["signature"]["example"]
        for answer, expected in ((ex["student_answer"], [m["id"]]), (ex["correct_answer"], [])):
            a = answer if answer.startswith("$") or not any(c.isdigit() for c in answer) else f"${answer}$"
            r = dx.diagnose_text(m["subtopic_id"], f"{ex['task']} — у меня получилось {a}")
            assert [c["id"] for c in r["candidates"]] == expected, (m["id"], answer, r)
        checked += 1
    assert checked >= 20


def test_equation_right_side_is_not_taken_for_answer():
    r = dx.diagnose_text("3.1.1", "Помоги решить $4x = 20$")
    assert r["status"] == "abstain"


def test_correct_multistep_solutions_get_no_diagnosis():
    for sub, text in [
        ("3.1.1", "Решаю $3x + 5 = 20$, переношу: $3x = 15$, значит $x = 5$"),
        ("3.1.1", "$\\frac{x}{2} + 3 = 7$, значит $x + 6 = 14$, получается $x = 8$"),
        ("3.1.2", "$7x + 2 = 3x + 22$, $4x = 20$, ответ $x = 5$"),
    ]:
        assert dx.diagnose_text(sub, text)["candidates"] == [], text


def test_inequality_sign_not_flipped():
    r = dx.diagnose_text("4.2.1", "Решаю $-5x > -180$, поделил и получил $x > 36$")
    assert [c["id"] for c in r["candidates"]] == ["M-4.2.1-01"]
    r = dx.diagnose_text("4.1.1", "$-x \\ge 2$, значит $x \\ge -2$")
    assert [c["id"] for c in r["candidates"]] == ["M-4.1.1-02"]


def test_inequality_correct_or_positive_coefficient_gets_no_diagnosis():
    for text in ["$-5x > -180$, значит $x < 36$", "$5x > 180$, значит $x > 36$", "$3 - x > 5$, $-x > 2$, $x < -2$",
                 "Как решать $-5x > -180$?", "$-5x > -180$. В ответах $x < 36$"]:
        assert dx.diagnose_text("4.2.1", text)["candidates"] == [], text


def test_task_equation_is_not_the_answer():
    for text in ("$x^2 = 81$, значит $x = \\pm 9$", "x² = 144, x = 12 и x = −12"):
        assert dx.diagnose_text("3.2.1", text)["status"] == "abstain", text
    assert dx.diagnose_text("3.2.1", "x^2 = 81, x = 81")["status"] == "diagnosed"


def test_letter_other_than_x_and_fraction_division():
    assert dx.diagnose_text("2.2.4", "(a+6)^2 = a^2 + 36")["candidates"][0]["id"] == "M-2.2.4-01"
    assert dx.diagnose_text("1.2.4", "Вычислите: 4/9 : 2/3. Получается 8/27")["candidates"][0]["id"] == "M-1.2.4-01"


def test_plain_text_inequality():
    assert dx.diagnose_text("4.2.1", "-4x < 20. x<-5")["candidates"][0]["id"] == "M-4.2.1-01"
    assert dx.diagnose_text("4.2.1", "-2x < 14, x < -7... ой, нет, x > -7")["status"] == "abstain"
    assert dx.diagnose_text("4.2.1", "-4x < 20, x > -5")["status"] == "abstain"


def test_lost_root_and_sibling_subtopic():
    assert dx.diagnose_text("3.2.1", "x^2 = 81, x = 9")["candidates"][0]["id"] == "M-3.2.1-04"
    assert dx.diagnose_text("3.2.1", "x^2 - 6x = 0, делю на x, x = 6")["candidates"][0]["id"] == "M-3.2.1-03"
    assert dx.diagnose_text("3.2.1", "x^2 - 6x = 0, x = 0 или x = 6")["status"] == "abstain"
    r = dx.diagnose_text("2.2.5", "Разложите на множители: x^2 - 49. (x-7)^2")     # правило из соседней подтемы 2.2.4
    assert r["candidates"][0]["id"] == "M-2.2.4-03" and r["via"] == "2.2.4"
    assert dx.diagnose_text("2.2.5", "x^2 - 49 = (x - 7)(x + 7)")["status"] == "abstain"


def test_new_signatures_and_correct_answers():
    assert dx.diagnose_text("2.2.2", "8 - (3x - 4) = 8 - 3x - 4 = 4 - 3x")["candidates"][0]["id"] == "M-2.2.2-01"
    assert dx.diagnose_text("2.2.2", "8 - (3x - 4) = 8 - 3x + 4 = 12 - 3x")["status"] == "abstain"
    assert dx.diagnose_text("3.1.1", "-3x = 24, x = 8")["candidates"][0]["id"] == "M-3.1.1-05"
    assert dx.diagnose_text("3.1.1", "-3x = 24, x = -8")["status"] == "abstain"
    assert dx.diagnose_text("2.2.4", "(a+6)^2 = a^2 + 6a + 36")["candidates"][0]["id"] == "M-2.2.4-05"
    assert dx.diagnose_text("1.6.3", "√50 + √8 = √58")["candidates"][0]["id"] == "M-1.6.3-01"
    assert dx.diagnose_text("1.6.3", "√50 + √8 = 5√2 + 2√2 = 7√2")["status"] == "abstain"


def test_no_diagnosis_when_error_is_elsewhere():
    ok = "Вычислите: 5/6 + 1/4. Общий знаменатель 12, тогда 5/6 это 10/12, а 1/4 это 3/12, в сумме 13/12, то есть одна целая и 1/12."
    assert dx.diagnose_text("1.2.3", ok)["status"] == "abstain"                # 1/4 — число из задания, а не результат
    slip = "Упростите: 15 - (4y - 7). Раскрываю скобки: 15 − 4y + 7, а потом 15 и 7 вычитаю, получается 8 − 4y."
    assert dx.diagnose_text("2.2.2", slip)["status"] == "abstain"              # скобки раскрыты верно, ошибка в арифметике
    out = "Упростите: sqrt(27) + sqrt(48). Из √27 выношу 9, получается 9√3."
    r = dx.diagnose_text("1.6.3", out)                                         # вынесение без извлечения корня, а не внесение под корень
    assert r["status"] == "diagnosed" and r["candidates"][0]["id"] == "M-1.6.2-03"
    assert dx.diagnose_text("2.2.2", "15 - (4y - 7) = 15 - 4y - 7 = 8 - 4y")["candidates"][0]["id"] == "M-2.2.2-01"


def test_round_four_signatures():
    cases = [("1.6.3", "5√2 + 2√2 = 10√2", "M-1.6.3-09"), ("1.6.3", "5√3 + 2√3 = 7√6", "M-1.6.3-10"),
             ("1.2.3", "3/5 + 2/7 = 6/35", "M-1.2.3-06"), ("2.2.5", "x^2 - 36 = (x - 18)(x + 18)", "M-2.2.5-06"),
             ("2.2.2", "8 - (3x - 4) = 8 + 3x - 4 = 4 + 3x", "M-2.2.2-05"), ("3.1.1", "-3x = 24, x = -72", "M-3.1.1-06"),
             ("4.2.1", "-7x < 35, значит x > 5", "M-4.2.1-05"), ("1.5.2", "(3^2)^4 = 3^16", "M-1.5.2-10"),
             ("3.1.1", "Решите уравнение: 5(x - 2) = 35. 5x - 2 = 35, 5x = 37, x = 7,4", "M-3.1.1-03")]
    for sub, text, mid in cases:
        r = dx.diagnose_text(sub, text)
        assert [c["id"] for c in r["candidates"]] == [mid], (text, r)
    for sub, text in [("1.6.3", "5√2 + 2√2 = 7√2"), ("4.2.1", "-7x < 35, значит x > -5"), ("3.1.1", "-3x = 24, x = -8"),
                      ("1.6.3", "при сложении 2√3 + 3√3 = 5√3, а при умножении получил 6√3")]:
        assert dx.diagnose_text(sub, text)["status"] == "abstain", text


def test_round_five_new_topics():
    cases = [("1.1.6", "Вычислите: $-12 - (-5)$. -12-5 будет -17", "M-1.1.6-02"),
             ("1.1.6", "Вычислите: $5 - 3 \\cdot (-4)$. 5-3=2, 2*(-4)=-8", "M-1.1.6-03"),
             ("1.2.6", "Вычислите: $\\frac{1}{2} + \\frac{1}{3} \\cdot \\frac{3}{4}$. 1/2 + 1/3 = 5/6, 5/6 · 3/4 = 15/24 = 5/8", "M-1.2.6-01"),
             ("2.1.1", "Найдите значение выражения $3 + 2 · x^2$ при $x = −4$. 3+2*(-16)=-29", "M-2.1.1-03"),
             ("1.3.5", "Запишите десятичной дробью: $\\frac{3}{8}$. получается 0,38", "M-1.3.5-04"),
             ("1.6.2", "Вынесите множитель из-под корня: $\\sqrt{48}$. 48=16*3 значит 16√3", "M-1.6.2-03"),
             ("2.2.3", "Раскройте скобки: $(x + 4)(x + 6)$. получается x^2 + 10x + 10", "M-2.2.3-05"),
             ("2.3.2", "Упростите: $2/x + 7/x$. числители складываю, знаменатели тоже, 9/x^2", "M-2.3.2-05"),
             ("3.1.1", "Решите уравнение: $x/4 + 3 = 8$. x/4=5, x=5/4", "M-3.1.1-07"),
             ("6.2.1", "Арифметическая прогрессия: $14, 9, 4, …$ Найдите разность. разность: 14 − 9 = 5, значит d = 5", "M-6.2.1-01"),
             ("6.3.2", "Найдите сумму первых $5$ членов геометрической прогрессии: первый член $2$, знаменатель $3$. S5 = 2 · (3^5 − 1)/(3 + 1) = 2 · 242/4 = 121", "M-6.3.2-08"),
             ("1.5.2", "Вычислите: $10^0$. Десять в нулевой степени это десять, само число не меняется, получается 10.", "M-1.5.2-11")]
    for sub, text, mid in cases:
        r = dx.diagnose_text(sub, text)
        assert [c["id"] for c in r["candidates"]] == [mid], (text, r)
    # верный итог после промежуточных чисел — не ошибка; деление не принимается за произведение
    for sub, text in [("1.5.1", "Вычислите: $-4^2$. 4 в квадрате это 16, минус перед ним, будет минус 16"),
                      ("1.5.1", "Вычислите: $-4^2$. Тут минус не в скобках, так что сначала 4 в квадрате, а потом минус, получается -16."),
                      ("1.5.2", "Вычислите: $7^0$. Любое число, кроме нуля, в нулевой степени равно единице, значит 1."),
                      ("6.3.2", "Найдите сумму первых $4$ членов геометрической прогрессии: первый член $3$, знаменатель $2$. Выписываю члены: 3, 6, 12, 24, складываю и получаю 45."),
                      ("1.3.4", "Вычислите: $0,4 \\cdot 0,3$. 0,4 · 0,3 = 0,7, потому что 4 + 3 = 7"),
                      ("1.1.6", "Вычислите: $5 - 3 \\cdot (-4)$. 3·(−4) = −12, 5 − (−12) = 17")]:
        assert dx.diagnose_text(sub, text)["status"] == "abstain", text
    # цитата верного ответа итогом ученика не считается
    r = dx.diagnose_text("1.5.2", "Надо вычислить $2^3 + 2^3$. У меня $2^{3+3} = 2^6 = 64$, а калькулятор показывает $16$.")
    assert [c["id"] for c in r["candidates"]] == ["M-1.5.2-04"]


def test_rejected_value_and_spoken_division():
    ok = "Вычислите: $0,7 \\cdot 0,4$. Семь на четыре двадцать восемь, а знаков после запятой всего два, так что 0,28, а не 2,8."
    assert dx.diagnose_text("1.3.4", ok)["status"] == "abstain"                # отвергнутое значение — не ответ
    ok = "Решите уравнение: $x/3 + 4 = 10$. Переношу четвёрку с минусом, икс на три равно шести, значит икс это шесть умножить на три, восемнадцать."
    assert dx.diagnose_text("3.1.1", ok)["status"] == "abstain"                # «икс на три» — деление
    r = dx.diagnose_text("1.5.2", "Вычислите: $9^0$. 9^0 = 9, любое число в нулевой степени равно самому себе.")
    assert [c["id"] for c in r["candidates"]] == ["M-1.5.2-11"]


def test_geometry_word_tasks():
    cases = [("10.2.3", "Катеты прямоугольного треугольника 6 и 8. Найдите гипотенузу. 36 + 64 = 100, ответ 100", "M-10.2.3-02"),
             ("10.2.3", "Катеты прямоугольного треугольника 3 и 4. Найдите гипотенузу. 3 + 4 = 7", "M-10.2.3-03"),
             ("10.2.3", "В прямоугольном треугольнике гипотенуза 13, один катет 5. Найдите другой катет. 169 + 25 = 194, корень из 194", "M-10.2.3-01"),
             ("10.1.1", "Один из смежных углов равен $70^\\circ$. Найдите другой. 90 − 70 = 20", "M-10.1.1-03"),
             ("10.2.5", "Основание треугольника 8, высота к нему 5. Найдите площадь. 8 · 5 = 40", "M-10.2.5-01"),
             ("10.3.2", "Диагонали ромба 6 и 8. Найдите площадь. 6 · 8 = 48", "M-10.3.2-01"),
             ("10.3.2", "Диагонали ромба 6 и 8. Найдите его сторону. 36 + 64 = 100, сторона 10", "M-10.3.2-03"),
             ("10.4.1", "Диаметр круга 10. Найдите его площадь. получается 100π", "M-10.4.1-01"),
             ("10.5.1", "Найдите расстояние между $A(1;2)$ и $B(4;6)$. 9 + 16 = 25", "M-10.5.1-01")]
    for sub, text, mid in cases:
        r = dx.diagnose_text(sub, text)
        assert [c["id"] for c in r["candidates"]] == [mid], (text, r)
    for sub, text in [("10.2.3", "Катеты прямоугольного треугольника 6 и 8. Найдите гипотенузу. 36 + 64 = 100, корень из 100 это 10"),
                      ("10.2.5", "Основание треугольника 8, высота к нему 5. Найдите площадь. 8 · 5 = 40, пополам 20"),
                      ("10.1.1", "Один из смежных углов равен $70^\\circ$. Найдите другой. 180 − 70 = 110"),
                      ("10.4.1", "Диаметр круга 10. Найдите его площадь. радиус 5, значит 25π")]:
        assert dx.diagnose_text(sub, text)["status"] == "abstain", text


def test_geometry_question_is_read_from_the_task():
    ok = "При пересечении двух прямых один из углов равен 125°. Чему равен угол, вертикальный к нему? сначала хотел из 180 вычесть, но это же вертикальный а не смежный, значит тоже 125°"
    assert dx.diagnose_text("10.1.1", ok)["status"] == "abstain"               # «смежный» сказал ученик, а не условие
    ok = "Найдите гипотенузу прямоугольного треугольника с катетами 4 и 4√3. c² = 16 + 48 = 64, c = 8"
    assert dx.diagnose_text("10.2.3", ok)["status"] == "abstain"               # 4√3 — не число 4
    r = dx.diagnose_text("10.2.1", "В треугольнике два угла равны 43° и 76°. Найдите внешний угол при третьей вершине. 180-43-76=61")
    assert [c["id"] for c in r["candidates"]] == ["M-10.2.1-02"]
    r = dx.diagnose_text("10.3.1", "В параллелограмме один из углов равен 70°. Найдите соседний с ним угол. триста шестьдесят минус семьдесят, двести девяносто")
    assert [c["id"] for c in r["candidates"]] == ["M-10.3.1-05"]


def test_every_catalog_example_wrong_is_found_and_right_is_never_a_mistake():
    """Все примеры каталога: ни один верный ответ не назван ошибкой; распознанных не меньше, чем до нашей защиты разбора."""
    found = false_alarms = 0
    for m in dx.entries():
        example = m["signature"].get("example") or {}
        if m["signature"]["kind"] not in ("value", "set") or not example.get("task"):
            continue
        false_alarms += dx.diagnose_text(m["subtopic_id"], f'{example["task"]} Ответ: {example["correct_answer"]}')["status"] == "diagnosed"
        found += dx.diagnose_text(m["subtopic_id"], f'{example["task"]} Ответ: {example["student_answer"]}')["status"] == "diagnosed"
    assert false_alarms == 0 and found >= 191
