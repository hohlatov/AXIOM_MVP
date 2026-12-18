"""
Напоминания о «Пятиминутке» (функция Б): по согласию ученика, в выбранный местный час, в дни занятий из цели,
не чаще раза в день и только если пятиминутка на сегодня ещё не решена.

Канал — почта (SMTP из настроек; без него письма не уходят, но расписание считается). Telegram с прод-сервера
недоступен (проверено 13.10.2026), VK — следующий канал, нужен токен сообщества.

Запуск — отдельным процессом рядом с backend (сервис reminders в docker compose):
    python -m app.reminders            # раз в минуту, бесконечно
    python -m app.reminders --once     # один проход (для проверки)
"""
import argparse
import asyncio
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo

from jose import JWTError, jwt
from sqlalchemy import select

import app.db.session as db_session
from app.api.v1.daily import MODE as DAILY_MODE, streak
from app.core.config import settings
from app.core.email import send_email, send_reminder_email
from app.models.session import LearningSession
from app.models.user import User

logger = logging.getLogger("axiom.reminders")
UNSUB_TTL = timedelta(days=60)

Sender = Callable[[str, str, str, int], Awaitable[bool]]


def unsubscribe_token(user_id: uuid.UUID) -> str:
    exp = datetime.now(timezone.utc) + UNSUB_TTL
    return jwt.encode({"sub": str(user_id), "typ": "unsubscribe", "exp": exp}, settings.jwt_secret,
                      algorithm=settings.jwt_algorithm)


def read_unsubscribe_token(token: str) -> uuid.UUID | None:
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None
    if data.get("typ") != "unsubscribe":
        return None
    try:
        return uuid.UUID(data["sub"])
    except (KeyError, ValueError):
        return None


def _local(now: datetime, tz: str) -> datetime:
    try:
        return now.astimezone(ZoneInfo(tz or "Europe/Moscow"))
    except Exception:
        return now.astimezone(ZoneInfo("Europe/Moscow"))


def is_due(user: User, now: datetime) -> bool:
    """Пора ли напомнить: включено, есть почта, наступил выбранный час, сегодня день занятий, сегодня ещё не писали."""
    if not user.reminders_enabled or not user.email:
        return False
    local = _local(now, user.timezone)
    if local.hour != user.reminder_hour or user.last_reminder_date == local.date():
        return False
    days = [int(d) for d in (user.study_days or "").split(",") if d.strip().isdigit()]
    return not days or local.weekday() in days            # дни не выбраны — каждый день


RECAP_WEEKDAY = 0     # понедельник: итог прошлой недели (app/weekly_recap.py) вместо обычного напоминания


def recap_due(user: User, now: datetime) -> bool:
    """Итог недели — в понедельник в час напоминаний, даже если понедельник не день занятий по цели."""
    if not user.reminders_enabled or not user.email:
        return False
    local = _local(now, user.timezone)
    return local.weekday() == RECAP_WEEKDAY and local.hour == user.reminder_hour and user.last_reminder_date != local.date()


async def run_once(now: datetime | None = None, send: Sender = send_reminder_email, send_recap=send_email) -> int:
    """Один проход: кому пора — пишем. Возвращает число отправленных писем."""
    from app.weekly_recap import collect_recap, render_email   # здесь: weekly_recap сам импортирует этот модуль
    now = now or datetime.now(timezone.utc)
    sent = 0
    async with db_session.AsyncSessionLocal() as db:
        users = (await db.scalars(select(User).where(User.reminders_enabled.is_(True), User.email.is_not(None)))).all()
        for user in users:
            recap = await collect_recap(db, user, now) if recap_due(user, now) else None
            if recap and not recap.empty:      # пустой итог (новичок этой недели) — обычное напоминание ниже
                user.last_reminder_date = _local(now, user.timezone).date()
                base = settings.frontend_url.rstrip("/")
                subject, body = render_email(recap, f"{base}/daily", f"{base}/mistakes",
                                             f"{base}/api/v1/reminders/unsubscribe?token={unsubscribe_token(user.id)}")
                sent += int(await send_recap(user.email, subject, body))
                continue
            if not is_due(user, now):
                continue
            today = _local(now, user.timezone).date()
            done = await db.scalar(select(LearningSession.id).where(
                LearningSession.user_id == user.id, LearningSession.mode == DAILY_MODE,
                LearningSession.status == "completed", LearningSession.plan["date"].astext == today.isoformat()).limit(1))
            user.last_reminder_date = today        # и при решённой пятиминутке: сегодня больше не проверяем
            if done:
                continue
            base = settings.frontend_url.rstrip("/")
            ok = await send(user.email, f"{base}/daily",
                            f"{base}/api/v1/reminders/unsubscribe?token={unsubscribe_token(user.id)}",
                            await streak(db, user, today))
            sent += int(ok)
        await db.commit()
    if sent:
        logger.info("напоминаний отправлено: %d", sent)
    return sent


async def loop() -> None:
    while True:
        try:
            await run_once()
        except Exception:
            logger.exception("проход напоминаний упал — следующий через минуту")
        try:
            from app.digest import run_digest   # сводка сообщений команде — тем же воркером, раз в день
            await run_digest()
        except Exception:
            logger.exception("сводка сообщений упала — повтор через минуту")
        try:
            from app.parent_report import run_parent_reports   # отчёт родителям — по воскресеньям
            await run_parent_reports()
        except Exception:
            logger.exception("отчёты родителям упали — повтор через минуту")
        try:
            from app.teacher_report import run_teacher_reports   # сводка учителям — по понедельникам
            await run_teacher_reports()
        except Exception:
            logger.exception("сводки учителям упали — повтор через минуту")
        try:
            from app.referral_rewards import run_referral_rewards   # награды «Позови друга»
            await run_referral_rewards()
        except Exception:
            logger.exception("награды за друзей упали — повтор через минуту")
        try:
            from app.core.action_log import purge_old_actions   # журнал действий: срок хранения 180 дней
            await purge_old_actions()
        except Exception:
            logger.exception("очистка журнала действий упала — повтор через минуту")
        try:
            from app.core.idempotency import purge_old_keys   # ключи повтора ответов (E3): срок хранения сутки
            await purge_old_keys()
        except Exception:
            logger.exception("очистка ключей повтора упала — повтор через минуту")
        await asyncio.sleep(60)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    if args.once:
        print("отправлено:", asyncio.run(run_once()))
    else:
        asyncio.run(loop())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
