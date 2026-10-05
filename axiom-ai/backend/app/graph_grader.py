
from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class GraphCheckResult:
    status: str
    similarity: float | None = None
    family_match: bool | None = None
    branch_count_match: bool | None = None
    domain_match: bool | None = None
    key_points_match: bool | None = None
    findings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "similarity": self.similarity,
            "family_match": self.family_match,
            "branch_count_match": self.branch_count_match,
            "domain_match": self.domain_match,
            "key_points_match": self.key_points_match,
            "findings": self.findings,
        }


_ALLOWED_NODES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
    ast.Call, ast.Load,
}


def _normalize_expr(expr: str) -> str:
    s = str(expr).strip().replace("^", "**")
    s = re.sub(r"\babs\(", "abs(", s)
    return s


def _eval_expr(expr: str, x: float) -> float:
    tree = ast.parse(_normalize_expr(expr), mode="eval")
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED_NODES:
            raise ValueError(f"Unsupported expression node: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in {"x", "abs", "sqrt"}:
            raise ValueError(f"Unsupported name: {node.id}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in {"abs", "sqrt"}:
                raise ValueError("Only abs() and sqrt() are allowed")
    value = eval(compile(tree, "<graph_expr>", "eval"), {"__builtins__": {}}, {"x": x, "abs": abs, "sqrt": math.sqrt})
    return float(value)


def _restriction_holds(restriction: str | None, x: float, eps: float = 1e-8) -> bool:
    if not restriction:
        return True
    r = restriction.replace(" ", "")
    # chained forms like 0<=x<=2
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)<=x<=(-?\d+(?:\.\d+)?)", r)
    if m:
        return float(m.group(1)) - eps <= x <= float(m.group(2)) + eps
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)<x<(-?\d+(?:\.\d+)?)", r)
    if m:
        return float(m.group(1)) + eps < x < float(m.group(2)) - eps
    m = re.fullmatch(r"x(<=|<|>=|>)(-?\d+(?:\.\d+)?)", r)
    if m:
        op, v = m.group(1), float(m.group(2))
        return {"<": x < v-eps, "<=": x <= v+eps, ">": x > v+eps, ">=": x >= v-eps}[op]
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)(<=|<|>=|>)x", r)
    if m:
        v, op = float(m.group(1)), m.group(2)
        return {"<": v < x-eps, "<=": v <= x+eps, ">": v > x+eps, ">=": v >= x-eps}[op]
    raise ValueError(f"Unsupported restriction: {restriction}")


def _student_curve_value(curve: dict[str, Any], x: float) -> float | None:
    t = curve.get("type")
    if t == "line":
        if curve.get("x") is not None:
            return None
        return float(curve.get("a", 0))*x + float(curve.get("b", 0))
    if t == "parabola":
        return float(curve.get("a", 0))*x*x + float(curve.get("b", 0))*x + float(curve.get("c", 0))
    if t == "hyperbola":
        h = float(curve.get("h", 0))
        if abs(x-h) < 1e-8:
            return None
        return float(curve.get("a", 0))/(x-h) + float(curve.get("k", 0))
    if t == "cubic":
        return float(curve.get("a",0))*x**3 + float(curve.get("b",0))*x**2 + float(curve.get("c",0))*x + float(curve.get("d",0))
    if t == "sqrt":
        h=float(curve.get("h",0))
        if x<h:
            return None
        return float(curve.get("a",1))*math.sqrt(x-h)+float(curve.get("k",0))
    return None


def _student_values(graph: dict[str, Any], x: float) -> list[float]:
    values: list[float] = []
    for curve in graph.get("curves") or []:
        gaps=curve.get("gaps") or []
        if any(min(float(a),float(b)) < x < max(float(a),float(b)) for a,b in gaps):
            continue
        if curve.get("type") == "piecewise":
            for b in curve.get("branches") or []:
                kind = b.get("kind")
                if b.get("vertical"):
                    # Vertical pieces/rays are drawable construction objects, but are not y=f(x).
                    # Ignore them in function-value comparison instead of treating them as malformed.
                    continue
                if kind == "ray":
                    origin = float(b["originX"])
                    direction = b.get("direction")
                    if direction == "right" and x < origin-1e-8:
                        continue
                    if direction == "left" and x > origin+1e-8:
                        continue
                    values.append(float(b["a"])*x+float(b["b"]))
                else:
                    xmin, xmax = float(b["xMin"]), float(b["xMax"])
                    if x < xmin-1e-8 or x > xmax+1e-8:
                        continue
                    if kind == "line":
                        values.append(float(b["a"])*x+float(b["b"]))
                    elif kind == "constant":
                        values.append(float(b["y"]))
                    elif kind == "parabola":
                        values.append(float(b["a"])*x*x+float(b["b"])*x+float(b["c"]))
        else:
            y = _student_curve_value(curve, x)
            if y is not None and math.isfinite(y):
                values.append(y)
    return values


def _reference_values(solution_graph: dict[str, Any], x: float) -> list[float]:
    vals = []
    for f in solution_graph.get("functions") or []:
        try:
            if not _restriction_holds(f.get("restriction"), x):
                continue
            excluded = [float(v) for v in (f.get("domain_exclusions") or [])]
            if any(abs(x-v) < 1e-8 for v in excluded):
                continue
            y = _eval_expr(f.get("expression") or "", x)
            if math.isfinite(y):
                vals.append(y)
        except (ValueError, ZeroDivisionError):
            continue
    return vals


