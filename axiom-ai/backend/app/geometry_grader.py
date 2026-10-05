
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def norm_segment(name: str) -> str:
    s = str(name or "").replace(" ", "").replace("−", "-")
    if len(s) == 2:
        return "".join(sorted(s))
    return s


def norm_angle(name: str) -> str:
    s = str(name or "").replace("∠", "").replace(" ", "")
    if len(s) == 3:
        rev = s[2] + s[1] + s[0]
        return min(s, rev)
    return s


@dataclass
class GeometryRequirement:
    kind: str
    value: Any
    description: str
    weight: float = 1.0


@dataclass
class GeometryCheckResult:
    status: str
    coverage: float | None = None
    matched_weight: float = 0.0
    total_weight: float = 0.0
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "status": self.status,
            "coverage": self.coverage,
            "matched_weight": self.matched_weight,
            "total_weight": self.total_weight,
            "matched": self.matched,
            "missing": self.missing,
            "findings": self.findings,
        }


def _student_facts(geometry: dict[str, Any] | None) -> dict[str, Any]:
    if not geometry:
        return {
            "points": set(), "segments": set(), "lengths": {}, "angles": {},
            "right_vertices": set(), "equal_segment_groups": [],
            "parallel_groups": [], "perpendicular_groups": [], "equal_angle_groups": [],
        }

    # Full GeometryEditor sends {model, ai}; grader only needs semantic ai form.
    g = geometry.get("ai") if isinstance(geometry.get("ai"), dict) else geometry

    points = {
        str(p.get("label"))
        for p in (g.get("points") or [])
        if p.get("label")
    }

    segments = set()
    lengths = {}
    for s in g.get("segments") or []:
        name = norm_segment(s.get("name") or f'{s.get("from","")}{s.get("to","")}')
        if name:
            segments.add(name)
        if s.get("length") not in (None, ""):
            lengths[name] = str(s["length"]).replace(",", ".").strip()

    angles = {}
    right_vertices = set()
    for a in g.get("angles") or []:
        name = norm_angle(a.get("name"))
        if a.get("measure") not in (None, ""):
            angles[name] = str(a["measure"]).replace(",", ".").replace("°", "").strip()
        if a.get("right_angle"):
            right_vertices.add(str(a.get("vertex") or ""))

    equal_groups = []
    parallel_groups = []
    perpendicular_groups = []
    equal_angle_groups = []
    for c in g.get("constraints") or []:
        objects = {norm_segment(x) for x in (c.get("objects") or [])}
        if c.get("type") == "equal_length":
            equal_groups.append(objects)
        elif c.get("type") == "parallel":
            parallel_groups.append(objects)
        elif c.get("type") == "perpendicular":
            perpendicular_groups.append(objects)
        elif c.get("type") == "equal_angle":
            equal_angle_groups.append({norm_angle(x) for x in (c.get("objects") or [])})

    return {
        "points": points,
        "segments": segments,
        "lengths": lengths,
        "angles": angles,
        "right_vertices": right_vertices,
        "equal_segment_groups": equal_groups,
        "parallel_groups": parallel_groups,
        "perpendicular_groups": perpendicular_groups,
        "equal_angle_groups": equal_angle_groups,
    }


def _construction_segments(diagram: dict[str, Any]) -> list[str]:
    out = []
    for item in diagram.get("construction") or []:
        s = str(item)
        # Named constructions like OM_perpendicular_AB are parsed as actual segments.
        if "_perpendicular_" in s:
            a, b = s.split("_perpendicular_", 1)
            out.extend([a, b])
        elif len(s) == 2 and s.isalpha():
            out.append(s)
    return out


