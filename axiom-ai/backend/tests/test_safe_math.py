"""Текст ученика не выполняется как код и не уводит SymPy в гигантские числа (AXIOM)."""
import os
import time

import pytest

from app import misconception_dx as dx
from app import safe_math
from app.math_check import parse_math

CODE = [
    '__import__("os").getpid()', "__import__('os').system('echo hi')", 'len("abcd")', "open('x','w')", "eval('1+1')",
    "exec('a=1')", "(1).__class__", "x.__class__.__mro__", "globals()", "lambda: 1", "[i for i in (1,2)]", "{1:2}", "'a'*9", '"a"*9',
    "ｅｖａｌ(1)", "＿＿import＿＿(1)", "f'{1}'", "a if b else c", "x:=1", "x;y", "N(1,9999)", "1e999999999", "9e9", "0xff", "5j", "x\n+1", "@x", "x//2",
    "1.2.3", "x.y", "E1(5)", "x2", "~x", "x!", "100000!", "\\input{x}", "S('1')",
    "_x", "a_1", "a__b", "__import__(1)",
]


@pytest.mark.parametrize("text", CODE)
def test_python_is_never_executed(text, monkeypatch):
    called = []
    monkeypatch.setattr(os, "getpid", lambda: called.append(1) or 777)
    monkeypatch.setattr(os, "system", lambda *_: called.append(1))
    assert safe_math.parse(text) is None
    parse_math(text), dx.parse_struct(text), dx.stated_values(f"ответ ${text}$")
    assert not called


@pytest.mark.parametrize("name", ["eval(1)", "exec(1)", "exit()", "quit()", "print(1)", "input()", "help(x)", "id(5)", "factorial(9)", "gamma(3)"])
def test_names_are_only_letters(name):
    value = safe_math.parse(name)
    # factorial(9) — произведение букв, а не 362880: функция SymPy не вызвана
    assert value is None or {s.name for s in value.free_symbols} == {c for c in name if c.isalpha()}


@pytest.mark.parametrize("text", [
    "9^9^9", "9**9**9**9", "2^(10^9)", "(9^99)^99", "99999999999999999", "1^(9^9^9)", "(x+y+a+b)^50", "2^(1/0)", "sqrt(sqrt(sqrt(2)))",
    "(" * 60 + "1" + ")" * 60, "+".join(["x"] * 200), "2^sqrt(9^99)", "((x+1)^9)^9", "x^101", "1^(-101)",
])
def test_huge_expressions_are_refused_quickly(text):
    started = time.monotonic()
    assert safe_math.parse(text) is None
    assert time.monotonic() - started < 1


def test_school_exponent_is_accepted():
    assert safe_math.parse("x^100") is not None


def test_catalog_formula_refuses_huge_exponent_from_pupil():
    assert dx.eval_sig("a**(m*n)", {"a": 2, "m": 4, "n": 3}) == 4096
    assert dx.eval_sig("a**(m**n)", {"a": 2, "m": 90, "n": 90}) is None
    assert dx.eval_sig("b1*q**(n-1)", {"b1": 3, "q": 2, "n": 999999999}) is None


@pytest.mark.parametrize("text, value", [
    ("2^4*2^3", "128"), ("3,6 : 0,4", "9"), ("√(25)", "5"), ("\\frac{1}{2}+\\frac{1}{3}", "5/6"), ("2(3+4)", "14"), ("5²", "25"), ("-3^2", "-9"),
])
def test_school_notation_is_understood(text, value):
    result = parse_math(dx._pre(text))
    assert result is not None and abs(float(result) - float(parse_math(value))) < 1e-9


def test_letters_next_to_each_other_are_a_product():
    assert safe_math.parse("3ab") == safe_math.parse("3*a*b")
