"""
Импорт банка «Навыков» (docs/architecture/valentina-ui-migration.md, фаза 3) в trainer_tasks, source="skills".

Источник — app/content/skills_bank.json (python -m scripts.export_skills). Импорт идемпотентен, как у банка ОГЭ:
задание находится по external_id, у существующего с другой версией банка обновляется содержимое (id остаётся —
на него ссылаются попытки и ошибки). Каталог (разделы → темы → подтемы → навыки) читается из того же файла
и в БД не копируется: он меняется только вместе с банком.

Задания навыков живут отдельно от тем пути: в пулы занятий не попадают (visible_clause), выдаются экраном «Навыки».
SKILLS_ENABLED=false прячет экран, не удаляя банк.
"""
import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trainer import TrainerTask

ARTIFACT = Path(__file__).resolve().parent / "skills_bank.json"
SOURCE = "skills"


@lru_cache(maxsize=1)
def load_bank() -> dict:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def _task_fields(item: dict, version: str) -> dict:
    return dict(
        subject="math", topic=item["topic"], difficulty=item["difficulty"], question=item["question"], options=None,
        correct_answer=item["answer"], explanation=item["solution"], source=SOURCE, external_id=item["external_id"],
        kb_version=version, notation="latex", subtopic_id=item["subtopic_id"], subtopic_title=item["subtopic"],
        skill_id=item["skill_id"], skill_title=item["skill"], answer_type=item["answer_type"],
        requires_solution=item["requires_solution"], workspace_type=item["workspace_type"], auto_check=item["auto_check"],
        visual=item["graph_spec"], oge_number=item["oge_number"], error_hints=item["error_hints"] or None,
    )


async def import_skills(db: AsyncSession) -> dict[str, int]:
    bank = load_bank()
    version = bank["bank_version"]
    existing = {
        t.external_id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.source == SOURCE))).all()
    }
    added = updated = 0
    for item in bank["tasks"]:
        fields = _task_fields(item, version)
        row = existing.get(item["external_id"])
        if row is None:
            db.add(TrainerTask(**fields))
            added += 1
        elif row.kb_version != version:
            for k, v in fields.items():
                setattr(row, k, v)
            updated += 1
    await db.commit()
    return {"added": added, "updated": updated, "unchanged": len(bank["tasks"]) - added - updated}
