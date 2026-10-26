"""Импорт заданий KB в trainer_tasks и флаг KB_TASKS_ENABLED (docs/architecture/ai-integration.md, фаза 2)."""
import pytest
import pytest_asyncio
from tests.conftest import user_tables
from sqlalchemy import delete, func, select, text

from app.api.v1.lessons import pick_task
from app.content.kb_import import SOURCE, import_kb, load_items
import app.db.session as db_session
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.trainer import TrainerTask
from app.models.user import User


@pytest_asyncio.fixture
async def kb_clean():
    """trainer_tasks между тестами не чистится (это контент) — убираем за собой импортированное.
    На задания ссылаются попытки и ошибки, поэтому в конце сначала данные учеников (как в test_learning);
    в начале — только задания KB: пользователь теста к этому моменту уже создан."""
    async with AsyncSessionLocal() as db:
        await db.execute(delete(TrainerTask).where(TrainerTask.source == SOURCE))
        await db.commit()
    yield
    async with db_session.engine.begin() as conn:
        tables = user_tables()  # без контента: oge_contexts по CASCADE стёр бы и задания
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await conn.execute(delete(TrainerTask).where(TrainerTask.source == SOURCE))


async def _count_kb(db) -> int:
    return await db.scalar(select(func.count()).select_from(TrainerTask).where(TrainerTask.source == SOURCE))


async def test_import_is_idempotent(kb_clean):
    _, items = load_items()
    async with AsyncSessionLocal() as db:
        first = await import_kb(db)
        second = await import_kb(db)
        assert first == {"added": len(items), "updated": 0, "unchanged": 0}
        assert second == {"added": 0, "updated": 0, "unchanged": len(items)}
        assert await _count_kb(db) == len(items) == 182


async def test_imported_fields(kb_clean):
    async with AsyncSessionLocal() as db:
        await import_kb(db)
        task = (await db.scalars(select(TrainerTask).where(TrainerTask.external_id == "A-3.1.1-01"))).one()
    assert task.subject == "math" and task.topic == "Уравнения" and task.source == SOURCE
    assert task.notation == "latex" and task.subtopic_id == "3.1.1" and task.skill_id == "3.1.1.s1"
    assert task.error_hints and {"answer", "error_code", "hint"} <= task.error_hints[0].keys()


async def test_content_change_updates_in_place_keeping_id(kb_clean):
    async with AsyncSessionLocal() as db:
        await import_kb(db)
        task = (await db.scalars(select(TrainerTask).where(TrainerTask.external_id == "A-3.1.1-01"))).one()
        original_id, original_question = task.id, task.question
        task.kb_version, task.question = "old", "устаревшая формулировка"
        await db.commit()

        stats = await import_kb(db)
        await db.refresh(task)
    assert stats["updated"] == 1 and stats["added"] == 0
    assert task.id == original_id and task.question == original_question


async def test_flag_hides_kb_tasks_from_selection(client, auth_headers, kb_clean, monkeypatch):
    _, email = auth_headers
    async with AsyncSessionLocal() as db:
        await import_kb(db)
        user = (await db.scalars(select(User).where(User.email == email))).one()

        monkeypatch.setattr(settings, "kb_tasks_enabled", True)
        shown = await pick_task(db, user, "math", "Проценты", 1, set())
        assert shown is not None and shown.source == SOURCE

        monkeypatch.setattr(settings, "kb_tasks_enabled", False)
        assert await pick_task(db, user, "math", "Проценты", 1, set()) is None


async def test_flag_off_trainer_never_serves_kb_topics(client, auth_headers, kb_clean, monkeypatch):
    headers, _ = auth_headers
    async with AsyncSessionLocal() as db:
        await import_kb(db)
    monkeypatch.setattr(settings, "kb_tasks_enabled", False)
    for _ in range(15):
        resp = await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=headers)
        assert resp.status_code == 200 and resp.json()["topic"] == "Тест"
