from __future__ import annotations

import ast
import json
import logging
import math
import os
import re
import unicodedata
from fractions import Fraction
from pathlib import Path
from typing import Any

from . import llm

from .pedagogy_rag import PedagogyRAG
from .curriculum import oge_task_numbers, exam_task_numbers
from .knowledge_graph import dependency_links


logger = logging.getLogger(__name__)


class SkillsService:
    def __init__(self, kb_dir: Path):
        self.kb_dir = kb_dir
        # Модель и провайдер — через единый адаптер llm.py (AXIOM_LLM_MODEL, OPENAI_BASE_URL), как во всём сервисе.
        self.default_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.model = self.default_model            # её модули практики: model=skills.model (провайдер решает llm.py)
        self.base_url = os.getenv("OPENAI_BASE_URL") or None   # и base_url=skills.base_url (не используется адаптером)
        self.mock = os.getenv("AXIOM_MOCK_LLM") == "1"
        self.pedagogy = PedagogyRAG(Path(__file__).resolve().parents[1] / "data" / "rag")
        self._topics = self._load_topics()
        profiles_path = self.kb_dir / "skill_generation_profiles.json"
        self._profiles = json.loads(profiles_path.read_text(encoding="utf-8")).get("profiles", {}) if profiles_path.exists() else {}
        self._generated: dict[str, dict[str, Any]] = {}

    @property
    def enabled(self) -> bool:
        return self.mock or llm.has_key()

    def _load_topics(self) -> list[dict[str, Any]]:
        manifest = json.loads((self.kb_dir / "manifest.json").read_text(encoding="utf-8"))
        available = {unicodedata.normalize("NFC", p.relative_to(self.kb_dir).as_posix()): p for p in self.kb_dir.rglob("*.json")}  # as_posix: на Windows str() даёт обратные слеши
        topics = []
        for relative in manifest["topic_files"]:
            path = available[unicodedata.normalize("NFC", relative)]
            topics.append(json.loads(path.read_text(encoding="utf-8")))
        return topics

    def catalogue(self) -> dict[str, Any]:
        sections: dict[str, dict[str, Any]] = {}
        for topic in self._topics:
            sid = str(topic["section_id"])
            section = sections.setdefault(sid, {"id": sid, "title": topic["section"], "topics": []})
            section["topics"].append({
                "id": topic["topic_id"],
                "title": topic["topic"],
                "level": topic.get("level", "basic"),
                "subtopics": [{
                    "id": sub["subtopic_id"],
                    "title": sub["title"],
                    "oge_task_number": self._oge_task_number(sub["subtopic_id"]),
                    "oge_task_numbers": oge_task_numbers(sub["subtopic_id"]),
                    "workspace_type": self._workspace_type(sub["subtopic_id"]),
                    "skills": [{**skill, "available_difficulties": self._available_difficulties(sub, skill["skill_id"]), "exam_task_numbers": exam_task_numbers(skill["skill_id"]), "graph_node_id": f"skill:{skill['skill_id']}", "prerequisite_links": [{"skill_id": link["prerequisite_id"], **{k: v for k, v in link.items() if k not in {"skill_id", "prerequisite_id"}}} for link in dependency_links() if link["skill_id"] == skill["skill_id"]]} for skill in sub["skills"]],
                    "difficulty_levels": sub.get("difficulty_levels", {}),
                } for sub in topic["subtopics"]],
            })
        return {"sections": sorted(sections.values(), key=lambda x: int(x["id"]))}

    @staticmethod
    def _oge_task_number(subtopic_id: str) -> int | None:
        numbers = oge_task_numbers(subtopic_id)
        return numbers[0] if numbers else None

    @staticmethod
    def _workspace_type(
        subtopic_id: str,
        graph_spec: dict[str, Any] | None = None,
        statement: str = "",
    ) -> str:
        """Choose the student's workspace independently from an OGE task number."""
        section = subtopic_id.split(".", 1)[0]
        if section == "5" and re.search(r"\bпостро(?:й|йте|ить|ение)\w*\b", statement, re.IGNORECASE):
            return "graph"
        if section in {"13", "17", "19"} and (section == "13" or (graph_spec or {}).get("type") == "cartesian"):
            return "graph"
        if section in {"14", "20"}:
            return "geometry"
        if section in {"11", "12", "15", "16", "17", "18", "19"}:
            return "solution"
        return "short"

    @staticmethod
    def _select_examples(sub: dict[str, Any], skill_id: str, difficulty: int) -> list[dict[str, Any]]:
        """Prefer exact level examples; never let easy same-skill examples hide level 3."""
        examples = sub.get("examples", [])
        groups = (
            [x for x in examples if x.get("skill_id") == skill_id and x.get("difficulty") == difficulty],
            [x for x in examples if x.get("skill_id") == skill_id],
        )
        selected: list[dict[str, Any]] = []
        seen: set[int] = set()
        for group in groups:
            for example in group:
                marker = id(example)
                if marker not in seen:
                    selected.append(example)
                    seen.add(marker)
                if len(selected) == 4:
                    return selected
        return selected

    @classmethod
    def _available_difficulties(cls, sub: dict[str, Any], skill_id: str) -> list[int]:
        return sorted({
            int(task["difficulty"])
            for task in [*sub.get("examples", []), *sub.get("assessment_pool", [])]
            if task.get("skill_id") == skill_id
            and task.get("difficulty") in (1, 2, 3)
            and str(task.get("status") or sub.get("content_status") or "") in {"authored", "legacy_latexified"}
            and cls._valid_generated_task(cls._normalize_generated_result(task))
            and not cls._task_quality_issue(cls._normalize_generated_result(task))
        })

    @classmethod
    def _select_bank_task(
        cls,
        sub: dict[str, Any],
        skill_id: str,
        difficulty: int,
        previous_statements: list[str],
        generation_index: int,
    ) -> dict[str, Any] | None:
        """Select a vetted card from the bank; never invent mathematical content."""
        raw_tasks = [*(sub.get("assessment_pool") or []), *(sub.get("examples") or [])]
        valid: list[dict[str, Any]] = []
        for raw in raw_tasks:
            task = cls._normalize_generated_result(raw)
            status = str(task.get("status") or sub.get("content_status") or "")
            if status not in {"authored", "legacy_latexified"} or task.get("skill_id") != skill_id:
                continue
            if not cls._valid_generated_task(task) or cls._task_quality_issue(task):
                continue
            valid.append(task)
        if not valid:
            return None

        # Exact level first; if the bank has a gap, use the nearest authored level
        # for the same skill instead of asking an LLM to create a new task.
        valid.sort(key=lambda task: (abs(int(task.get("difficulty", difficulty)) - difficulty), int(task.get("difficulty", difficulty))))
        best_distance = abs(int(valid[0].get("difficulty", difficulty)) - difficulty)
        candidates = [task for task in valid if abs(int(task.get("difficulty", difficulty)) - difficulty) == best_distance]
        fresh = [task for task in candidates if str(task.get("statement", "")).strip() not in previous_statements]
        candidates = fresh or candidates
        selected = dict(candidates[generation_index % len(candidates)])
        selected["requested_difficulty"] = difficulty
        selected["available_difficulties"] = cls._available_difficulties(sub, skill_id)
        selected["source"] = "bank"
        selected["bank_task_id"] = selected.get("id")
        return selected

    @staticmethod
    def _normalize_math_text(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        value = value.replace(r"\dots", r"\ldots")
        if "°" not in value:
            return value
        parts = re.split(r"(\$\$[\s\S]*?\$\$|\$[^$\n]*\$)", value)
        for index, part in enumerate(parts):
            if not part:
                continue
            if part.startswith("$"):
                parts[index] = part.replace("°", r"^\circ")
            else:
                parts[index] = re.sub(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*°", r"$\1^\\circ$", part)
        return "".join(parts)

    @staticmethod
    def _normalize_graph_spec(spec: Any, statement: str = "") -> Any:
        if not isinstance(spec, dict):
            return spec
        elements = spec.get("elements")
        if not isinstance(elements, list):
            return spec
        cleaned: list[dict[str, Any]] = []
        seen: set[str] = set()
        for element in elements:
            if not isinstance(element, dict):
                continue
            comparable = dict(element)
            # Labels do not make an otherwise identical curve a second curve.
            if comparable.get("kind") == "function":
                comparable.pop("label", None)
            marker = json.dumps(comparable, ensure_ascii=False, sort_keys=True)
            if marker not in seen:
                cleaned.append(element)
                seen.add(marker)
        normalized = {**spec, "elements": cleaned}
        if normalized.get("type") == "figure":
            normalized = SkillsService._repair_figure_spec(normalized, statement)
        return normalized

    @staticmethod
    def _repair_figure_spec(spec: dict[str, Any], statement: str = "") -> dict[str, Any]:
        """Snap dependent points to declared geometric objects before rendering."""
        result = json.loads(json.dumps(spec, ensure_ascii=False))
        points = result.get("points")
        if not isinstance(points, dict):
            return result
        relations = list(result.get("relations") or [])

        # Equal tick marks on both halves identify a midpoint even in older specs.
        ticks = [el for el in result.get("elements", []) if el.get("kind") == "tick" and len(el.get("on", [])) == 2]
        for index, first in enumerate(ticks):
            for second in ticks[index + 1:]:
                if first.get("count", 1) != second.get("count", 1):
                    continue
                shared = set(first["on"]) & set(second["on"])
                if len(shared) == 1:
                    middle = shared.pop()
                    ends = sorted((set(first["on"]) | set(second["on"])) - {middle})  # sorted: порядок множества зависит от PYTHONHASHSEED
                    if len(ends) == 2:
                        relations.append({"kind": "midpoint", "point": middle, "from": ends[0], "to": ends[1]})

        # For an inscribed polygon every vertex must lie on the declared circle.
        if re.search(r"вписан\w*\s+в\s+окружност", statement, flags=re.IGNORECASE):
            circles = [el for el in result.get("elements", []) if el.get("kind") == "circle"]
            polygons = [el for el in result.get("elements", []) if el.get("kind") == "polygon"]
            if len(circles) == 1:
                circle = circles[0]
                for polygon in polygons:
                    for vertex in polygon.get("vertices", []):
                        if vertex != circle.get("center"):
                            relations.append({"kind": "point_on_circle", "point": vertex, "center": circle.get("center"), "radius": circle.get("radius")})

        # Backward-compatible inference for frequent Russian geometry wording.
        for name, a, b in re.findall(
            r"(?:точк[аеи]\s+)?([A-ZА-Я][A-ZА-Я0-9_]*)\s*[—-]\s*середин[аы]\s+(?:стороны\s+|отрезка\s+)?([A-ZА-Я])([A-ZА-Я])",
            statement,
            flags=re.IGNORECASE,
        ):
            relations.append({"kind": "midpoint", "point": name, "from": a, "to": b})
        for name, a, b in re.findall(
            r"точк[аеи]\s+([A-ZА-Я][A-ZА-Я0-9_]*)\s+(?:лежит|находится)\s+на\s+(?:стороне|отрезке)\s+([A-ZА-Я])([A-ZА-Я])",
            statement,
            flags=re.IGNORECASE,
        ):
            relations.append({"kind": "point_on_segment", "point": name, "from": a, "to": b})

        def pair(name: Any) -> list[float] | None:
            value = points.get(str(name))
            if isinstance(value, list) and len(value) == 2:
                try:
                    return [float(value[0]), float(value[1])]
                except (TypeError, ValueError):
                    return None
            return None

        def project_segment(p: list[float], a: list[float], b: list[float], default_t: float = 0.5) -> list[float]:
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            t = default_t if length2 == 0 else ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2
            t = max(0.0, min(1.0, t))
            return [a[0] + t * dx, a[1] + t * dy]

        # Two passes let intersections depend on points repaired in the first pass.
        for _ in range(2):
            for relation in relations:
                if not isinstance(relation, dict):
                    continue
                kind, name = relation.get("kind"), str(relation.get("point", ""))
                current = pair(name)
                if not current:
                    continue
                if kind in {"midpoint", "point_on_segment"}:
                    a, b = pair(relation.get("from")), pair(relation.get("to"))
                    if a and b:
                        try:
                            requested_t = float(relation.get("t", 0.5))
                        except (TypeError, ValueError):
                            requested_t = 0.5
                        points[name] = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] if kind == "midpoint" else project_segment(current, a, b, requested_t)
                elif kind == "point_on_circle":
                    center = pair(relation.get("center"))
                    try:
                        radius = float(relation.get("radius"))
                    except (TypeError, ValueError):
                        radius = 0
                    if center and radius > 0:
                        dx, dy = current[0] - center[0], current[1] - center[1]
                        length = math.hypot(dx, dy)
                        if length:
                            points[name] = [center[0] + radius * dx / length, center[1] + radius * dy / length]
                elif kind == "intersection":
                    lines = relation.get("lines") or []
                    if len(lines) != 2 or any(len(line) != 2 for line in lines):
                        continue
                    a, b, c, d = pair(lines[0][0]), pair(lines[0][1]), pair(lines[1][0]), pair(lines[1][1])
                    if not all((a, b, c, d)):
                        continue
                    den = (a[0]-b[0])*(c[1]-d[1])-(a[1]-b[1])*(c[0]-d[0])
                    if abs(den) < 1e-9:
                        continue
                    cross1, cross2 = a[0]*b[1]-a[1]*b[0], c[0]*d[1]-c[1]*d[0]
                    points[name] = [(cross1*(c[0]-d[0])-(a[0]-b[0])*cross2)/den, (cross1*(c[1]-d[1])-(a[1]-b[1])*cross2)/den]
        result["relations"] = relations
        return result

    def _find(self, subtopic_id: str, skill_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        for topic in self._topics:
            for sub in topic["subtopics"]:
                if sub["subtopic_id"] == subtopic_id:
                    skill = next((s for s in sub["skills"] if s["skill_id"] == skill_id), None)
                    if skill:
                        return topic, sub, skill
        raise KeyError("Неизвестная подтема или навык.")

    def _chat_json(self, system: str, payload: dict[str, Any], temperature: float,
                   fields: dict[str, str] | None = None) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                raw = llm.complete(
                    system=system,
                    user=json.dumps(payload, ensure_ascii=False),
                    default_model=self.default_model,
                    temperature=temperature if attempt == 0 else min(temperature, 0.3),
                    json_mode=True,
                    api="chat",
                    json_fields=fields,   # GigaChat короткий ответ без явных полей возвращает пустым (19.12)
                ) or "{}"
                cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
                if not cleaned.startswith("{"):
                    match = re.search(r"\{[\s\S]*\}", cleaned)
                    cleaned = match.group(0) if match else cleaned
                parsed = json.loads(cleaned)
                if not isinstance(parsed, dict) or not parsed:
                    raise ValueError("Модель вернула пустой JSON.")
                return parsed
            except llm.LLMBusy:   # своё в очереди уже отждали: ещё две попытки продлили бы ожидание до минуты
                raise
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Модель не вернула корректный JSON после трёх попыток: {last_error}") from last_error

    @staticmethod
    def _valid_generated_task(result: Any) -> bool:
        return isinstance(result, dict) and all(str(result.get(key, "")).strip() for key in ("statement", "answer", "solution", "answer_type"))

    @staticmethod
    def _normalize_generated_result(result: Any) -> dict[str, Any]:
        """Accept common provider shapes while keeping one internal task schema."""
        if not isinstance(result, dict):
            return {}
        for wrapper in ("task", "problem", "result", "data"):
            nested = result.get(wrapper)
            if isinstance(nested, dict):
                result = {**result, **nested}
                break
        aliases = {
            "statement": ("condition", "question", "problem_text", "условие", "задание"),
            "answer": ("correct_answer", "reference_answer", "ответ"),
            "solution": ("explanation", "reference_solution", "решение"),
            "answer_type": ("type", "response_type", "тип_ответа"),
            "requires_solution": ("need_solution",),
            "requires_graph": ("need_graph",),
        }
        normalized = dict(result)
        for canonical, alternatives in aliases.items():
            if normalized.get(canonical) not in (None, ""):
                continue
            for alternative in alternatives:
                if normalized.get(alternative) not in (None, ""):
                    normalized[canonical] = normalized[alternative]
                    break
        if not str(normalized.get("answer_type", "")).strip() and str(normalized.get("answer", "")).strip():
            normalized["answer_type"] = "text"
        return normalized

    @staticmethod
    def _missing_generated_fields(result: dict[str, Any]) -> list[str]:
        return [key for key in ("statement", "answer", "solution", "answer_type") if not str(result.get(key, "")).strip()]

    @staticmethod
    def _task_quality_issue(result: dict[str, Any]) -> str:
        """Reject a frequent impossible comparison before it reaches the student."""
        statement = str(result.get("statement", ""))
        compact = statement.replace("{", "").replace("}", "").replace(" ", "").lower()
        compares_inverse_parameters = "k_1" in compact and "k_2" in compact and re.search(r"больш|сравн", statement, re.IGNORECASE)
        if compares_inverse_parameters:
            pairs = re.findall(r"\(\s*(-?\d+(?:[.,]\d+)?)\s*[;,]\s*(-?\d+(?:[.,]\d+)?)\s*\)", statement)
            if len(pairs) >= 2:
                products = [float(x.replace(",", ".")) * float(y.replace(",", ".")) for x, y in pairs[:2]]
                if math.isclose(products[0], products[1], rel_tol=1e-9, abs_tol=1e-9):
                    return "Обе точки задают одинаковое значение k, поэтому графики совпадают и сравнение большего |k| невозможно."
        solution = str(result.get("solution", "")).lower().replace("ё", "е")
        if re.search(r"сумм\w*.*(?:натуральн\w*|числ\w*).*\b0\b", statement.lower().replace("ё", "е"), re.DOTALL) and re.search(r"(?:не\s+явля\w*|не\s+будет|перестает).*натуральн", solution):
            return "Прибавление нуля не меняет натуральное число; эталон ошибочно нарушает свойство n + 0 = n."
        if re.search(r"(?:числ[оа]\s+)?[1-9]\d*\b.{0,60}?\b(?:не\s+явля\w*|не\s+будет).*?натуральн", solution):
            return "Эталон ошибочно называет положительное целое число ненатуральным. Нужно отличать натуральность числа от выполнения дополнительных условий задачи."
        if re.search(r"заполни\w*\s+пропуск", statement, re.IGNORECASE) and not re.search(
            r"_{2,}|…|\.\.\.|□|\[\s*\]|\(\s*\)", statement
        ):
            return "Условие требует заполнить пропуски, но ни одного обозначенного пропуска в нём нет."
        if re.search(r"сколько\s+равновозможн\w*\s+исход", statement, re.IGNORECASE):
            return (
                "Фраза «сколько равновозможных исходов» неоднозначна без явного описания элементарного исхода. "
                "Нужно спросить конкретную вероятность или точно определить пространство исходов."
            )
        if re.search(r"(?:урн|мешк|коробк)\w*", statement, re.IGNORECASE) and re.search(
            r"(?:выбира|вынима|достава)\w*\s+\d+", statement, re.IGNORECASE
        ) and not re.search(r"(?:без\s+возвращения|с\s+возвращением|одновременно)", statement, re.IGNORECASE):
            return "В вероятностной задаче не указан способ выбора: с возвращением, без возвращения или одновременно."
        solved = SkillsService._solve_simple_linear_equation(statement)
        if solved is not None and not SkillsService._answer_matches_value(result.get("answer"), solved):
            return (
                "Эталонный ответ не совпадает с результатом линейного уравнения: "
                f"правильное значение x = {SkillsService._fraction_text(solved)}."
            )
        evaluated = SkillsService._evaluate_substitution_task(statement)
        if evaluated is not None and not SkillsService._answer_matches_value(result.get("answer"), evaluated):
            return (
                "Эталонный ответ не совпадает с точным значением выражения: "
                f"правильный результат {SkillsService._fraction_text(evaluated)}."
            )
        return ""

    @staticmethod
    def _linear_expression(value: str) -> tuple[Fraction, Fraction] | None:
        """Parse a safe affine expression and return coefficients (a, b) for ax+b."""
        value = value.replace(r"\left", "").replace(r"\right", "")
        value = value.replace(r"\cdot", "*").replace("·", "*").replace("−", "-")
        value = value.replace("{", "(").replace("}", ")").replace("^", "**")
        value = re.sub(r"(?<=\d),(?=\d)", ".", value)
        value = re.sub(r"(?<=[\d)x])(?=[x(])", "*", value, flags=re.IGNORECASE)
        value = re.sub(r"(?<=x)(?=\d|\()", "*", value, flags=re.IGNORECASE)
        if re.search(r"[^0-9xX+\-*/().\s]", value):
            return None
        try:
            tree = ast.parse(value, mode="eval")
        except (SyntaxError, ValueError):
            return None

        def walk(node: ast.AST) -> tuple[Fraction, Fraction]:
            if isinstance(node, ast.Expression):
                return walk(node.body)
            if isinstance(node, ast.Name) and node.id.lower() == "x":
                return Fraction(1), Fraction(0)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return Fraction(0), Fraction(str(node.value))
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                a, b = walk(node.operand)
                return (a, b) if isinstance(node.op, ast.UAdd) else (-a, -b)
            if isinstance(node, ast.BinOp):
                left = walk(node.left)
                right = walk(node.right)
                if isinstance(node.op, ast.Add):
                    return left[0] + right[0], left[1] + right[1]
                if isinstance(node.op, ast.Sub):
                    return left[0] - right[0], left[1] - right[1]
                if isinstance(node.op, ast.Mult):
                    if left[0] and right[0]:
                        raise ValueError("non-linear")
                    if left[0]:
                        return left[0] * right[1], left[1] * right[1]
                    if right[0]:
                        return right[0] * left[1], right[1] * left[1]
                    return Fraction(0), left[1] * right[1]
                if isinstance(node.op, ast.Div):
                    if right[0] or right[1] == 0:
                        raise ValueError("variable or zero divisor")
                    return left[0] / right[1], left[1] / right[1]
            raise ValueError("unsupported expression")

        try:
            return walk(tree)
        except (ValueError, ZeroDivisionError):
            return None

    @classmethod
    def _solve_simple_linear_equation(cls, statement: str) -> Fraction | None:
        """Deterministically solve an explicit one-variable linear equation in a task."""
        candidates = re.findall(r"\$([^$\n]*=[^$\n]*)\$", str(statement or ""))
        if not candidates:
            candidates = re.findall(r"(?<![<>])([\dXx()\s+\-*/·]+=[\dXx()\s+\-*/·]+)", str(statement or ""))
        for candidate in candidates:
            if candidate.count("=") != 1 or not re.search(r"\bx\b|\d\s*x|x\s*\(", candidate, re.IGNORECASE):
                continue
            left_text, right_text = candidate.split("=", 1)
            left = cls._linear_expression(left_text)
            right = cls._linear_expression(right_text)
            if left is None or right is None:
                continue
            coefficient = left[0] - right[0]
            if coefficient:
                return (right[1] - left[1]) / coefficient
        return None

    @staticmethod
    def _fraction_text(value: Fraction) -> str:
        return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"

    @classmethod
    def _answer_matches_value(cls, answer: Any, expected: Fraction) -> bool:
        value = str(answer or "").strip().replace("−", "-").replace(",", ".")
        value = value.replace("$", "").replace(r"\(", "").replace(r"\)", "")
        value = re.sub(r"^\s*x\s*=\s*", "", value, flags=re.IGNORECASE).strip(" .;\n\t")
        latex_fraction = re.fullmatch(r"\\frac\s*\{\s*(-?\d+)\s*}\s*\{\s*(\d+)\s*}", value)
        if latex_fraction:
            value = f"{latex_fraction.group(1)}/{latex_fraction.group(2)}"
        candidates = [value]
        final_value = re.search(
            r"(?:=|ответ\s*[:—-]?)\s*(?:[a-z]\s*=\s*)?(-?\d+(?:\.\d+)?(?:/\d+)?)\s*[.;]?\s*$",
            value,
            re.IGNORECASE,
        )
        if final_value:
            candidates.append(final_value.group(1))
        for candidate in candidates:
            try:
                if Fraction(candidate) == expected:
                    return True
            except (ValueError, ZeroDivisionError):
                continue
        return False

    @staticmethod
    def _numeric_expression(value: str, variables: dict[str, Fraction]) -> Fraction | None:
        """Evaluate a small arithmetic expression without eval or model inference."""
        value = value.replace(r"\left", "").replace(r"\right", "")
        value = value.replace(r"\cdot", "*").replace("·", "*").replace("−", "-")
        value = value.replace("{", "(").replace("}", ")").replace("^", "**")
        value = re.sub(r"(?<=\d),(?=\d)", ".", value)
        names = "".join(re.escape(name) for name in variables)
        value = re.sub(rf"(?<=[\d){names}])(?=[{names}(])", "*", value, flags=re.IGNORECASE)
        value = re.sub(rf"(?<=[{names}])(?=\d|\()", "*", value, flags=re.IGNORECASE)
        if re.search(rf"[^0-9{names}+\-*/().\s]", value, re.IGNORECASE):
            return None
        try:
            tree = ast.parse(value, mode="eval")
        except (SyntaxError, ValueError):
            return None

        def walk(node: ast.AST) -> Fraction:
            if isinstance(node, ast.Expression):
                return walk(node.body)
            if isinstance(node, ast.Name) and node.id.lower() in variables:
                return variables[node.id.lower()]
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return Fraction(str(node.value))
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
                result = walk(node.operand)
                return result if isinstance(node.op, ast.UAdd) else -result
            if isinstance(node, ast.BinOp):
                left, right = walk(node.left), walk(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
                if isinstance(node.op, ast.Pow) and right.denominator == 1 and abs(right) <= 10:
                    return left ** right.numerator
            raise ValueError("unsupported arithmetic expression")

        try:
            return walk(tree)
        except (ValueError, ZeroDivisionError, OverflowError):
            return None

    @classmethod
    def _evaluate_substitution_task(cls, statement: str) -> Fraction | None:
        """Find `expression при x=..., y=...` tasks and calculate their exact value."""
        text = str(statement or "")
        variables = {
            name.lower(): Fraction(raw.replace("−", "-").replace(",", "."))
            for name, raw in re.findall(
                r"\b([a-zA-Z])\s*=\s*([−-]?\d+(?:[.,]\d+)?)",
                text,
            )
        }
        if not variables or not re.search(r"найд\w*\s+значен\w*\s+выражен", text, re.IGNORECASE):
            return None
        for candidate in re.findall(r"\$([^$\n]+)\$", text):
            if "=" in candidate or not any(re.search(rf"\b{name}\b", candidate, re.IGNORECASE) for name in variables):
                continue
            result = cls._numeric_expression(candidate, variables)
            if result is not None:
                return result
        return None

    @staticmethod
    def _is_error_analysis_task(statement: str) -> bool:
        return bool(re.search(
            r"(?:найди\w*|укажи\w*|обнаруж\w*|исправ\w*)[^.!?]{0,80}ошиб\w*|ошиб\w*[^.!?]{0,80}(?:найди\w*|укажи\w*|исправ\w*)",
            str(statement or ""),
            re.IGNORECASE,
        ))

    def _judge_task_semantics(self, result: dict[str, Any]) -> tuple[bool, str]:
        """Independently solve every candidate before it can reach a student."""
        statement = str(result.get("statement", ""))
        is_error_analysis = self._is_error_analysis_task(statement)
        verdict = self._chat_json(
            "Ты независимый редактор математических заданий для 9 класса. Сначала самостоятельно реши задачу, не доверяя эталону, затем верни только JSON. Отклоняй недоопределённые, противоречивые и нерешаемые задачи, задачи с отсутствующими пропусками/данными и задачи, где эталон не следует из условия. Если условие просит найти ошибку, в исходном рассуждении должна быть реальная математическая или логическая ошибка; стилистический недостаток ошибкой не считается.",
            {
                "statement": statement,
                "reference_answer": result.get("answer"),
                "reference_solution": result.get("solution"),
                "is_error_analysis_task": is_error_analysis,
                "criteria": {
                    "well_posed": "Все необходимые данные и требуемые элементы присутствуют; вопрос однозначен либо явно допускает несколько ответов.",
                    "has_valid_solution": "Существует хотя бы одно решение, удовлетворяющее всем ограничениям условия.",
                    "reference_is_consistent": "Эталонный ответ и решение математически верны и непосредственно следуют из условия.",
                    "has_actual_error": "Для задания на поиск ошибки: в исходном рассуждении есть объективно ложный шаг. Для остальных задач верни true.",
                },
                "output": {
                    "well_posed": "boolean",
                    "has_valid_solution": "boolean",
                    "has_actual_error": "boolean",
                    "reference_is_consistent": "boolean",
                    "reason": "краткая конкретная причина",
                },
            },
            0.0,
        )
        accepted = (
            verdict.get("well_posed") is True
            and verdict.get("has_valid_solution") is True
            and verdict.get("reference_is_consistent") is True
            and (not is_error_analysis or verdict.get("has_actual_error") is True)
        )
        return accepted, str(verdict.get("reason", "Условие, ограничения и эталонное решение не согласованы."))

    @staticmethod
    def _has_false_natural_number_claim(value: Any) -> bool:
        text = str(value or "").lower().replace("ё", "е")
        return bool(re.search(r"(?:числ[оа]\s+)?[1-9]\d*\b.{0,60}?\b(?:не\s+явля\w*|не\s+будет).*?натуральн", text))

    @staticmethod
    def _requires_written_solution(statement: str, declared: Any) -> bool:
        if declared is True:
            return True
        return bool(re.search(
            r"\b(обоснуй\w*|объясни\w*|докажи\w*|исправь\w*\s+ошиб\w*|найди\w*\s+(?:и\s+)?исправь\w*|покажи\w*,?\s+что|укажи\w*\s+одз)\b",
            statement,
            re.IGNORECASE,
        ))

    @staticmethod
    def _requests_domain_restrictions(statement: str) -> bool:
        return bool(re.search(r"\b(?:одз|област\w*\s+допустим\w*\s+значен\w*)\b", str(statement or ""), re.IGNORECASE))

    @staticmethod
    def _contains_domain_restrictions(student_text: str) -> bool:
        """Recognise an actually written restriction; never let the LLM invent one."""
        text = (
            str(student_text or "").lower().replace("−", "-")
            .replace("\\neq", "≠").replace("\\ne", "≠").replace("\\pm", "±")
        )
        return bool(
            re.search(r"\bодз\b", text, re.IGNORECASE)
            or re.search(r"[a-zа-я]\s*(?:≠|!=|не\s+рав\w*)\s*[-+±]?\s*\d", text, re.IGNORECASE)
            or re.search(r"[a-zа-я]\s*\^?\s*\d*\s*[-+]\s*\d+\s*(?:≠|!=)\s*0", text, re.IGNORECASE)
            or re.search(r"[a-zа-я]\s*(?:∈|\\in)\s*", text, re.IGNORECASE)
        )

    @staticmethod
    def _statement_structure(statement: str) -> str:
        """Remove cosmetic numeric changes so repeated mathematical templates are detected."""
        value = statement.lower().replace("ё", "е")
        value = re.sub(r"\d+(?:[.,]\d+)?", "#", value)
        value = re.sub(r"[a-zа-я](?=\s*[=<>])", "v", value)
        value = re.sub(r"\s+", " ", value)
        return value.strip(" .")

    @classmethod
    def _repeats_previous_structure(cls, statement: str, previous: list[str]) -> bool:
        structure = cls._statement_structure(statement)
        return bool(structure) and any(cls._statement_structure(item) == structure for item in previous)

    def _judge_task_novelty(self, skill: str, statement: str, previous: list[str]) -> tuple[bool, str]:
        if not previous:
            return True, ""
        if self._repeats_previous_structure(statement, previous):
            return False, "Совпадает нормализованный шаблон условия."
        verdict = self._chat_json(
            "Ты проверяешь качество генератора учебных задач. Верни только JSON. Будь строгим: замена чисел, букв, имён, сюжета или перефразировка при том же способе решения не является новой структурой.",
            {
                "selected_skill": skill,
                "candidate_statement": statement,
                "previous_statements": previous,
                "criteria": {
                    "aligned": "Кандидат проверяет именно selected_skill, а не соседний навык.",
                    "structurally_new": "Для решения требуется иной тип рассуждения, представление данных, направление вопроса или учебное действие, а не тот же алгоритм с другими числами.",
                },
                "output": {"aligned": "boolean", "structurally_new": "boolean", "reason": "краткая причина"},
            },
            0.0,
        )
        accepted = verdict.get("aligned") is True and verdict.get("structurally_new") is True
        return accepted, str(verdict.get("reason", "Кандидат не прошёл проверку разнообразия."))

    def theory(self, subtopic_id: str, skill_id: str) -> dict[str, Any]:
        topic, sub, skill = self._find(subtopic_id, skill_id)
        if self.mock:
            return {
                "title": skill["title"],
                "meaning": f"Навык «{skill['title']}» нужен, чтобы распознавать тип задачи и выбирать подходящий способ решения.",
                "definitions": ["Основные обозначения и понятия темы формулируются до начала вычислений."],
                "rules": ["Используйте правило только после проверки условий его применения."],
                "algorithm": ["Прочитайте условие и выделите данные.", "Выберите правило.", "Выполните действия по шагам.", "Проверьте ответ."],
                "common_mistakes": ["Применение правила без проверки ограничений.", "Отсутствие проверки полученного ответа."],
                "example": {"problem": "Пример по выбранному навыку.", "steps": ["Определяем известные данные.", "Применяем правило.", "Получаем ответ и проверяем его."], "answer": "Ответ подтверждён проверкой."},
            }
        examples = self._select_examples(sub, skill_id, 1)[:2]
        result = self._chat_json(
            "Ты объясняешь ученику 9 класса теорию перед персональным занятием по математике. Верни только JSON строго заданной структуры. Объясняй ясно, математически точно и без повторов. Каждый раздел должен выполнять свою функцию: смысл темы, определения, правила, алгоритм, ошибки и полностью разобранный пример. Не смешивай теорию с самостоятельным заданием и не задавай ученику вопросов.",
            {
                "section": topic.get("section"),
                "topic": topic.get("topic"),
                "subtopic": sub.get("title"),
                "skill": skill.get("title"),
                "common_errors": [item.get("description", "") for item in sub.get("common_errors", [])[:4]],
                "reference_examples": [{key: item.get(key) for key in ("statement", "solution")} for item in examples],
                "requirements": {
                    "meaning": "2–4 предложения: что это за тема, в каких задачах встречается и что ученик научится делать",
                    "definitions": "массив из 1–4 коротких точных определений; только необходимые понятия",
                    "rules": "массив из 2–5 ключевых правил или формул с условиями применения",
                    "algorithm": "массив из 3–7 действий в правильной последовательности; каждый пункт начинается с глагола",
                    "common_mistakes": "массив из 2–4 конкретных ошибок и краткое пояснение, как их избежать",
                    "example": "объект с полями problem, steps и answer: ясное условие, 3–7 последовательных шагов с вычислениями и финальная проверка ответа",
                },
                "output": {"title": "название", "meaning": "строка", "definitions": ["строка"], "rules": ["строка"], "algorithm": ["строка"], "common_mistakes": ["строка"], "example": {"problem": "строка", "steps": ["строка"], "answer": "строка с проверкой"}},
            },
            0.2,
        )
        title = str(result.get("title") or skill["title"]).strip()
        meaning = str(result.get("meaning", "")).strip()
        definitions = [str(item).strip() for item in result.get("definitions", []) if str(item).strip()][:4]
        rules = [str(item).strip() for item in result.get("rules", []) if str(item).strip()][:5]
        algorithm = [str(item).strip() for item in result.get("algorithm", []) if str(item).strip()][:7]
        common_mistakes = [str(item).strip() for item in result.get("common_mistakes", []) if str(item).strip()][:4]
        raw_example = result.get("example") if isinstance(result.get("example"), dict) else {}
        example = {
            "problem": str(raw_example.get("problem", "")).strip(),
            "steps": [str(item).strip() for item in raw_example.get("steps", []) if str(item).strip()][:7],
            "answer": str(raw_example.get("answer", "")).strip(),
        }
        if not meaning or not rules or not algorithm or not common_mistakes or not example["problem"] or not example["steps"] or not example["answer"]:
            raise ValueError("Модель вернула неполный теоретический блок.")
        return {"title": title, "meaning": meaning, "definitions": definitions, "rules": rules, "algorithm": algorithm, "common_mistakes": common_mistakes, "example": example}

    def generate(self, subtopic_id: str, skill_id: str, difficulty: int, previous_statements: list[str] | None = None, generation_index: int = 0, lesson_phase: str = "practice", secondary_topic: str | None = None, oge_task_number: int | None = None) -> dict[str, Any]:
        topic, sub, skill = self._find(subtopic_id, skill_id)
        numbers = oge_task_numbers(subtopic_id)
        if oge_task_number is not None and oge_task_number not in numbers:
            raise ValueError("Выбранная подтема не связана с этим номером ОГЭ.")
        previous_statements = [str(item).strip() for item in (previous_statements or []) if str(item).strip()][-6:]
        bank_result = self._select_bank_task(sub, skill_id, difficulty, previous_statements, generation_index)
        if bank_result is not None:
            result = bank_result
        elif self.mock:
            result = {"statement": "Решите уравнение $x^2-9x=0$.", "answer": "$0; 9$", "solution": "$x(x-9)=0$.", "answer_type": "number_set", "requires_solution": False}
        elif os.getenv("AXIOM_ALLOW_FREE_GENERATION") != "1":
            raise ValueError(
                "Для выбранного навыка пока нет проверенной карточки в банке. "
                "Свободная генерация отключена, чтобы не показывать ученику непроверенное задание."
            )
        else:
            examples = self._select_examples(sub, skill_id, difficulty)
            profile = self._profiles.get(skill_id, {}).get("levels", {}).get(str(difficulty), {})
            variation_modes = (
                "прямое решение или вычисление с конкретным итоговым ответом",
                "поиск и исправление содержательной ошибки в готовом рассуждении",
                "обратный вопрос: восстановить исходные данные по результату",
                "восстановление пропущенного элемента или условия",
                "сравнение двух способов решения или представлений одного объекта",
                "составление собственного примера, удовлетворяющего заданным условиям",
                "выбор верного варианта с объяснением, почему остальные неверны",
                "классификация нескольких объектов с кратким обоснованием",
            )
            variation_mode = variation_modes[generation_index % len(variation_modes)]
            classification_rule = (
                "Классификацию можно использовать только тогда, когда она прямо указана в required_variation_mode. "
                "Во всех остальных случаях запрещены формулировки «классифицируйте», «распределите по группам» и перечень однотипных объектов для сортировки."
            )
            lesson_rule = (
                f"Это задача-мост. Сохрани основной навык «{skill['title']}» и добавь ровно один простой элемент темы «{secondary_topic}». Обе части должны реально требоваться для решения."
                if lesson_phase == "bridge" and secondary_topic else
                "Это обычный этап занятия: проверяй только основной выбранный навык, не добавляя новую тему."
            )
            payload = {
                    "request": f"Создай одно новое задание строго на указанный навык и уровень. ОБЯЗАТЕЛЬНАЯ ФОРМА НОВОГО ЗАДАНИЯ: {variation_mode}. Поле skill — единственная допустимая центральная математическая цель и имеет приоритет над общим описанием подтемы, уровня и списком соседних навыков. Не подменяй навык соседним и не имитируй сложность только большими числами. Самостоятельно реши задание для внутренней проверки, но верни эталон только в служебных полях answer и solution.",
                    "topic": topic["topic"], "subtopic": sub["title"], "skill": skill["title"], "difficulty": difficulty,
                    "difficulty_description": sub.get("difficulty_levels", {}).get(str(difficulty), ""),
                    "skill_level_profile": profile,
                    "constraints": sub.get("generation_rules", {}).get("constraints", []),
                    "examples": [] if previous_statements else [{k: x.get(k) for k in ("statement", "answer", "answer_type", "solution", "requires_graph", "graph_spec")} for x in examples],
                    "previous_statements_to_avoid": previous_statements,
                    "required_variation_mode": variation_mode,
                    "diversity_requirement": "Сохрани точный проверяемый навык, но измени форму деятельности согласно required_variation_mode. Нельзя вводить математическое понятие или операцию из соседнего навыка ради разнообразия. Простая замена чисел, имён точек или бытового сюжета запрещена.",
                    "classification_rule": classification_rule,
                    "lesson_rule": lesson_rule,
                    "wording_rule": "Формулируй один однозначный вопрос без лишнего промежуточного вопроса. Для выбора нескольких предметов из урны, мешка или коробки обязательно укажи «без возвращения», «с возвращением» или «одновременно». Запрещена фраза «сколько равновозможных исходов»: вместо неё спроси конкретную вероятность либо явно определи, что считается одним элементарным исходом, и спроси число элементарных исходов.",
                    "alignment_check": "Перед ответом сформулируй для себя, какое единственное действие ученика проверяется. Оно должно дословно соответствовать полю skill. Если задача в основном проверяет соседнее умение из constraints или examples, перепиши её.",
                    "error_analysis_rule": "Если required_variation_mode требует найти и исправить ошибку, помести в исходное рассуждение ровно одну реальную содержательную ошибку. Сначала самостоятельно проверь, что хотя бы одно утверждение объективно ложно. В solution явно процитируй ошибочный шаг и запиши верное исправление. Запрещено просить найти ошибку в полностью правильном рассуждении.",
                    "graph_spec_schema": "Если для условия нужен рисунок, обязательно верни requires_graph=true и graph_spec в том же формате, что в образцах: cartesian, figure или number_line. Не дублируй одну и ту же линию функции. Геометрические углы записывай в LaTeX, например $60^\\circ$. Для figure обязательно добавь relations для всех зависимых точек: midpoint {point,from,to}, point_on_segment {point,from,to,t}, point_on_circle {point,center,radius}, intersection {point,lines:[[A,B],[C,D]]}. Перед ответом проверь, что каждая упомянутая в условии точка действительно находится на нужной стороне/окружности, а все нужные отрезки соединены.",
                    "output": {"statement": "условие с LaTeX в $...$", "answer": "эталон", "answer_type": "number|number_set|point|point_set|interval|expression|text|proof", "solution": "эталонное решение", "requires_solution": "true для доказательства или развёрнутой задачи, иначе false", "requires_graph": "boolean", "graph_spec": "объект рисунка или null"},
                }
            result: dict[str, Any] = {}
            best_complete: dict[str, Any] = {}
            for generation_attempt in range(5):
                payload["generation_attempt"] = generation_attempt + 1
                candidate = self._normalize_generated_result(self._chat_json(
                    "Ты составляешь корректные задания по математике для ученика 9 класса. Верни только JSON. Не показывай ответ или решение ученику. Поле skill задаёт точную и единственную проверяемую цель; сведения о подтеме и примеры не разрешают переходить к соседнему навыку. Поле required_variation_mode обязательно: форма задания должна соответствовать ему, даже если привычный шаблон проще. Строго соблюдай запрошенный уровень сложности; уровень 3 должен быть существенно сложнее уровней 1 и 2.",
                    payload,
                    0.7,
                ))
                if sum(bool(str(candidate.get(key, "")).strip()) for key in ("statement", "answer", "solution", "answer_type")) > sum(bool(str(result.get(key, "")).strip()) for key in ("statement", "answer", "solution", "answer_type")):
                    result = candidate
                if self._valid_generated_task(result):
                    quality_issue = self._task_quality_issue(result)
                    if quality_issue:
                        payload["rejected_statement"] = result.get("statement")
                        payload["rejection_reason"] = quality_issue
                        result = {}
                        continue
                    semantically_valid, semantic_reason = self._judge_task_semantics(result)
                    if not semantically_valid:
                        payload["rejected_statement"] = result.get("statement")
                        payload["rejection_reason"] = semantic_reason
                        result = {}
                        continue
                    best_complete = result
                    accepted, reason = self._judge_task_novelty(skill["title"], str(result.get("statement", "")), previous_statements)
                    if accepted:
                        break
                    payload["rejected_statement"] = result.get("statement")
                    payload["rejection_reason"] = reason
                    result = {}
            if not self._valid_generated_task(result):
                missing = self._missing_generated_fields(result)
                logger.warning(
                    "Incomplete generated skill task; requesting repair",
                    extra={"subtopic_id": subtopic_id, "skill_id": skill_id, "difficulty": difficulty, "missing": missing},
                )
                repaired = self._normalize_generated_result(self._chat_json(
                    "Восстанови неполное математическое задание. Верни только плоский JSON с обязательными непустыми полями statement, answer, solution, answer_type. Условие, ответ и решение должны строго соответствовать друг другу.",
                    {"incomplete_task": result, "missing_fields": missing, "original_request": payload},
                    0.1,
                ))
                if self._valid_generated_task(repaired):
                    quality_issue = self._task_quality_issue(repaired)
                    semantically_valid, _ = self._judge_task_semantics(repaired) if not quality_issue else (False, quality_issue)
                    if not quality_issue and semantically_valid:
                        best_complete = repaired
                        accepted, _ = self._judge_task_novelty(skill["title"], str(repaired.get("statement", "")), previous_statements)
                        if accepted:
                            result = repaired
            if not self._valid_generated_task(result) and best_complete:
                logger.warning(
                    "Novelty judge rejected every candidate; using the best complete task",
                    extra={"subtopic_id": subtopic_id, "skill_id": skill_id, "difficulty": difficulty},
                )
                result = best_complete
            if not self._valid_generated_task(result):
                verified_examples = []
                for example in examples:
                    normalized = self._normalize_generated_result(example)
                    semantic_ok = False
                    if self._valid_generated_task(normalized) and not self._task_quality_issue(normalized):
                        semantic_ok, _ = self._judge_task_semantics(normalized)
                    if semantic_ok:
                        verified_examples.append(normalized)
                fallback = next(
                    (
                        example for example in verified_examples
                        if not self._repeats_previous_structure(str(example.get("statement", "")), previous_statements)
                    ),
                    verified_examples[0] if verified_examples else None,
                )
                if fallback:
                    logger.warning(
                        "LLM task repair failed; using verified knowledge-base example",
                        extra={
                            "subtopic_id": subtopic_id,
                            "skill_id": skill_id,
                            "difficulty": difficulty,
                            "repeats_previous_structure": self._repeats_previous_structure(
                                str(fallback.get("statement", "")), previous_statements
                            ),
                        },
                    )
                    result = fallback
                else:
                    missing = ", ".join(self._missing_generated_fields(result))
                    raise ValueError(f"Модель не заполнила обязательные поля: {missing}.")
        result["statement"] = self._normalize_math_text(result.get("statement", ""))
        result["requires_solution"] = self._requires_written_solution(result["statement"], result.get("requires_solution"))
        result["graph_spec"] = self._normalize_graph_spec(result.get("graph_spec"), result["statement"])
        if subtopic_id.startswith("20."):
            result["requires_graph"] = False
            result["graph_spec"] = None
        result.update({"id": os.urandom(8).hex(), "skill": skill["title"], "difficulty": int(result.get("difficulty", difficulty)), "subtopic_id": subtopic_id, "skill_id": skill_id, "oge_task_number": oge_task_number if oge_task_number is not None else self._oge_task_number(subtopic_id), "oge_task_numbers": numbers, "workspace_type": self._workspace_type(subtopic_id, result.get("graph_spec"), result["statement"])})
        self._generated[result["id"]] = result
        return {k: v for k, v in result.items() if k not in {"answer", "solution"}}

    def check(self, task_id: str, student_answer: str, student_solution: str) -> dict[str, Any]:
        task = self._generated.get(task_id)
        if not task:
            raise KeyError("Задание не найдено. Возможно, сервер был перезапущен — сгенерируйте новое.")
        return self.check_task(task, student_answer, student_solution)

    _REVIEW_FIELDS = {"assessment": "text", "verdict": "text", "errors": "text", "explanation": "text", "next_step": "text"}

    @staticmethod
    def _normalize_review(reviewed: dict[str, Any]) -> None:
        """Через поля GigaChat отдаёт errors строкой, а дальше ждут список; в конце текста бывает лишняя кавычка."""
        for key in ("verdict", "explanation", "next_step"):
            value = reviewed.get(key)
            if isinstance(value, str) and value.rstrip().endswith('"') and value.count('"') % 2:
                reviewed[key] = value.rstrip()[:-1].rstrip()
        errors = reviewed.get("errors")
        if isinstance(errors, str):
            text = errors.strip().strip("[]\"'").strip()
            reviewed["errors"] = [text] if re.search(r"\w\w", text) and text.lower() not in {"нет", "none", "null"} else []

    def check_task(self, task: dict[str, Any], student_answer: str, student_solution: str) -> dict[str, Any]:
        """Та же проверка, но задание приходит целиком (AXIOM хранит банк у себя и id этого процесса не знает)."""
        if self.mock:
            correct = "0" in student_answer and "9" in student_answer
            return {"correct": correct, "assessment": "correct" if correct else "incorrect", "verdict": "Верно." if correct else "Пока неверно.", "errors": [] if correct else ["Проверьте, не потерян ли один из корней."], "explanation": "Вынесите $x$ за скобки и приравняйте каждый множитель к нулю.", "next_step": "Переходите дальше." if correct else "Запишите разложение на множители."}
        pedagogy = self.pedagogy.safe_format_context(
            f"{task.get('skill', '')}. {task.get('statement', '')}. "
            f"Проверить ответ и решение ученика, диагностировать ошибку и объяснить следующий шаг."
        )
        student_workspace: dict[str, Any] | None = None
        if task.get("workspace_type") == "graph":
            try:
                parsed_workspace = json.loads(student_solution)
                if isinstance(parsed_workspace, dict):
                    student_workspace = parsed_workspace
            except (TypeError, json.JSONDecodeError):
                student_workspace = None
        grading_context = {
            "statement": task.get("statement"), "reference_answer": task.get("answer"), "reference_solution": task.get("solution"),
            "answer_type": task.get("answer_type"), "student_answer": student_answer, "student_solution": student_solution,
            "reference_graph_spec": task.get("graph_spec") if task.get("workspace_type") == "graph" else None,
            "student_graph_workspace": student_workspace,
            "pedagogical_context": pedagogy,
            "pedagogy_rule": "Используй контекст для способа объяснения и проверки, но математический эталон имеет приоритет.",
            "speaker_rule": "Слова «ученик утверждает» внутри statement могут описывать вымышленного персонажа задачи. student_answer и student_solution — это ответ реального пользователя, который может правильно опровергать персонажа. Никогда не приписывай пользователю ошибочное утверждение персонажа.",
            "assessment_rule": "assessment=correct только если ответ и требуемое обоснование верны; assessment=partial, если итоговый ответ верен, но обязательное обоснование отсутствует или существенно неполно; assessment=incorrect, если итог неверен. correct=true только при assessment=correct.",
            "justification_rule": "Оценивай наличие и достаточность обоснования по математическому смыслу всего student_solution, а не по ключевым словам, длине текста или пунктуации. Краткое определение, верный признак, вычисление или логическая связь могут быть достаточным обоснованием. Наличие слов «так как» само по себе ничего не доказывает.",
            "graph_rule": "Если переданы reference_graph_spec и student_graph_workspace, проверь математические параметры построенных учеником кривых и точек. Эталонный график служит только для проверки и не должен упоминаться как заранее показанный ученику.",
            "natural_numbers_rule": "Положительные целые числа 1, 2, 3, ... являются натуральными. Если натуральное число не удовлетворяет дополнительному условию отбора (например, не кратно заданному числу), пиши «не удовлетворяет условию», а не «не является натуральным».",
            "output": {"correct": "boolean", "assessment": "correct|partial|incorrect", "verdict": "краткий итог", "errors": ["конкретные ошибки"], "explanation": "понятное объяснение", "next_step": "что исправить или изучать дальше"},
        }
        reviewed = self._chat_json(
            "Ты доброжелательный, но строгий преподаватель ОГЭ и одновременно редактор собственной проверки. Сначала молча реши задачу по statement и эталону, затем оцени только реального пользователя из student_answer/student_solution и перед отправкой ещё раз проверь согласованность результата. Если в statement есть вымышленный «ученик» или автор ошибочного утверждения, никогда не смешивай его с реальным пользователем: пользователь прав, если корректно опроверг персонажа. Не допускай, чтобы один вариант одновременно назывался верным и неверным. Поля correct, assessment, verdict, errors, explanation и next_step должны согласовываться. Если работа полностью верна, errors должен быть пустым. Все формулы заключай в $...$ и не оставляй пустых мест после слов «уравнение», «функция» или «выражение». Верни только JSON.",
            grading_context,
            0.0,
            fields=self._REVIEW_FIELDS,
        )
        self._normalize_review(reviewed)
        assessment = str(reviewed.get("assessment", "")).lower()
        if assessment not in {"correct", "partial", "incorrect"}:
            assessment = "correct" if reviewed.get("correct") is True else "incorrect"
        reviewed["assessment"] = assessment
        reviewed["correct"] = assessment == "correct"

        # The language model is not allowed to contradict an equation that can be
        # checked exactly. This also protects already generated tasks whose saved
        # reference answer was inconsistent with their own statement.
        statement = str(task.get("statement", ""))
        solved_linear = self._solve_simple_linear_equation(statement)
        evaluated_expression = self._evaluate_substitution_task(statement)
        exact_result = solved_linear if solved_linear is not None else evaluated_expression
        submitted_value = student_answer.strip()
        if not submitted_value and not task.get("requires_solution") and len(student_solution.strip()) <= 80:
            submitted_value = student_solution.strip()
        if (
            exact_result is not None
            and not task.get("requires_solution")
            and self._answer_matches_value(submitted_value, exact_result)
        ):
            expected_text = self._fraction_text(exact_result)
            explanation = (
                f"Проверка линейного уравнения даёт $x={expected_text}$, поэтому ваш ответ совпадает с решением."
                if solved_linear is not None
                else f"Точное вычисление выражения после подстановки даёт ${expected_text}$, поэтому ваш ответ верен."
            )
            reviewed = {
                "correct": True,
                "assessment": "correct",
                "verdict": "Ответ верный.",
                "errors": [],
                "explanation": explanation,
                "next_step": "Переходите к следующему заданию.",
            }
            assessment = "correct"
        if task.get("requires_solution") and assessment == "correct" and not student_solution.strip():
            assessment = "partial"
            reviewed["assessment"] = "partial"
            reviewed["correct"] = False
            reviewed["verdict"] = "Ответ верный, но требуется обоснование."
            reviewed["errors"] = ["Итоговый ответ указан верно, но обязательное обоснование отсутствует или недостаточно подробно."]
            reviewed["next_step"] = "Добавьте вычисления или объясните, почему выбранный ответ верен."
        if assessment == "correct":
            reviewed["errors"] = []
        reviewed_text = " ".join(str(reviewed.get(key, "")) for key in ("verdict", "errors", "explanation", "next_step"))
        if self._has_false_natural_number_claim(reviewed_text):
            repaired = self._chat_json(
                "Исправь математически противоречивую проверку. Любое положительное целое число является натуральным. Не смешивай натуральность с дополнительными условиями отбора. Сохрани оценку реального ответа, но перепиши verdict, errors, explanation и next_step согласованно. Верни только JSON.",
                {"task": grading_context, "incorrect_review": reviewed},
                0.0,
                fields=self._REVIEW_FIELDS,
            )
            self._normalize_review(repaired)
            if isinstance(repaired, dict) and not self._has_false_natural_number_claim(repaired):
                reviewed = repaired
                assessment = str(reviewed.get("assessment", assessment)).lower()
                if assessment not in {"correct", "partial", "incorrect"}:
                    assessment = "correct" if reviewed.get("correct") is True else "incorrect"
                reviewed["assessment"] = assessment
                reviewed["correct"] = assessment == "correct"

        combined_student_work = "\n".join(part for part in (student_answer, student_solution) if str(part).strip())
        if self._requests_domain_restrictions(str(task.get("statement", ""))) and not self._contains_domain_restrictions(combined_student_work):
            reviewed = {
                "correct": False,
                "assessment": "partial",
                "verdict": "Преобразование выполнено верно, но ответ неполный.",
                "errors": ["В условии требуется указать ОДЗ, но ограничения на переменную в решении не записаны."],
                "explanation": (
                    "При сокращении дроби необходимо сохранить ограничения исходного знаменателя. "
                    "Найдите значения, при которых знаменатель равен нулю, и исключите их из ОДЗ."
                ),
                "next_step": "Допишите ОДЗ исходного выражения рядом с полученным результатом.",
            }
        return reviewed
