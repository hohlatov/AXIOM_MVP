"""Журнал действий пользователей (docs/security/user-action-log.md).

Каждый запрос вошедшего пользователя, который что-то меняет (POST/PUT/PATCH/DELETE к /api/v1), — одна строка в
user_actions: кто, когда, какой адрес (шаблон маршрута), с каким результатом и за сколько. Пишет сервер, поэтому
журнал не зависит от того, отправил ли фронтенд событие. Тело запроса не пишем: ответы, вопросы ассистенту и
решения лежат в своих таблицах, дублировать персональные данные незачем. Токены из пути тоже не пишем.

Кто пользователь, знает только проверка авторизации: get_current_user кладёт его id в request.state, и в журнал
попадает лишь то, что эту проверку прошло. Запись журнала не должна ломать сам запрос — ошибки только в лог.
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import delete

import app.db.session as db_session
from app.core.config import settings
from app.models.analytics import UserAction

logger = logging.getLogger("axiom.action_log")

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# /events — сама аналитика (у неё своя таблица); /auth/refresh — служебное продление сессии, не действие человека;
# delete-account — после него пользователя нет, а запись о нём каскадом удалилась бы вместе с аккаунтом
SKIP_ROUTES = {"/api/v1/events", "/api/v1/auth/refresh", "/api/v1/auth/delete-account"}


def remember_user(request: Request, user) -> None:
    """Вызывается из проверки авторизации: этот запрос сделал этот пользователь. Группа эксперимента — для
    app/core/experiment.py (что скрыть от контрольной группы)."""
    request.state.action_user_id = user.id
    request.state.experiment_group = user.experiment_group


async def log_user_actions(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    user_id = getattr(request.state, "action_user_id", None)
    if user_id is None or request.method not in MUTATING or not request.url.path.startswith("/api/v1/"):
        return response
    route = getattr(request.scope.get("route"), "path", None) or request.url.path
    if route in SKIP_ROUTES:
        return response
    params = {k: str(v)[:64] for k, v in request.path_params.items() if "token" not in k.lower()}
    try:
        async with db_session.AsyncSessionLocal() as db:
            db.add(UserAction(user_id=user_id, method=request.method, route=route[:160], params=params,
                              status=response.status_code, duration_ms=int((time.perf_counter() - started) * 1000)))
            await db.commit()
    except Exception:
        logger.warning("действие не записано в журнал: %s %s", request.method, route, exc_info=True)
    return response


async def purge_old_actions(now: datetime | None = None) -> int:
    """Записи старше срока хранения — удаляем (вызывает воркер app.reminders раз в минуту, по индексу это дёшево)."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=settings.user_actions_retention_days)
    async with db_session.AsyncSessionLocal() as db:
        result = await db.execute(delete(UserAction).where(UserAction.created_at < cutoff))
        await db.commit()
    return result.rowcount or 0
