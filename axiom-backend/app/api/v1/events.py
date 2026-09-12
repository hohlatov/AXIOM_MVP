"""
Событийная аналитика — P0 из docs/roadmap/90-day-plan.md и
docs/product/analytics-spec.md. Не подключаем внешний вендор (PostHog/
Amplitude/Mixpanel) — см. обоснование в спеке (152-ФЗ и локализация данных
несовершеннолетних, отсутствие объёма, оправдывающего внешнюю зависимость).
Одна таблица Postgres с индексом (event_name, occurred_at) держит нагрузку
для ~100 пользователей на годы вперёд.

Один эндпоинт на одно событие (не батч) — минимальная реализация, которой
достаточно для текущего объёма; батчинг можно добавить позже без изменения
схемы, если объём вырастет настолько, что это станет узким местом.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user_optional
from app.core.rate_limit import rate_limit_by_key
from app.db.session import get_db
from app.models.analytics import AnalyticsEvent
from app.models.user import User
from app.schemas.analytics import ALLOWED_EVENTS, EventIn

router = APIRouter(prefix="/events", tags=["analytics"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def track_event(
    payload: EventIn,
    user: User | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    if payload.event_name not in ALLOWED_EVENTS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Неизвестное имя события")

    # Щедрый лимит по anonymous_id — не защита от конкретной атаки, а страховка
    # от того, что баг на фронте (например, событие в цикле рендера) не завалит
    # таблицу событиями. 300/час с запасом покрывает даже активную сессию
    # (обычные 10-30 событий, см. analytics-spec.md §6).
    await rate_limit_by_key("events", payload.anonymous_id, max_requests=300, window_seconds=3600)

    db.add(AnalyticsEvent(
        anonymous_id=payload.anonymous_id,
        user_id=user.id if user else None,
        event_name=payload.event_name,
        properties=payload.properties,
        session_id=payload.session_id,
        page=payload.page,
        occurred_at=payload.occurred_at,
    ))
    await db.commit()

    return {"detail": "ok"}
