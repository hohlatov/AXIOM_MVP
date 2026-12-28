"""
Импорт банка вариантов ОГЭ (часть 1, №1–19) в trainer_tasks и oge_contexts
(docs/architecture/valentina-ui-migration.md, фаза 1).

Источник — app/content/oge_bank.json (python -m scripts.export_oge). Импорт идемпотентен, как у базы знаний:
задание находится по external_id, новое добавляется, у существующего с другой версией банка обновляется содержимое
(id остаётся — на него ссылаются попытки и ошибки). Пропавшие из файла задания не удаляются, а снимаются с выдачи:
пропадает задание, когда Валентина правит в нём условие или ответ (новое id — новая версия; 22.11.2026 так пришли
исправленные ответы №17), и старая версия с ошибкой не должна оставаться у учеников. Задания с пометкой hidden
(нерешаемые по тексту) снимаются с выдачи, когда приходят впервые или с новой версией банка: импорт идёт при каждом
запуске сервера и не должен отменять «Вернуть» из админки.

Задания ОГЭ (source="oge") живут отдельно от тем пути: в пулы занятий и практики они не попадают (visible_clause),
а выдаются только экранами «Варианты ОГЭ». OGE_TASKS_ENABLED=false прячет эти экраны, не удаляя банк.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trainer import OgeContext, TrainerTask

ARTIFACT = Path(__file__).resolve().parent / "oge_bank.json"
SOURCE = "oge"
RETIRED = "Нет в текущем банке Валентины: заменено исправленной версией"


def load_bank() -> dict:
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def _task_fields(item: dict, version: str) -> dict:
    return dict(
        subject="math", topic=item["topic"], difficulty=item["difficulty"], question=item["question"],
        options=item["options"], correct_answer=item["answer"], explanation=item["solution"] or "",
        source=SOURCE, external_id=item["external_id"], kb_version=version, notation="latex",
        oge_number=item["oge_number"], subtopic_title=item["subtopic"], visual=item["visual"],
        context_key=item["context_key"], grading=item.get("grading"),
    )


async def import_oge(db: AsyncSession) -> dict[str, int]:
    bank = load_bank()
    version = bank["bank_version"]

    contexts = {c.key: c for c in (await db.scalars(select(OgeContext))).all()}
    for c in bank["contexts"]:
        fields = dict(topic=c["topic"], subtopic=c["subtopic"], text=c["text"], images=c["images"] or None,
                      table=c["table"], complete=c["complete"], bank_version=version)
        row = contexts.get(c["key"])
        if row is None:
            db.add(OgeContext(key=c["key"], **fields))
        elif row.bank_version != version:
            for k, v in fields.items():
                setattr(row, k, v)
    await db.flush()  # контексты должны существовать раньше заданий, которые на них ссылаются

    existing = {
        t.external_id: t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.source == SOURCE))).all()
    }
    added = updated = 0
    for item in bank["tasks"]:
        fields = _task_fields(item, version)
        row = existing.get(item["external_id"])
        changed = row is None or row.kb_version != version
        if row is None:
            row = TrainerTask(**fields)
            db.add(row)
            added += 1
        elif changed:
            for k, v in fields.items():
                setattr(row, k, v)
            updated += 1
        if changed and item.get("hidden") and row.disabled_at is None:
            # нерешаемое задание (export_oge.broken_reason): снимаем с выдачи, как кнопкой в админке; вернуть — там же
            row.disabled_at, row.disabled_reason = datetime.now(timezone.utc), item["hidden"]
    in_file = {item["external_id"] for item in bank["tasks"]}
    retired = 0
    for external_id, row in existing.items():
        if external_id not in in_file and row.disabled_at is None:
            row.disabled_at, row.disabled_reason = datetime.now(timezone.utc), RETIRED
            retired += 1
    await db.commit()
    return {"added": added, "updated": updated, "unchanged": len(bank["tasks"]) - added - updated, "retired": retired}
