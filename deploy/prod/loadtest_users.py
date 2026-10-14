"""Тестовые ученики для нагрузочного теста (deploy/prod/loadtest.py). Запуск в контейнере backend:

    docker compose exec -T backend python - create 100 < loadtest_users.py   > tokens.json
    docker compose exec -T backend python - delete     < loadtest_users.py

Почты loadtest-N@example.com: в метрики пилота не попадают (METRICS_EXCLUDE_EMAIL_SUFFIX). Токены выдаются напрямую,
мимо /auth/login: тест меряет учебные страницы, а лимит входа по IP (весь тест идёт с одного адреса) — не предмет.
delete удаляет учеников со всеми данными (каскад) и их события аналитики.
"""
import asyncio
import json
import sys

from sqlalchemy import delete, select

from app.core.security import create_access_token
from app.db.session import AsyncSessionLocal
from app.models.analytics import AnalyticsEvent
from app.models.user import User

PREFIX = "loadtest-"
DOMAIN = "@example.com"


async def create(n: int) -> None:
    tokens = []
    async with AsyncSessionLocal() as db:
        for i in range(n):
            email = f"{PREFIX}{i}{DOMAIN}"
            user = await db.scalar(select(User).where(User.email == email))
            if not user:
                user = User(email=email, grade=9, parental_consent_given=True)
                db.add(user)
                await db.flush()
            tokens.append(create_access_token(user.id, user.token_version or 0))
        await db.commit()
    print(json.dumps(tokens))


async def remove() -> None:
    async with AsyncSessionLocal() as db:
        ids = (await db.scalars(select(User.id).where(User.email.like(f"{PREFIX}%{DOMAIN}")))).all()
        if ids:
            await db.execute(delete(AnalyticsEvent).where(AnalyticsEvent.user_id.in_(ids)))
            await db.execute(delete(User).where(User.id.in_(ids)))
        await db.commit()
    print(f"удалено тестовых учеников: {len(ids)}", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1] == "create":
        asyncio.run(create(int(sys.argv[2])))
    else:
        asyncio.run(remove())
