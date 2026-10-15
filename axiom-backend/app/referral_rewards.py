"""
Награды «Позови друга» (docs/product/growth-features.md, A4): когда приглашённый решил 10 заданий, оба получают на неделю
+5 проверок решений части 2 моделью и +10 подсказок (app/core/ai_budget.py, временная добавка к дневному лимиту).
Награда — за активность друга, а не за регистрацию: фейковые аккаунты ничего не дают. Пригласившему — не больше
MONTHLY_CAP наград за 30 дней. Запускает воркер напоминаний раз в минуту.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

import app.db.session as db_session
from app.core import ai_budget
from app.models.trainer import TaskAttempt
from app.models.user import User

logger = logging.getLogger("axiom.referrals")
FRIEND_MIN_ANSWERS = 10
MONTHLY_CAP = 10
REWARD = {"oge_grade": 5, "hint": 10}


async def run_referral_rewards(now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    rewarded = 0
    async with db_session.AsyncSessionLocal() as db:
        pending = (await db.scalars(select(User).where(User.referred_by.is_not(None), User.referral_rewarded_at.is_(None),
                                                       User.blocked_at.is_(None)))).all()
        for friend in pending:
            answers = await db.scalar(select(func.count()).select_from(TaskAttempt).where(TaskAttempt.user_id == friend.id))
            if (answers or 0) < FRIEND_MIN_ANSWERS:
                continue
            friend.referral_rewarded_at = now
            await ai_budget.grant_bonus(friend.id, REWARD)
            recent = await db.scalar(select(func.count()).select_from(User).where(
                User.referred_by == friend.referred_by, User.referral_rewarded_at >= now - timedelta(days=30)))
            if (recent or 0) <= MONTHLY_CAP:         # запрос уже видит текущего друга (autoflush) — он в счёте
                await ai_budget.grant_bonus(friend.referred_by, REWARD)
            rewarded += 1
        await db.commit()
    if rewarded:
        logger.info("наград за друзей: %d", rewarded)
    return rewarded
