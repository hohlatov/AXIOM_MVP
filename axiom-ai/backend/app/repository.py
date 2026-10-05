
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from .exam import build_exam, standalone_variants, public_standalone_task
from .schemas import PublicTask


class TaskRepository:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.raw: list[dict[str, Any]] = json.loads(self.path.read_text(encoding="utf-8"))
        self._tasks: dict[str, dict[str, Any]] = {}

    def create_exam(self) -> dict[str, Any]:
        public, private = build_exam(self.raw)
        self._tasks.update(private)
        return public

    def get_private(self, task_id: str) -> dict[str, Any] | None:
        return self._tasks.get(task_id)

    def random_public(self, number: int) -> PublicTask:
        exam = self.create_exam()
        for task in exam["tasks"]:
            if int(task["task_number"]) == int(number):
                return PublicTask(**task)
        raise KeyError(number)


    def review_variants(self, number: int) -> list[dict[str, Any]]:
        if number < 6 or number > 25:
            raise ValueError("Режим проверки вариантов поддерживает задания 6–25.")
        variants = standalone_variants(self.raw).get(number) or []
        result = []
        for task in variants:
            public, stored = public_standalone_task(task)
            self._tasks[public["id"]] = stored
            result.append(public)
        return result

    def count_number(self, number: int) -> int:
        total = 0
        for item in self.raw:
            if item.get("task_number") == number:
                total += 1
            elif isinstance(item.get("tasks"), list):
                total += sum(1 for t in item["tasks"] if t.get("task_number") == number)
        return total
