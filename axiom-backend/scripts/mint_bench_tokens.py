"""
Создаёт тестовых пользователей bench_*@bench.local и печатает JSON со списком токенов — для замеров
scripts/bench_api.py на стенде, чья БД недоступна с хоста (например, deploy/share). Запускать ВНУТРИ контейнера backend:

  docker compose exec -T backend python -m scripts.mint_bench_tokens --count 10 > tokens.json
  docker compose exec -T backend python -m scripts.mint_bench_tokens --cleanup

Токены подписаны секретом этого же backend; ничего, кроме пользователей bench_*, скрипт не трогает.
"""
import argparse
import asyncio
import json
import uuid

from sqlalchemy import text

from app.core.security import create_access_token
from app.db.session import AsyncSessionLocal
from app.models.user import User


async def mint(count: int) -> list[str]:
    tag = uuid.uuid4().hex[:6]
    async with AsyncSessionLocal() as db:
        users = [User(email=f"bench_{tag}_{i}@bench.local", password_hash="x", grade=9, parental_consent_given=True)
                 for i in range(count)]
        db.add_all(users)
        await db.commit()
        return [create_access_token(u.id) for u in users]


async def cleanup() -> int:
    async with AsyncSessionLocal() as db:
        result = await db.execute(text("DELETE FROM users WHERE email LIKE 'bench\\_%@bench.local'"))
        await db.commit()
        return result.rowcount


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--cleanup", action="store_true", help="удалить всех bench_*@bench.local (данные каскадно)")
    args = ap.parse_args()
    if args.cleanup:
        print(f"удалено пользователей: {asyncio.run(cleanup())}")
    else:
        print(json.dumps(asyncio.run(mint(args.count))))


if __name__ == "__main__":
    main()
