"""
Импорт заданий базы знаний Валентины в trainer_tasks (docs/architecture/ai-integration.md, фаза 2).

Источник — app/content/kb_tasks.json (python -m scripts.export_kb). Импорт идемпотентен: задание
находится по external_id, новое добавляется, у существующего с другой kb_version обновляется
содержимое (id остаётся — на него ссылаются попытки и ошибки). Пропавшие из файла задания не
удаляются: у них могут быть попытки учеников. Примеры (kind="example") пока не импортируются.

KB_TASKS_ENABLED=false скрывает такие задания из выдачи (visible_clause), не удаляя их из БД.
"""
import json
from pathlib import Path

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.trainer import TrainerTask

ARTIFACT = Path(__file__).resolve().parent / "kb_tasks.json"
SOURCE = "kb"


def visible_clause():
    """Условие для выдачи заданий в занятиях и практике: задания KB видны, только если включён KB_TASKS_ENABLED;
    задания вариантов ОГЭ (source="oge") и банка навыков (source="skills") сюда не попадают никогда — у них свои экраны
    и свой порядок выдачи."""
    not_oge = and_(TrainerTask.source.not_in(("oge", "skills")), TrainerTask.disabled_at.is_(None))   # снятые — нигде
    return not_oge if settings.kb_tasks_enabled else and_(not_oge, TrainerTask.source != SOURCE)


def load_items() -> tuple[str, list[dict]]:
    data = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    return data["kb_version"], [i for i in data["items"] if i["kind"] == "task"]


def _fields(item: dict, kb_version: str) -> dict:
    return dict(
        subject="math", topic=item["topic"], difficulty=item["difficulty"], question=item["question"],
        options=None, correct_answer=item["correct_answer"], explanation=item["explanation"],
        source=SOURCE, external_id=item["external_id"], subtopic_id=item["subtopic_id"],
        skill_id=item["skill_id"], kb_version=kb_version, error_hints=item["error_hints"] or None,
        notation="latex",
    )


async def import_kb(db: AsyncSession) -> dict[str, int]:
    kb_version, items = load_items()
    existing = {
        t.external_id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.external_id.is_not(None)))).all()
    }
    added = updated = 0
    for item in items:
        fields = _fields(item, kb_version)
        row = existing.get(item["external_id"])
        if row is None:
            db.add(TrainerTask(**fields))
            added += 1
        elif row.kb_version != kb_version:
            for key, value in fields.items():
                setattr(row, key, value)
            updated += 1
    await db.commit()
    return {"added": added, "updated": updated, "unchanged": len(items) - added - updated}
