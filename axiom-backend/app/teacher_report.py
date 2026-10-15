"""
Сводка учителю раз в неделю (docs/product/growth-features.md, A3): понедельник после 08:00 по Москве, по каждому его
классу с учениками — кто занимался за неделю, кто нет (по именам для учителя, без почт), три самых слабых номера
ОГЭ класса и как сделаны задания на дом. Учитель видит то же, что в кабинете, — письмо лишь приносит это к нему.

Отправка — раз в неделю на учителя (ключ в Redis по номеру недели). Запускает воркер напоминаний (app/reminders.py).
"""
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

import app.db.session as db_session
from app.api.v1.classes import build_detail
from app.core.config import settings
from app.core.email import send_email
from app.core.redis import get_redis
from app.models.classroom import ClassMember, Classroom
from app.models.user import User

logger = logging.getLogger("axiom.teacher_report")
MOSCOW = ZoneInfo("Europe/Moscow")
REPORT_WEEKDAY, REPORT_HOUR = 0, 8      # понедельник, 08:00 МСК
KEY = "teacher-report:{user_id}"


def render_class(detail, now: datetime) -> list[str]:
    week_ago = now - timedelta(days=7)
    active = [s.name for s in detail.students if s.last_active and s.last_active >= week_ago]
    idle = [s.name for s in detail.students if not (s.last_active and s.last_active >= week_ago)]
    weak = sorted(((v, int(n)) for n, v in detail.average.items() if v is not None))[:3]
    lines = [f"Класс «{detail.name}»: учеников {len(detail.students)}, занимались на неделе — {len(active)}."]
    if idle:
        lines.append("Не занимались: " + ", ".join(idle[:15]) + (" и другие" if len(idle) > 15 else "") + ".")
    if weak:
        lines.append("Слабее всего по классу: " + ", ".join(f"№{n} ({round(v * 100)} % верных)" for v, n in weak) + ".")
    for a in detail.assignments[:3]:
        done = sum(1 for s in detail.students if s.assignments.get(str(a.id)) is not None)
        due = f", срок {a.due_date.strftime('%d.%m')}" if a.due_date else ""
        lines.append(f"Задание «{a.title}»{due}: сделали {done} из {len(detail.students)}.")
    return lines


async def run_teacher_reports(now: datetime | None = None, send=None) -> int:
    send = send or send_email
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(MOSCOW)
    if local.weekday() != REPORT_WEEKDAY or local.hour < REPORT_HOUR:
        return 0
    week = f"{local.isocalendar().year}-{local.isocalendar().week}"
    redis = get_redis()
    sent = 0
    async with db_session.AsyncSessionLocal() as db:
        owners = (await db.execute(
            select(User).join(Classroom, Classroom.owner_id == User.id)
            .join(ClassMember, ClassMember.class_id == Classroom.id)
            .where(User.email.is_not(None), User.blocked_at.is_(None)).distinct())).scalars().all()
        for owner in owners:
            key = KEY.format(user_id=owner.id)
            if await redis.get(key) == week:
                continue
            await redis.set(key, week, ex=10 * 24 * 3600)   # и при сбое письма: повтор — через неделю
            classes = (await db.scalars(select(Classroom).where(Classroom.owner_id == owner.id).order_by(Classroom.name))).all()
            blocks = []
            for c in classes:
                detail = await build_detail(db, c)
                if detail.students:
                    blocks.append("\n".join(render_class(detail, now)))
            if not blocks:
                continue
            body = ("Здравствуйте!\n\nСводка по вашим классам за неделю.\n\n" + "\n\n".join(blocks) +
                    f"\n\nПодробнее — тепловая карта и задания: {settings.frontend_url.rstrip('/')}/teacher\n\nAXIOM")
            sent += int(await send(owner.email, "AXIOM: сводка по классам за неделю", body))
    if sent:
        logger.info("сводок учителям отправлено: %d", sent)
    return sent
