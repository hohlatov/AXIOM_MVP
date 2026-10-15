"""
Обзор админки (docs/architecture/admin-panel.md §6.1, §6.9): главное на одном экране, блоки — по правам сотрудника.

- Ученики (metrics.read): всего, новых за сутки и неделю, занимались за неделю — без сотрудников и тестовых аккаунтов.
- Сообщения (feedback.read): новые — по заданиям, об ассистенте, общие.
- ИИ (ai.settings): вызовы модели сегодня по видам и общий лимит.
- Система (system.read): база и Redis, последний бэкап и последняя самопроверка — их пишет на сервере selfcheck.sh
  в каталог бэкапов, он подключён к backend только для чтения (BACKUPS_DIR); версия выкладки.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.metrics import is_excluded
from app.core import ai_budget
from app.core.admin import Staff, current_staff
from app.core.config import settings
from app.core.redis import get_redis
from app.core.staff import staff_ids
from app.db.session import get_db
from app.models.feedback import Feedback
from app.models.trainer import TaskAttempt
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["admin"])

AI_CATEGORIES = ("ai_wrong", "ai_unclear")


async def _students(db: AsyncSession, now: datetime) -> dict:
    staff = await staff_ids(db)
    users = [(uid, created) for uid, email, created in (await db.execute(select(User.id, User.email, User.created_at))).all()
             if uid not in staff and not is_excluded(email)]
    ids = {uid for uid, _ in users}
    active = set((await db.scalars(select(TaskAttempt.user_id).where(
        TaskAttempt.created_at >= now - timedelta(days=7)).distinct())).all()) & ids
    parents = set((await db.scalars(select(User.id).where(User.parent_confirmed_at.is_not(None)))).all()) & ids
    referred = set((await db.scalars(select(User.id).where(User.referred_by.is_not(None)))).all()) & ids
    return {"total": len(users), "new_24h": sum(1 for _, c in users if c >= now - timedelta(days=1)),
            "new_7d": sum(1 for _, c in users if c >= now - timedelta(days=7)), "active_7d": len(active),
            "parents_confirmed": len(parents), "referred": len(referred)}


async def _feedback(db: AsyncSession) -> dict:
    rows = (await db.execute(select(Feedback.task_id.is_not(None), Feedback.category, func.count())
                             .where(Feedback.status == "new").group_by(Feedback.task_id.is_not(None), Feedback.category))).all()
    out = {"tasks": 0, "ai": 0, "general": 0}
    for has_task, category, n in rows:
        key = "ai" if category in AI_CATEGORIES else "tasks" if has_task else "general"
        out[key] += n
    return out


async def _system(db: AsyncSession, now: datetime) -> dict:
    async def ping_db():
        await db.execute(text("select 1"))

    checks = {}
    for name, check in (("db", ping_db), ("redis", lambda: get_redis().ping())):
        try:
            await asyncio.wait_for(check(), 2)
            checks[name] = "ok"
        except Exception:
            checks[name] = "fail"
    backups = Path(settings.backups_dir)
    latest = max(backups.glob("axiom-*.sql.gz"), key=lambda p: p.stat().st_mtime, default=None) if backups.is_dir() else None
    backup = None
    if latest:
        age = now - datetime.fromtimestamp(latest.stat().st_mtime, timezone.utc)
        backup = {"file": latest.name, "size_kb": latest.stat().st_size // 1024, "age_hours": round(age.total_seconds() / 3600, 1)}
    selfcheck = None
    status_file = backups / "selfcheck.json"
    if status_file.is_file():
        try:
            selfcheck = json.loads(status_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            selfcheck = None
    return {"checks": checks, "backup": backup, "selfcheck": selfcheck, "version": settings.app_version or None}


@router.get("/overview")
async def overview(staff: Staff = Depends(current_staff), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    out: dict = {"role": staff.role}
    if staff.can("metrics.read"):
        out["students"] = await _students(db, now)
    if staff.can("feedback.read"):
        out["feedback_new"] = await _feedback(db)
    if staff.can("ai.settings"):
        today = (await ai_budget.usage(1))[0]
        out["ai_today"] = {**today, "limit": settings.ai_daily_limit_global}
    if staff.can("system.read"):
        out["system"] = await _system(db, now)
    return out
