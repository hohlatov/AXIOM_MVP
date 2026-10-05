
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .pedagogy_rag import PedagogyRAG
from .schemas import GradeResponse, StructuralCheck


GRADE_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 0, "maximum": 2},
        "verdict": {"type": "string"},
        "strengths": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
        "issues": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
        "next_step": {"type": "string"},
    },
    "required": ["score", "verdict", "strengths", "issues", "next_step"],
    "additionalProperties": False,
}


def _steps_text(solution: dict[str, Any]) -> str:
    rows = []
    for i, step in enumerate(solution.get("steps") or [], start=1):
        latex = str(step.get("latex") or "").strip()
        if latex:
            rows.append(f"{i}. {latex}")
    return "\n".join(rows)


def build_prompt(
    *,
    task: dict[str, Any],
    solution: dict[str, Any],
    graph: dict[str, Any] | None,
    geometry: dict[str, Any] | None,
    structural: StructuralCheck,
    pedagogy: str = "",
) -> str:
    private_reference = task.get("reference_solution") or task.get("solution") or ""
    grading = task.get("grading_focus") or {}
    solution_graph = task.get("solution_graph")
    solution_diagram = task.get("solution_diagram")

    return f"""
Ты проверяешь развёрнутое решение задания ОГЭ по математике №{task.get('task_number')}.
Это ПРЕДВАРИТЕЛЬНАЯ обучающая оценка, не официальная экспертиза.

УСЛОВИЕ:
{task.get('condition')}

КРИТЕРИИ:
2 балла: {grading.get('score_2')}
1 балл: {grading.get('score_1')}
0 баллов: {grading.get('score_0')}

ЭТАЛОННЫЙ ХОД РЕШЕНИЯ (скрыт от ученика):
{private_reference}

ЭТАЛОННЫЙ ГРАФИК:
{json.dumps(solution_graph, ensure_ascii=False)}

ЭТАЛОННЫЙ ЧЕРТЁЖ:
{json.dumps(solution_diagram, ensure_ascii=False)}

РЕШЕНИЕ УЧЕНИКА ПО ШАГАМ:
{_steps_text(solution)}

СТРУКТУРИРОВАННЫЙ ГРАФИК УЧЕНИКА:
{json.dumps(graph, ensure_ascii=False)}

СТРУКТУРИРОВАННЫЙ ЧЕРТЁЖ УЧЕНИКА:
{json.dumps(geometry, ensure_ascii=False)}

ПРЕДВАРИТЕЛЬНАЯ ДЕТЕРМИНИРОВАННАЯ ПРОВЕРКА:
{json.dumps(structural.model_dump(), ensure_ascii=False)}

МЕТОДИКА ОБРАТНОЙ СВЯЗИ:
{pedagogy or 'подходящая методическая карточка не найдена'}

Правила проверки:
- оценивай только по условию, эталонному решению и критериям этой задачи;
- учитывай математические шаги и, если есть, построенный график/чертёж;
- для №22 детерминированная проверка графика является основным источником истины о корректности построения;
- для №23–25 детерминированный GeometryGrader является источником истины о фактах, реально отмеченных на чертеже;
- отсутствие части обозначений на чертеже само по себе не обнуляет доказательство, если письменное решение математически полное;
- обязательно проверяй согласованность письменного решения с результатом детерминированной проверки графика/чертежа;
- не требуй дословного совпадения с эталоном: альтернативный корректный метод допустим;
- если структурный чек содержит лишь напоминание об ОДЗ, самостоятельно оцени фактическую работу;
- не раскрывай ученику скрытый эталон целиком;
- issues должны указывать конкретное место ошибки или недостающий шаг;
- next_step — один конкретный педагогический шаг для исправления.
- методические карточки определяют форму обратной связи, но не заменяют критерии оценивания и математическую проверку.
""".strip()


class AIGrader:
    def __init__(self):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.model = os.getenv("AXIOM_OPENAI_MODEL", "gpt-5.6-luna")
        self.pedagogy = PedagogyRAG(Path(__file__).resolve().parents[1] / "data" / "rag")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def grade(
        self,
        *,
        task: dict[str, Any],
        solution: dict[str, Any],
        graph: dict[str, Any] | None,
        geometry: dict[str, Any] | None,
        structural: StructuralCheck,
    ) -> GradeResponse:
        max_score = int((task.get("grading_focus") or {}).get("max_score", 2))

        if not self.enabled:
            return GradeResponse(
                score=None,
                max_score=max_score,
                ai_used=False,
                verdict="Решение сохранено, но AI-проверка отключена.",
                strengths=[],
                issues=["На сервере не задан OPENAI_API_KEY."],
                next_step="Подключите API-ключ, чтобы получить предварительную оценку по критериям.",
                structural_check=structural,
            )

        from openai import OpenAI
        client = OpenAI(api_key=self.api_key)
        pedagogy = self.pedagogy.safe_format_context(
            f"Задание ОГЭ №{task.get('task_number')}. {task.get('condition', '')}. "
            f"Проверка развёрнутого решения и объяснение ошибок."
        )

        response = client.responses.create(
            model=self.model,
            input=[{
                "role": "user",
                "content": [{
                    "type": "input_text",
                    "text": build_prompt(
                        task=task,
                        solution=solution,
                        graph=graph,
                        geometry=geometry,
                        structural=structural,
                        pedagogy=pedagogy,
                    ),
                }],
            }],
            reasoning={"effort": "low"},
            text={
                "format": {
                    "type": "json_schema",
                    "name": "oge_extended_grade",
                    "strict": True,
                    "schema": GRADE_SCHEMA,
                }
            },
            max_output_tokens=700,
            store=False,
        )

        raw = json.loads(response.output_text)
        score = max(0, min(max_score, int(raw["score"])))

        return GradeResponse(
            score=score,
            max_score=max_score,
            ai_used=True,
            verdict=raw["verdict"],
            strengths=raw["strengths"][:4],
            issues=raw["issues"][:4],
            next_step=raw["next_step"],
            structural_check=structural,
        )
