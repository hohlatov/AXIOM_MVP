"""
Экспорт «Навыков» из базы знаний Валентины (docs/architecture/valentina-ui-migration.md, фаза 3):
каталог (раздел → тема → подтема → навыки, номер ОГЭ, тип рабочей области) и банк заданий навыков
→ app/content/skills_bank.json. Backend не читает файлы соседнего сервиса — только этот артефакт.

Отбор и дообработка заданий — её же кодом (axiom-ai/backend/app/skills.py, SkillsService): те же фильтры качества,
нормализация формул и графиков, требование письменного решения, номер ОГЭ и рабочая область, что и в её
/api/skills/generate. Её модуль грузится с заглушками вместо RAG и адаптера LLM: для отбора они не нужны,
а numpy в окружении backend нет.

Запуск (из axiom-backend):  python -m scripts.export_skills [--kb ../axiom-ai/backend/data/kb]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.answer_check import task_answer_matches  # noqa: E402  (без зависимостей: re, fractions)

AUTO_TYPES = ("number", "number_set", "interval", "point", "point_set")
AI_APP = ROOT.parent / "axiom-ai" / "backend" / "app"
OUT = ROOT / "app" / "content" / "skills_bank.json"
PACKAGE = "_valentina_app"


def load_skills_module(app_dir: Path = AI_APP):
    """Модуль skills.py её сервиса как пакет _valentina_app (имя app занято нашим backend)."""
    if f"{PACKAGE}.skills" in sys.modules:
        return sys.modules[f"{PACKAGE}.skills"]
    pkg = types.ModuleType(PACKAGE)
    pkg.__path__ = [str(app_dir)]
    sys.modules[PACKAGE] = pkg
    llm = types.ModuleType(f"{PACKAGE}.llm")
    llm.has_key = lambda: False
    llm.complete = lambda **kw: (_ for _ in ()).throw(RuntimeError("LLM при экспорте не вызывается"))
    rag = types.ModuleType(f"{PACKAGE}.pedagogy_rag")

    class PedagogyRAG:  # noqa: D401 — заглушка: при экспорте RAG не используется
        def __init__(self, *a, **kw):
            pass

    rag.PedagogyRAG = PedagogyRAG
    sys.modules[f"{PACKAGE}.llm"], sys.modules[f"{PACKAGE}.pedagogy_rag"] = llm, rag
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.skills", app_dir / "skills.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _hints(item: dict, titles: dict[str, str]) -> list[dict]:
    out = []
    for d in (item.get("diagnostic") or {}).get("distractors") or []:
        if d.get("answer") and d.get("error_code"):
            out.append({"answer": str(d["answer"]), "error_code": d["error_code"],
                        "title": titles.get(d["error_code"], ""), "hint": d.get("hint", "")})
    return out


def keyboard_form(answer: str) -> str:
    """Эталон так, как ученик набрал бы его на клавиатуре: без $, дроби через «/», смешанное число через пробел."""
    s = answer.replace("$", "")
    s = re.sub(r"(\d)\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1 \2/\3", s)
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    for latex, plain in ((r"\infty", "∞"), (r"\left", ""), (r"\right", ""), (r"\,", ""), (r"\;", " "), (r"\ ", " "),
                         (r"\cup", "∪"), (r"\le", "≤"), (r"\ge", "≥"), ("{,}", ","), ("{", ""), ("}", "")):
        s = s.replace(latex, plain)
    return re.sub(r"\s+", " ", s).strip()


def auto_checkable(item: dict) -> bool:
    """Проверяем ответ сами (бесплатно и мгновенно), только если это надёжно: краткий ответ без письменного решения,
    эталон в клавиатурной записи принимается, и ни один типовой неверный ответ из базы знаний не засчитывается
    (у заданий «расположите по порядку» или «сократите дробь» наша проверка сравнивает значения, а не порядок
    и форму). Остальное проверяет модель Валентины."""
    if item["answer_type"] not in AUTO_TYPES or item["requires_solution"] or item["workspace_type"] != "short":
        return False
    if not task_answer_matches(keyboard_form(item["answer"]), item["answer"]):
        return False
    return not any(task_answer_matches(h["answer"], item["answer"]) for h in item["error_hints"])


def build(kb_dir: Path, app_dir: Path = AI_APP) -> dict:
    skills = load_skills_module(app_dir)
    S = skills.SkillsService
    svc = S(kb_dir)
    catalogue = svc.catalogue()

    tasks: list[dict] = []
    seen_ids: set[str] = set()
    for topic in svc._topics:
        for sub in topic["subtopics"]:
            sid = sub["subtopic_id"]
            skill_titles = {k["skill_id"]: k["title"] for k in sub["skills"]}
            error_titles = {e["error_code"]: e.get("description", "") for e in sub.get("common_errors", [])}
            seen_statements: set[str] = set()
            for key, kind in (("assessment_pool", "task"), ("examples", "example")):
                for raw in sub.get(key) or []:
                    task = S._normalize_generated_result(raw)
                    status = str(task.get("status") or sub.get("content_status") or "")
                    skill_id = task.get("skill_id")
                    # Те же условия, что в её _select_bank_task: не заглушка, навык из подтемы, полные поля, без
                    # известных дефектов условия или эталона.
                    if status == "placeholder" or skill_id not in skill_titles:
                        continue
                    if not S._valid_generated_task(task) or S._task_quality_issue(task):
                        continue
                    statement = S._normalize_math_text(task["statement"])
                    if statement.strip() in seen_statements:   # пример и проверочное задание иногда совпадают
                        continue
                    seen_statements.add(statement.strip())
                    graph_spec = None if sid.startswith("20.") else S._normalize_graph_spec(task.get("graph_spec"), statement)
                    ext = f"skill:{task.get('id') or hashlib.sha1(statement.encode()).hexdigest()[:10]}"
                    if ext in seen_ids:
                        ext = f"{ext}:{sid}:{hashlib.sha1(statement.encode()).hexdigest()[:6]}"
                    seen_ids.add(ext)
                    tasks.append({
                        "external_id": ext,
                        "kind": kind,
                        "section_id": str(topic["section_id"]),
                        "topic_id": topic["topic_id"],
                        "topic": topic["topic"],
                        "subtopic_id": sid,
                        "subtopic": sub["title"],
                        "skill_id": skill_id,
                        "skill": skill_titles[skill_id],
                        "difficulty": max(1, min(3, int(task.get("difficulty") or 1))),
                        "question": statement,
                        "answer": str(task["answer"]),
                        "solution": str(task.get("solution") or ""),
                        "answer_type": str(task["answer_type"]),
                        "requires_solution": bool(S._requires_written_solution(statement, task.get("requires_solution"))),
                        "graph_spec": graph_spec or None,
                        "workspace_type": S._workspace_type(sid, graph_spec, statement),
                        "oge_number": S._oge_task_number(sid),
                        "error_hints": _hints(task, error_titles),
                    })
                    tasks[-1]["auto_check"] = auto_checkable(tasks[-1])
    tasks.sort(key=lambda t: t["external_id"])
    payload = {"catalogue": catalogue, "tasks": tasks}
    version = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    return {"bank_version": version, **payload}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", type=Path, default=ROOT.parent / "axiom-ai" / "backend" / "data" / "kb")
    args = ap.parse_args()
    data = build(args.kb)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    subs = sum(len(t["subtopics"]) for s in data["catalogue"]["sections"] for t in s["topics"])
    print(f"bank_version={data['bank_version']}: {len(data['catalogue']['sections'])} разделов, {subs} подтем, "
          f"{len(data['tasks'])} заданий -> {OUT.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