def extract_requirements(diagram: dict[str, Any] | None) -> list[GeometryRequirement]:
    if not diagram:
        return []

    req: list[GeometryRequirement] = []

    for seg in _construction_segments(diagram):
        req.append(GeometryRequirement(
            "segment", norm_segment(seg),
            f"Построен отрезок {seg}", 0.55
        ))

    # Common explicit scalar fields that imply objects.
    for key in ("foot", "midpoint", "intersection", "orthocenter", "center", "circumcenter", "external_point", "tangent_point"):
        value = diagram.get(key)
        if isinstance(value, str) and value:
            req.append(GeometryRequirement("point", value, f"Обозначена точка {value}", 0.25))

    for ann in diagram.get("annotations") or []:
        if not isinstance(ann, dict):
            continue

        if "equal_segments" in ann:
            for pair in ann["equal_segments"] or []:
                if len(pair) == 2:
                    a, b = map(norm_segment, pair)
                    req.append(GeometryRequirement(
                        "equal_segments", {a, b},
                        f"Отмечено равенство {pair[0]} = {pair[1]}", 1.0
                    ))

        if "parallel" in ann:
            vals = ann["parallel"]
            if isinstance(vals, list) and len(vals) == 2:
                a, b = map(norm_segment, vals)
                req.append(GeometryRequirement(
                    "parallel", {a, b},
                    f"Отмечено {vals[0]} ∥ {vals[1]}", 1.0
                ))

        if "right_angle" in ann and isinstance(ann["right_angle"], dict):
            ra = ann["right_angle"]
            vertex = str(ra.get("vertex") or "")
            segments = {norm_segment(x) for x in (ra.get("segments") or [])}
            req.append(GeometryRequirement(
                "right_angle", {"vertex": vertex, "segments": segments},
                f"Отмечен прямой угол при вершине {vertex}", 1.0
            ))

        if "right_angles" in ann:
            for vertex in ann["right_angles"] or []:
                req.append(GeometryRequirement(
                    "right_vertex", str(vertex),
                    f"Отмечен прямой угол при вершине {vertex}", 0.9
                ))

        if "equal_angles" in ann:
            vals = ann["equal_angles"] or []
            if len(vals) == 2:
                req.append(GeometryRequirement(
                    "equal_angles", {norm_angle(vals[0]), norm_angle(vals[1])},
                    f"Отмечено равенство углов ∠{vals[0]} = ∠{vals[1]}", 0.8
                ))

        # Numerical angle.
        if "angle" in ann and "angle_deg" in ann:
            angle = ann.get("angle")
            deg = ann.get("angle_deg")
            if angle not in (None, "?", "") and deg not in (None, "?", ""):
                req.append(GeometryRequirement(
                    "angle_measure", (norm_angle(angle), str(deg)),
                    f"Угол ∠{angle} подписан как {deg}°", 0.85
                ))

        # Sometimes vertex + angle_deg is used instead of angle name.
        if "vertex" in ann and "angle_deg" in ann and ann.get("angle_deg") not in (None, "?", ""):
            vertex = str(ann["vertex"])
            deg = str(ann["angle_deg"])
            req.append(GeometryRequirement(
                "vertex_angle_measure", (vertex, deg),
                f"Угол при вершине {vertex} подписан как {deg}°", 0.75
            ))

        # Segment length / diameter labels.
        if "segment" in ann and "length" in ann and ann.get("length") not in (None, "?", ""):
            seg = norm_segment(ann["segment"])
            value = str(ann["length"]).replace(",", ".")
            req.append(GeometryRequirement(
                "segment_length", (seg, value),
                f"На {ann['segment']} указана длина {ann['length']}", 0.8
            ))

        if ann.get("type") == "right_angle" and ann.get("vertex"):
            vertex = str(ann["vertex"])
            req.append(GeometryRequirement(
                "right_vertex", vertex,
                f"Отмечен прямой угол при вершине {vertex}", 1.0
            ))

        if ann.get("construction") and "_perpendicular_" in str(ann["construction"]):
            a, b = str(ann["construction"]).split("_perpendicular_", 1)
            req.append(GeometryRequirement(
                "perpendicular", {norm_segment(a), norm_segment(b)},
                f"Отмечено {a} ⟂ {b}", 1.0
            ))

    # Deduplicate identical semantic requirements.
    seen = set()
    unique = []
    for r in req:
        key = (r.kind, repr(r.value))
        if key not in seen:
            unique.append(r)
            seen.add(key)
    return unique