def _sample_xs(solution_graph: dict[str, Any]) -> list[float]:
    important = set()
    for p in solution_graph.get("key_points") or []:
        if "x" in p:
            important.add(float(p["x"]))
    for f in solution_graph.get("functions") or []:
        for v in f.get("domain_exclusions") or []:
            important.add(float(v))
        r = str(f.get("restriction") or "")
        for n in re.findall(r"-?\d+(?:\.\d+)?", r):
            important.add(float(n))
    xs = set(float(i) for i in range(-8, 9))
    for a in important:
        xs.update({a-1.0, a-0.5, a+0.5, a+1.0})
    return sorted(x for x in xs if -15 <= x <= 15)


def _family_expected(solution_graph: dict[str, Any]) -> set[str]:
    expected = set()
    for f in solution_graph.get("functions") or []:
        expr = str(f.get("expression") or "")
        if "abs(" in expr:
            expected.add("piecewise")
        elif "sqrt" in expr or "\\sqrt" in expr:
            expected.add("sqrt")
        elif "^3" in expr or "**3" in expr:
            expected.add("cubic")
        elif "/x" in expr or "/(x" in expr:
            expected.add("hyperbola")
        elif "^2" in expr:
            expected.add("parabola")
        else:
            expected.add("line")
    if len(solution_graph.get("functions") or []) > 1:
        expected.add("piecewise")
    return expected


def _family_student(graph: dict[str, Any]) -> set[str]:
    return {str(c.get("type")) for c in (graph.get("curves") or [])}


def _open_xs_from_student(graph: dict[str, Any]) -> set[float]:
    xs = {
        float(p["x"])
        for p in (graph.get("points") or [])
        if p.get("closed") is False and p.get("x") is not None
    }
    for c in graph.get("curves") or []:
        if c.get("type") != "piecewise":
            continue
        for b in c.get("branches") or []:
            if b.get("kind") == "ray":
                if b.get("originClosed") is False:
                    xs.add(float(b["originX"]))
            else:
                if b.get("leftClosed") is False:
                    xs.add(float(b["xMin"]))
                if b.get("rightClosed") is False:
                    xs.add(float(b["xMax"]))
    return xs


def grade_graph(solution_graph: dict[str, Any] | None, student_graph: dict[str, Any] | None) -> GraphCheckResult:
    if not solution_graph:
        return GraphCheckResult(status="not_applicable")
    if not student_graph or not (student_graph.get("curves") or student_graph.get("points")):
        return GraphCheckResult(status="incorrect", similarity=0.0, findings=["График не построен."])

    findings: list[str] = []

    expected_family = _family_expected(solution_graph)
    student_family = _family_student(student_graph)
    family_match = bool(expected_family & student_family) or (
        "piecewise" in expected_family and len(student_family) > 1
    )
    if not family_match:
        findings.append(
            "Тип построенного графика не совпадает с эталонным семейством: "
            f"ожидается {', '.join(sorted(expected_family))}."
        )

    xs = _sample_xs(solution_graph)
    total = 0
    matched = 0
    tolerance = 0.22

    for x in xs:
        ref = _reference_values(solution_graph, x)
        stu = _student_values(student_graph, x)
        if not ref and not stu:
            continue
        total += 1
        if ref and stu and all(any(abs(a-b) <= tolerance for b in stu) for a in ref):
            matched += 1

    similarity = matched / total if total else 0.0
    if similarity < 0.9:
        findings.append(f"Численно график совпадает с эталоном примерно на {round(similarity*100)}% контрольных значений.")

    expected_funcs = solution_graph.get("functions") or []
    expected_restricted = [f for f in expected_funcs if f.get("restriction")]
    branch_count_match = None
    if expected_restricted:
        expected_count = len(expected_restricted)
        student_count = sum(
            len(c.get("branches") or []) if c.get("type") == "piecewise" else 1
            for c in student_graph.get("curves") or []
        )
        branch_count_match = student_count == expected_count
        if not branch_count_match:
            findings.append(f"Ожидается {expected_count} ветвей, построено {student_count}.")

    exclusions = sorted({
        float(v)
        for f in expected_funcs
        for v in (f.get("domain_exclusions") or [])
    })
    open_student = _open_xs_from_student(student_graph)
    domain_match = None
    if exclusions:
        domain_match = all(any(abs(x-y) < 1e-6 for y in open_student) for x in exclusions)
        if not domain_match:
            findings.append(
                "Не все исключённые значения x отмечены выколотыми точками: "
                + ", ".join(map(lambda v: str(int(v) if v.is_integer() else v), exclusions))
                + "."
            )

    key_points = solution_graph.get("key_points") or []
    key_points_match = None
    if key_points:
        key_points_match = True
        for p in key_points:
            if p.get("kind") == "open":
                continue
            x, y = float(p["x"]), float(p["y"])
            vals = _student_values(student_graph, x)
            if not any(abs(v-y) <= tolerance for v in vals):
                key_points_match = False
                findings.append(f"Ключевая точка ({p['x']}; {p['y']}) не лежит на построенном графике.")
                break

    good = (
        similarity >= 0.9
        and family_match
        and branch_count_match is not False
        and domain_match is not False
        and key_points_match is not False
    )
    status = "correct" if good else ("partial" if similarity >= 0.55 else "incorrect")

    if good:
        findings.append("Форма графика, контрольные значения и проверяемые ограничения совпадают с эталоном.")

    return GraphCheckResult(
        status=status,
        similarity=round(similarity, 4),
        family_match=family_match,
        branch_count_match=branch_count_match,
        domain_match=domain_match,
        key_points_match=key_points_match,
        findings=findings,
    )
