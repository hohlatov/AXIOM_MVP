"""
Ежедневная сводка сообщений для команды (docs/architecture/admin-panel.md §6.3): раз в день в DIGEST_HOUR по Москве,
если есть новые сообщения учеников, — письмо владельцу и команде со ссылкой на /admin/feedback. Чтобы не заходить
проверять каждый день. Без текста сообщений: письмо — только счёт и ссылка (в сообщениях бывают ответы учеников).

Запускается из воркера напоминаний (app/reminders.py) раз в минуту; повтор в тот же день не уходит (ключ в Redis).
"""
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.api.v1.overview import AI_CATEGORIES
from app.core.config import settings
from app.core.email import send_email
from app.core.redis import get_redis
from app.core.staff import OWNER, TEAM, admin_emails
from app.db.session import AsyncSessionLocal
from app.models.feedback import Feedback
from app.models.staff import StaffRole
from app.models.user import User

logger = logging.getLogger("axiom.digest")
MOSCOW = ZoneInfo("Europe/Moscow")
DIGEST_HOUR = 9
SENT_KEY = "digest:last_day"


async def recipients(db) -> list[str]:
    rows = (await db.scalars(select(User.email).join(StaffRole, StaffRole.user_id == User.id)
                             .where(StaffRole.role.in_((OWNER, TEAM)), User.email.is_not(None)))).all()
    return sorted(set(rows) | admin_emails())


async def run_digest(now: datetime | None = None, send=send_email) -> int:
    """Отправленных писем; 0 — не время, уже отправлено сегодня или новых сообщений нет."""
    local = (now or datetime.now(timezone.utc)).astimezone(MOSCOW)
    if local.hour < DIGEST_HOUR:
        return 0
    redis = get_redis()
    day = local.date().isoformat()
    if await redis.get(SENT_KEY) == day:
        return 0
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(Feedback.task_id.is_not(None), Feedback.category, func.count())
                                 .where(Feedback.status == "new")
                                 .group_by(Feedback.task_id.is_not(None), Feedback.category))).all()
        counts = {"tasks": 0, "ai": 0, "general": 0}
        for has_task, category, n in rows:
            counts["ai" if category in AI_CATEGORIES else "tasks" if has_task else "general"] += n
        to = await recipients(db)
    await redis.set(SENT_KEY, day, ex=3 * 24 * 3600)   # день отмечен и без писем: проверка — раз в сутки
    total = sum(counts.values())
    if not total or not to:
        return 0
    body = (f"Новых сообщений учеников: {total}\n"
            f"- ошибки в заданиях: {counts['tasks']}\n- ответы ассистента: {counts['ai']}\n- общие отзывы: {counts['general']}\n\n"
            f"Разобрать: {settings.frontend_url}/admin/feedback\n")
    sent = 0
    for email in to:
        if await send(email, f"AXIOM · сообщения учеников: {total}", body):
            sent += 1
    logger.info("сводка сообщений: %s новых, писем %s", total, sent)
    return sent