def _num_equal(a: str, b: str, tol: float = 1e-6) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except Exception:
        return a == b


def _match(req: GeometryRequirement, facts: dict[str, Any]) -> bool:
    if req.kind == "segment":
        return req.value in facts["segments"]

    if req.kind == "point":
        return req.value in facts["points"]

    if req.kind == "equal_segments":
        return any(req.value.issubset(group) for group in facts["equal_segment_groups"])

    if req.kind == "parallel":
        return any(req.value.issubset(group) for group in facts["parallel_groups"])

    if req.kind == "perpendicular":
        if any(req.value.issubset(group) for group in facts["perpendicular_groups"]):
            return True
        # A right-angle semantic mark may also establish perpendicularity.
        return False

    if req.kind == "right_vertex":
        return req.value in facts["right_vertices"]

    if req.kind == "right_angle":
        vertex = req.value["vertex"]
        if vertex and vertex in facts["right_vertices"]:
            return True
        segs = req.value["segments"]
        return any(segs.issubset(group) for group in facts["perpendicular_groups"])

    if req.kind == "angle_measure":
        angle, value = req.value
        got = facts["angles"].get(angle)
        return got is not None and _num_equal(got, value)

    if req.kind == "vertex_angle_measure":
        vertex, value = req.value
        for angle, got in facts["angles"].items():
            if len(angle) == 3 and angle[1] == vertex and _num_equal(got, value):
                return True
        return False

    if req.kind == "segment_length":
        seg, value = req.value
        got = facts["lengths"].get(seg)
        return got is not None and _num_equal(got, value)

    if req.kind == "equal_angles":
        return any(req.value.issubset(group) for group in facts["equal_angle_groups"])

    return False


def grade_geometry(solution_diagram: dict[str, Any] | None, student_geometry: dict[str, Any] | None) -> GeometryCheckResult:
    if not solution_diagram:
        return GeometryCheckResult(status="not_applicable")

    reqs = extract_requirements(solution_diagram)
    if not reqs:
        return GeometryCheckResult(
            status="not_applicable",
            findings=["Для этого эталонного чертежа пока нет формализуемых обязательных признаков."]
        )

    if not student_geometry:
        return GeometryCheckResult(
            status="incorrect",
            coverage=0.0,
            total_weight=sum(r.weight for r in reqs),
            missing=[r.description for r in reqs],
            findings=["Чертёж не передан."]
        )

    facts = _student_facts(student_geometry)
    matched, missing = [], []
    matched_weight = 0.0
    total_weight = sum(r.weight for r in reqs)

    for r in reqs:
        if _match(r, facts):
            matched.append(r.description)
            matched_weight += r.weight
        else:
            missing.append(r.description)

    coverage = matched_weight / total_weight if total_weight else 1.0

    # Geometry drawing is support for the written solution, not a requirement
    # to reproduce every decoration from the reference drawing.
    if coverage >= 0.80:
        status = "correct"
    elif coverage >= 0.45:
        status = "partial"
    else:
        status = "incorrect"

    findings = []
    if status == "correct":
        findings.append("Основные проверяемые геометрические элементы чертежа присутствуют.")
    elif status == "partial":
        findings.append(f"На чертеже присутствует примерно {round(coverage * 100)}% проверяемых элементов.")
    else:
        findings.append(f"На чертеже найдено только около {round(coverage * 100)}% проверяемых элементов.")

    return GeometryCheckResult(
        status=status,
        coverage=round(coverage, 4),
        matched_weight=round(matched_weight, 4),
        total_weight=round(total_weight, 4),
        matched=matched,
        missing=missing,
        findings=findings,
    )
