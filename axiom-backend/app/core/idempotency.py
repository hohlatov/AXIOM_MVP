"""Повтор записи по ключу (гипотеза E3, docs/qa/e3-answers-bad-network.md).

Браузер шлёт заголовок Idempotency-Key — свой для каждого ответа ученика и тот же при повторной отправке этого ответа
(в том числе после перезагрузки страницы). Роут в начале своей транзакции вызывает claim():
  - ключ новый — строка ключа вставлена, роут работает как обычно и перед commit сохраняет ответ через remember();
  - ключ уже есть — claim() возвращает сохранённый ответ, роут отдаёт его и ничего не записывает;
  - первый запрос с этим ключом ещё в работе — вставка ждёт конца его транзакции (уникальный индекс Postgres), затем
    получает его ответ; если та транзакция откатилась (например, 422), ключ свободен и вставка проходит.
Без заголовка всё как раньше — старые вкладки работают.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Header, HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as db_session
from app.models.idempotency import IdempotencyKey

RETENTION = timedelta(hours=24)


def idempotency_key(idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")) -> uuid.UUID | None:
    """Зависимость роута: ключ из заголовка (UUID) или None."""
    if idempotency_key is None:
        return None
    try:
        return uuid.UUID(idempotency_key)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Idempotency-Key должен быть UUID")


async def claim(db: AsyncSession, user_id: uuid.UUID, key: uuid.UUID, scope: str) -> dict | None:
    """Занять ключ. None — ключ новый, выполняй запрос; dict — сохранённый ответ на этот же запрос."""
    inserted = await db.scalar(
        insert(IdempotencyKey).values(id=uuid.uuid4(), user_id=user_id, key=key, scope=scope)
        .on_conflict_do_nothing(constraint="uq_idempotency_keys_user_key").returning(IdempotencyKey.id))
    if inserted is not None:
        return None
    row = (await db.execute(select(IdempotencyKey.scope, IdempotencyKey.response).where(
        IdempotencyKey.user_id == user_id, IdempotencyKey.key == key))).one()
    if row.scope != scope or row.response is None:   # ключ от другого запроса — клиент ошибся, не подменяем ответ
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Этот ключ уже использован другим запросом")
    return row.response


async def remember(db: AsyncSession, user_id: uuid.UUID, key: uuid.UUID, response: dict) -> None:
    """Сохранить готовый ответ при ключе — в той же транзакции, что и сама запись."""
    await db.execute(update(IdempotencyKey).where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key)
                     .values(response=response))


async def purge_old_keys(now: datetime | None = None) -> int:
    """Ключи старше суток — удаляем (воркер app.reminders раз в минуту, по индексу created_at)."""
    cutoff = (now or datetime.now(timezone.utc)) - RETENTION
    async with db_session.AsyncSessionLocal() as db:
        result = await db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff))
        await db.commit()
    return result.rowcount or 0
