"""Журнал действий пользователей (docs/security/user-action-log.md).

Каждый запрос вошедшего пользователя, который что-то меняет (POST/PUT/PATCH/DELETE к /api/v1), — одна строка в
user_actions: кто, когда, какой адрес (шаблон маршрута), с каким результатом и за сколько. Пишет сервер, поэтому
журнал не зависит от того, отправил ли фронтенд событие. Тело запроса не пишем: ответы, вопросы ассистенту и
решения лежат в своих таблицах, дублировать персональные данные незачем. Токены из пути тоже не пишем.

Исключение — ответ на задание, который сервер не принял (код 4xx/5xx): попытки в базе тогда нет, а для разбора
ошибки приложения нужно знать, что ввёл ученик. Такой ответ (до 120 символов) и причину отказа из ответа сервера
(до 200 символов) пишем в params: answer, error. Упавший с необработанной ошибкой запрос — строка с кодом 500.

В params.device — устройство: тип, система, браузер, ширина окна (app/core/device.py), без самой строки браузера.

Кто пользователь, знает только проверка авторизации: get_current_user кладёт его id в request.state, и в журнал
попадает лишь то, что эту проверку прошло. Запись журнала не должна ломать сам запрос — ошибки только в лог.
"""
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import Request
from starlette.responses import Response
from sqlalchemy import delete

import app.db.session as db_session
from app.core.config import settings
from app.core.device import device_of
from app.models.analytics import UserAction

logger = logging.getLogger("axiom.action_log")

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# /events — сама аналитика (у неё своя таблица); /auth/refresh — служебное продление сессии, не действие человека;
# delete-account — после него пользователя нет, а запись о нём каскадом удалилась бы вместе с аккаунтом
SKIP_ROUTES = {"/api/v1/events", "/api/v1/auth/refresh", "/api/v1/auth/delete-account"}


# Запросы с ответом ученика на задание: у непринятых сохраняем введённый ответ
ANSWER_PATH = re.compile(r"^/api/v1/(trainer/submit|daily/answer|oge/answer|skills/answer|diagnostics/answer"
                         r"|quiz/[^/]+/answer|lessons/[^/]+/answer|placement/[^/]+/answer|practice/\d+/check|topic-lessons/[^/]+/check)$")
MAX_ANSWER, MAX_ERROR = 120, 200


def _answer(body: bytes) -> str | None:
    try:
        value = json.loads(body).get("answer") if body else None
    except (ValueError, AttributeError):
        return None
    return None if value is None else str(value)[:MAX_ANSWER]


def _detail(body: bytes) -> str | None:
    """Причина отказа из тела ответа FastAPI: detail строкой, {"message"} или списком ошибок валидации."""
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return None
    if isinstance(detail, dict):
        detail = detail.get("message")
    elif isinstance(detail, list):
        detail = "; ".join(str(d.get("msg")) for d in detail if isinstance(d, dict) and d.get("msg"))
    return str(detail)[:MAX_ERROR] if detail else None


async def _with_error(response: Response) -> tuple[Response, str | None]:
    """Прочитать тело ответа с ошибкой (оно небольшое) и отдать клиенту тот же ответ заново."""
    body = b"".join([chunk async for chunk in response.body_iterator])
    return Response(content=body, status_code=response.status_code, headers=dict(response.headers)), _detail(body)


def remember_user(request: Request, user) -> None:
    """Вызывается из проверки авторизации: этот запрос сделал этот пользователь. Группа эксперимента — для
    app/core/experiment.py (что скрыть от контрольной группы)."""
    request.state.action_user_id = user.id
    request.state.consent_version = user.consent_version
    request.state.experiment_group = user.experiment_group


async def log_user_actions(request: Request, call_next):
    started = time.perf_counter()
    # тело ответа на задание читаем заранее (Starlette отдаст его обработчику как обычно): понадобится, если не примут
    body = await request.body() if request.method == "POST" and ANSWER_PATH.match(request.url.path) else b""
    try:
        response = await call_next(request)
    except Exception as e:      # необработанная ошибка: запрос упал, но в журнале он должен остаться
        await _write(request, started, 500, body, f"необработанная ошибка сервера: {type(e).__name__}")
        raise
    error = None
    if response.status_code >= 400 and getattr(request.state, "action_user_id", None) is not None \
            and request.method in MUTATING and not request.url.path.startswith("/api/v1/auth/"):
        response, error = await _with_error(response)
    await _write(request, started, response.status_code, body, error)
    return response


async def _write(request: Request, started: float, status: int, body: bytes, error: str | None) -> None:
    user_id = getattr(request.state, "action_user_id", None)
    if user_id is None or request.method not in MUTATING or not request.url.path.startswith("/api/v1/"):
        return
    route = getattr(request.scope.get("route"), "path", None) or request.url.path
    if route in SKIP_ROUTES:
        return
    params = {k: str(v)[:64] for k, v in request.path_params.items() if "token" not in k.lower()}
    if status >= 400:
        answer = _answer(body)
        if answer is not None:
            params["answer"] = answer
        if error:
            params["error"] = error
    if device := device_of(request.headers, getattr(request.state, "consent_version", None)):
        params["device"] = device
    try:
        async with db_session.AsyncSessionLocal() as db:
            db.add(UserAction(user_id=user_id, method=request.method, route=route[:160], params=params,
                              status=status, duration_ms=int((time.perf_counter() - started) * 1000)))
            await db.commit()
    except Exception:
        logger.warning("действие не записано в журнал: %s %s", request.method, route, exc_info=True)


async def purge_old_actions(now: datetime | None = None) -> int:
    """Записи старше срока хранения — удаляем (вызывает воркер app.reminders раз в минуту, по индексу это дёшево)."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=settings.user_actions_retention_days)
    async with db_session.AsyncSessionLocal() as db:
        result = await db.execute(delete(UserAction).where(UserAction.created_at < cutoff))
        await db.commit()
    return result.rowcount or 0
