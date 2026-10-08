"""
Канал обратной связи — P1 из docs/roadmap/90-day-plan.md (дни 1-30): пока нет
событийной аналитики, это единственный явный сигнал от первых пользователей.
Максимально простая версия: одна форма, доступная из любого экрана (см.
axiom-frontend/components/FeedbackButton.tsx), без отдельного UI для чтения —
не строим лишнее до того, как появится реальный поток сообщений.
"""
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.rate_limit import rate_limit_by_key
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.feedback import Feedback
from app.models.user import User
from app.schemas.feedback import FeedbackIn, FeedbackOut

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(user_write_limit)])
async def submit_feedback(
    payload: FeedbackIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await rate_limit_by_key("feedback", str(user.id), max_requests=10, window_seconds=3600)

    db.add(Feedback(user_id=user.id, message=payload.message, page=payload.page))
    await db.commit()

    return FeedbackOut(detail="Спасибо! Мы получили ваше сообщение.")
