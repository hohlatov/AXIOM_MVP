"""Эксперимент на двух группах (docs/product/experiment-groups.md).

full — весь функционал. control — без рекомендательной составляющей: нет помощника, подсказок, «Решим вместе»,
теории, пояснений, разборов, примеров, рекомендаций и правильных ответов; остаются задания и «верно/неверно».

Ограничение держит сервер, а не только интерфейс — иначе пояснения читались бы прямо из ответов API:
- эндпоинты помощи для control отвечают 404 (require_help), как будто их нет;
- из любого JSON-ответа /api/v1 для control вычищаются поля помощи (strip_help_for_control) — один слой на все
  режимы, включая будущие: новое поле с пояснением под одним из этих имён скрывается без правок эндпоинта.
"""
import json
import secrets
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import User

FULL, CONTROL = "full", "control"
GROUPS = (FULL, CONTROL)

# Поля ответов, в которых сервер отдаёт помощь. Значение заменяется «пустым» того же типа, ключ остаётся —
# фронтенд не падает на отсутствующем поле, а просто ничего не показывает.
HELP_FIELDS = frozenset({
    "correct_answer", "explanation", "error_hint", "error_title", "hint", "lesson", "solution", "reference_solution",
    "example", "examples", "strengths", "issues", "next_step", "comment", "recommendations", "recommended_topic",
    "reason", "theory", "errors", "solution_visual", "topic_lesson",
})


def is_control(user) -> bool:
    return getattr(user, "experiment_group", FULL) == CONTROL


async def assign_group(db: AsyncSession, user) -> None:
    """Новому ученику — группа с меньшим числом участников; при равенстве — случайно. Так группы остаются равными
    по численности, а кто куда попал, решает не исследователь. Эксперимент выключен — не распределяем."""
    if not settings.experiment_enabled:
        return
    counts = dict((await db.execute(select(User.experiment_group, func.count()).where(
        User.experiment_assigned_at.is_not(None)).group_by(User.experiment_group))).all())
    full, control = counts.get(FULL, 0), counts.get(CONTROL, 0)
    user.experiment_group = FULL if full < control else CONTROL if control < full else secrets.choice(GROUPS)
    user.experiment_assigned_at = datetime.now(timezone.utc)


def _empty(value: Any) -> Any:
    if isinstance(value, str):
        return ""
    if isinstance(value, list):
        return []
    return None


def strip_help(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: (_empty(v) if k in HELP_FIELDS else strip_help(v)) for k, v in data.items()}
    if isinstance(data, list):
        return [strip_help(v) for v in data]
    return data


async def require_help(request: Request) -> None:
    """Эндпоинт помощи (ассистент, подсказка, «Решим вместе», теория): контрольной группе — 404.
    Группу кладёт в запрос проверка авторизации (app/core/action_log.remember_user)."""
    if getattr(request.state, "experiment_group", None) == CONTROL:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def help_guard():
    """Depends для эндпоинта помощи: сначала авторизация (кладёт группу в запрос), затем проверка группы."""
    from app.api.v1.auth import get_current_user   # здесь: auth сам импортирует этот модуль (assign_group)

    async def dependency(request: Request, _user=Depends(get_current_user)) -> None:
        await require_help(request)
    return Depends(dependency)


async def strip_help_for_control(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if (getattr(request.state, "experiment_group", None) != CONTROL or not path.startswith("/api/v1/")
            or path.startswith(("/api/v1/admin", "/api/v1/auth"))
            or "application/json" not in response.headers.get("content-type", "")):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    try:
        content = json.dumps(strip_help(json.loads(body)), ensure_ascii=False).encode("utf-8")
    except ValueError:
        content = body
    cleaned = Response(content=content, status_code=response.status_code, media_type="application/json")
    # Заголовки — как были (в т.ч. несколько Set-Cookie), кроме длины тела: она изменилась
    cleaned.raw_headers = [h for h in response.raw_headers if h[0].lower() != b"content-length"] + [
        (b"content-length", str(len(content)).encode())]
    return cleaned
