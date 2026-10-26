"""Shared curriculum-to-exam relationships for the local OGE bank.

Numbers describe preparation routes, not a claim that every learning card is a
complete exam item. Exact exam-item skill references live on each bank item.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


def _preparation_numbers(subtopic_id: str) -> list[int]:
    overrides = {
        '1.1.3': [7], '1.1.4': [7], '1.1.5': [7, 6],
        '1.2.2': [6, 7], '1.3.6': [6, 7],
        '1.6.1': [8, 7], '2.1.1': [12, 8],
        '3.1.1': [9, 12], '3.1.2': [9, 12],
        '3.3.1': [20], '3.3.2': [20, 22],
        '11.2.1': [20, 13],
    }
    if subtopic_id in overrides:
        return overrides[subtopic_id].copy()
    prefixes = [
        ('1.5.', [8]), ('1.6.', [8]), ('1.', [6]), ('2.', [8]),
        ('3.', [9]), ('4.', [13]), ('5.', [11, 22]), ('6.', [14]),
        ('7.', [21]), ('9.', [10]), ('10.4.', [16]), ('10.3.', [17]),
        ('10.5.', [18]), ('10.', [15]), ('11.', [20]), ('12.', [21]),
        ('13.', [22]), ('14.1.', [23]), ('14.2.', [24]), ('14.3.', [25]),
    ]
    for prefix, numbers in prefixes:
        if subtopic_id.startswith(prefix):
            return numbers.copy()
    return []


@lru_cache(maxsize=1)
def _exam_routes() -> tuple[dict[str, set[int]], dict[str, set[int]]]:
    by_subtopic: dict[str, set[int]] = {}
    by_skill: dict[str, set[int]] = {}
    bank = json.loads((Path(__file__).resolve().parents[1] / "data/tasks_1-25.json").read_text(encoding="utf-8"))
    for task in bank:
        number = task.get("task_number")
        if not isinstance(number, int):
            continue
        for sid in task.get("subtopic_ids", []):
            by_subtopic.setdefault(sid, set()).add(number)
        for skill_id in task.get("skill_ids", []):
            by_skill.setdefault(skill_id, set()).add(number)
    return by_subtopic, by_skill


def exam_task_numbers(skill_id: str) -> list[int]:
    """Numbers with actual materialized references to this skill in the bank."""
    return sorted(_exam_routes()[1].get(skill_id, set()))


def oge_task_numbers(subtopic_id: str) -> list[int]:
    preparation = _preparation_numbers(subtopic_id)
    direct = sorted(_exam_routes()[0].get(subtopic_id, set()))
    return list(dict.fromkeys([*preparation, *direct]))


@lru_cache(maxsize=1)
def diagnostic_profiles() -> dict[str, dict]:
    path = Path(__file__).resolve().parents[1] / "data/diagnostics/rational_pilot.json"
    return {item["task_id"]: item for item in json.loads(path.read_text())["exam_profiles"]}
