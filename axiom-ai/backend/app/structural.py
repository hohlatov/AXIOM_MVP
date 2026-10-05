
from __future__ import annotations
from typing import Any

from .graph_grader import grade_graph
from .geometry_grader import grade_geometry
from .schemas import StructuralCheck


def structural_check(
    task: dict[str, Any],
    graph: dict[str, Any] | None,
    geometry: dict[str, Any] | None,
) -> StructuralCheck:
    number = int(task.get("task_number", 0))

    if number == 22:
        result = grade_graph(task.get("solution_graph"), graph)
        return StructuralCheck(
            status=result.status,
            findings=result.findings,
            graph_similarity=result.similarity,
            family_match=result.family_match,
            branch_count_match=result.branch_count_match,
            domain_match=result.domain_match,
            key_points_match=result.key_points_match,
        )

    if number in {23, 24, 25}:
        result = grade_geometry(task.get("solution_diagram"), geometry)
        return StructuralCheck(
            status=result.status,
            findings=result.findings,
            geometry_coverage=result.coverage,
            geometry_matched=result.matched,
            geometry_missing=result.missing,
        )

    return StructuralCheck(status="not_applicable")
