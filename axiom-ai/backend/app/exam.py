
from __future__ import annotations

import hashlib
import random
from collections import defaultdict
from typing import Any
from .curriculum import diagnostic_profiles

REQUIRED_1_5 = (1,2,3,4,5)


def _task_id(number: int, condition: str, salt: str="") -> str:
    digest = hashlib.sha256(f"{number}|{condition}|{salt}".encode("utf-8")).hexdigest()[:14]
    return f"oge-{number}-{digest}"


def complete_context_blocks(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for block in raw:
        tasks = block.get("tasks")
        if not isinstance(tasks, list):
            continue
        grouped = defaultdict(list)
        for task in tasks:
            n = task.get("task_number")
            if isinstance(n, int):
                grouped[n].append(task)
        if all(grouped.get(n) for n in REQUIRED_1_5):
            result.append(block)
    return result


def standalone_variants(raw: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    grouped = defaultdict(list)
    for item in raw:
        if "tasks" in item:
            continue
        n = item.get("task_number")
        if isinstance(n, int) and 6 <= n <= 25:
            grouped[n].append(item)
    return grouped




def answer_format_hint(task: dict[str, Any]) -> str | None:
    """Public formatting hint without exposing the actual answer."""
    if int(task.get("task_number", 0) or 0) != 13:
        return None
    answer = str(task.get("answer") or "")
    if "∪" in answer:
        return "Например: (-∞; -2] ∪ [3; +∞). Границы можно разделять ; или запятой; дробь пишите как 5/2; десятичную — 2,5 или 2.5."
    if any(ch in answer for ch in "()[]"):
        return "Например: (1/2; 3,5). Границы можно разделять ; или запятой; дробь пишите через /; десятичную — через , или ."
    if "/" in answer:
        return "Например: 5/2. Обыкновенную дробь пишите через /. Десятичную дробь можно записывать через , или ."
    return "Введите ответ числами. Если значений несколько, разделяйте их ; или запятой. Десятичную дробь можно писать через , или .; обычную — как 5/2."



def curriculum_references(task: dict[str, Any]) -> dict[str, Any]:
    references = {key: task[key] for key in (
        "topic_id", "subtopic_id", "skill_id", "topic_ids", "subtopic_ids", "skill_ids", "curriculum_mapping"
    ) if key in task}
    profile = diagnostic_profiles().get(task.get("id"))
    if profile:
        references["diagnostic_case_id"] = profile["case_id"]
    return references


def public_standalone_task(task: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build a public standalone task payload and its private stored counterpart."""
    n = int(task.get("task_number", 0) or 0)
    tid = task.get("id") or _task_id(n, task.get("condition", ""), str(task.get("task_number_in_subtopic", "")))
    stored = dict(task)
    stored["_id"] = tid
    pub = {
        "id": tid,
        "task_number": n,
        "task_number_in_subtopic": task.get("task_number_in_subtopic"),
        "topic": task.get("topic"),
        "subtopic": task.get("subtopic"),
        "difficulty": task.get("difficulty"),
        "condition": task.get("condition", ""),
    }
    for visual_key in (
        "visualization", "diagram", "graph", "points", "range",
        "axis_marks", "options", "visual_options", "images"
    ):
        if task.get(visual_key) not in (None, [], {}, ""):
            value = task.get(visual_key)
            if visual_key == "images":
                value = [
                    {**img, "url": "/task-assets/" + str(img.get("url", "")).split("/")[-1]}
                    for img in value
                ]
            pub[visual_key] = value
    pub.update(curriculum_references(task))
    hint = answer_format_hint(task)
    if hint:
        pub["answer_format"] = hint
    if n >= 20:
        pub["grading_focus"] = task.get("grading_focus") or {}
    return pub, stored

def build_exam(raw: list[dict[str, Any]], rng: random.Random | None=None) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    rng = rng or random.Random()
    blocks = complete_context_blocks(raw)
    if not blocks:
        raise ValueError("Нет полного блока заданий 1–5")

    block = rng.choice(blocks)
    grouped15 = defaultdict(list)
    for task in block["tasks"]:
        grouped15[task["task_number"]].append(task)

    private: dict[str, dict[str, Any]] = {}
    public_tasks = []

    for n in REQUIRED_1_5:
        task = rng.choice(grouped15[n])
        tid = _task_id(n, task.get("condition",""), block.get("subtopic",""))
        stored = dict(task)
        stored["_id"] = tid
        stored["_context_block"] = block
        private[tid] = stored
        public_task = {
            "id": tid,
            "task_number": n,
            "topic": block.get("topic"),
            "subtopic": block.get("subtopic"),
            "difficulty": block.get("difficulty"),
            "condition": task.get("condition",""),
        }
        if task.get("table"):
            public_task["table"] = task["table"]
        public_tasks.append(public_task)

    grouped = standalone_variants(raw)
    for n in range(6,26):
        if not grouped.get(n):
            raise ValueError(f"Нет вариантов задания №{n}")
        task = rng.choice(grouped[n])
        tid = task.get("id") or _task_id(n, task.get("condition",""), str(task.get("task_number_in_subtopic","")))
        stored = dict(task)
        stored["_id"] = tid
        private[tid] = stored
        pub = {
            "id": tid,
            "task_number": n,
            "task_number_in_subtopic": task.get("task_number_in_subtopic"),
            "topic": task.get("topic"),
            "subtopic": task.get("subtopic"),
            "difficulty": task.get("difficulty"),
            "condition": task.get("condition",""),
        }

        # Public structures needed to render the task itself.
        # Never expose solution_graph / solution_diagram here.
        for visual_key in (
            "visualization", "diagram", "graph", "points", "range",
            "axis_marks", "options", "visual_options", "images"
        ):
            if task.get(visual_key) not in (None, [], {}, ""):
                value = task.get(visual_key)
                if visual_key == "images":
                    value = [
                        {**img, "url": "/task-assets/" + str(img.get("url","")).split("/")[-1]}
                        for img in value
                    ]
                pub[visual_key] = value

        pub.update(curriculum_references(task))
        hint = answer_format_hint(task)
        if hint:
            pub["answer_format"] = hint

        if n >= 20:
            pub["grading_focus"] = task.get("grading_focus") or {}
        public_tasks.append(pub)

    context = block.get("context") or {}
    return {
        "context_1_5": {
            "text": context.get("text",""),
            "images": [
                {
                    **img,
                    "url": "/task-assets/" + str(img.get("url","")).split("/")[-1]
                }
                for img in (context.get("images") or [])
            ],
            "table": context.get("table"),
            "topic": block.get("topic"),
            "subtopic": block.get("subtopic"),
        },
        "tasks": public_tasks,
    }, private


def normalize_answer(value: Any) -> str:
    import re
    s = str(value).strip().replace(" ", "").replace("−", "-")
    # In interval notation accept either semicolon or comma as the boundary separator.
    if s[:1] in "([" and s[-1:] in ")]" and ";" not in s and s.count(",") == 1:
        s = s.replace(",", ";")
    # Decimal comma is accepted everywhere else.
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    return s


def _fraction(text: str):
    from fractions import Fraction
    try:
        return Fraction(text)
    except Exception:
        return None


def _exact_of_rounded(value, stored: str) -> bool:
    """The bank stores some answers rounded ("1.071"); the exact fraction (15/14) is the same answer.

    Only non-terminating fractions and stored answers with three or more decimals, so "round to tenths" stays strict.
    Same rule as axiom-backend/app/core/answer_notation.py.
    """
    import re
    from fractions import Fraction
    m = re.fullmatch(r"[+-]?\d+\.(\d{3,})", stored)
    den = value.denominator
    for p in (2, 5):
        while den % p == 0:
            den //= p
    return bool(m) and den != 1 and abs(value - Fraction(stored)) < Fraction(1, 10 ** min(len(m.group(1)), 9))


def _approximate(student: str, stored: str) -> bool:
    """Answers the bank keeps as six or more decimals (5.196152 for 3√3) or with a root (6√3): any notation of the same
    number, or a correct rounding to hundredths or finer. Same rule as axiom-backend/app/core/answer_roots.py."""
    import re
    from .power_root_math import parse
    root = "√" in stored or "sqrt" in stored
    decimals = re.fullmatch(r"[+-]?\d+\.(\d{6,})", stored)
    if not (root or decimals):
        return False
    try:
        value, expected = float(parse(student)[0]), float(parse(stored)[0])
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, RecursionError):
        return False
    if "√" in student or "sqrt" in student:
        return abs(value - expected) < (1e-9 if root else 1e-6)
    shown = re.fullmatch(r"[+-]?\d+(?:\.(\d+))?", student)
    return bool(decimals and shown) and round(expected, max(2, len(shown.group(1) or ""))) == value


def check_short_answer(student: str, correct: Any) -> bool:
    left = normalize_answer(student)
    right = normalize_answer(correct)
    lf = _fraction(left)
    rf = _fraction(right)
    if lf is not None and rf is not None:
        return lf == rf or _exact_of_rounded(lf, right) or _approximate(left, right)
    return left.casefold() == right.casefold() or _approximate(left, right)


def check_task_answer(task: dict[str, Any], student: str) -> bool:
    """Short answer for tasks 1–19: the stored answer, or the number of a listed option.

    Multiple-choice tasks store the semantic option text as the answer, while pupils
    naturally enter the option number (for example, "1" in task 11).
    """
    if check_short_answer(student, task.get("answer")):
        return True
    raw = str(student).strip()
    options = task.get("options") or []
    if raw.isdigit() and options:
        index = int(raw) - 1
        if 0 <= index < len(options):
            return check_short_answer(options[index], task.get("answer"))
    return False
