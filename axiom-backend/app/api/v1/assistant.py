"""
ИИ-ассистент — чат с RAG-системой (п. 4.4 ТЗ). Тот же паттерн, что и
диагностика: backend хранит сессии и историю сообщений, генерацию ответа
делегирует ИИ-сервису Валентины (docs/ai-service-contract.md, раздел 1).
Работает в mock-режиме (AI_SERVICE_MOCK=true), пока её сервис не задеплоен.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.skills import _catalogue_index
from app.core import ai_budget
from app.core.ai_client import AIServiceError, get_chat_answer
from app.core.config import settings
from app.core.rate_limit import rate_limit_by_key
from app.core.experiment import help_guard
from app.core.student_context import build_student_context
from app.core.subjects import require_enabled
from app.db.session import get_db
from app.models.assistant import ChatMessage, ChatSession
from app.models.user import User
from app.schemas.assistant import ChatMessageOut, ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

# Помощник целиком — помощь: контрольной группе эксперимента его нет (app/core/experiment.py)
router = APIRouter(prefix="/assistant", tags=["assistant"], dependencies=[help_guard()])


def known_subtopics() -> set[str]:
    """Подтемы каталога навыков Валентины — их можно выбрать как тему разговора."""
    return {sub for subs in _catalogue_index()[1].values() for sub in subs}


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Лимит по пользователю, не по IP — точка интеграции с платным ИИ-сервисом
    # (см. docs/security/security-audit.md, находка 2). Пока AI_SERVICE_MOCK=true
    # цена ошибки нулевая, но лимит должен стоять до переключения на реальный
    # сервис, а не после. 30/час — щедро для честного использования, но не даёт
    # одному токену исчерпать бюджет ИИ-провайдера скриптом.
    await rate_limit_by_key("assistant-chat", str(user.id), max_requests=30, window_seconds=3600)

    if payload.subtopic_id and payload.subtopic_id not in known_subtopics():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Неизвестная тема")

    if payload.session_id:
        session = await db.get(ChatSession, payload.session_id)
        if not session or session.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
    else:
        if not payload.subject:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Для новой сессии укажите subject",
            )
        require_enabled(payload.subject)
        session = ChatSession(user_id=user.id, subject=payload.subject)
        db.add(session)
        await db.commit()
        await db.refresh(session)

    history_rows = (
        await db.scalars(
            select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at)
        )
    ).all()
    history = [{"role": m.role, "content": m.content} for m in history_rows]

    # Дневной бюджет платной модели (app/core/ai_budget.py) — проверяем до записи вопроса, чтобы не копить
    # вопросы без ответов. В демо-режиме модель не вызывается и бюджет не тратится.
    paid = not settings.ai_service_mock
    if paid:
        denied, _ = await ai_budget.take("chat", user.id)
        if denied == "user":
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                                detail=f"На сегодня лимит вопросов ассистенту исчерпан ({ai_budget.user_limit('chat')}). "
                                       "Завтра он обновится.")
        if denied:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                detail="Ассистент на сегодня недоступен. Попробуй завтра.")

    user_msg = ChatMessage(session_id=session.id, role="user", content=payload.message)
    db.add(user_msg)
    await db.commit()

    student_context = await build_student_context(db, user, session.subject)
    try:
        result = await get_chat_answer(payload.message, history, student_context, subtopic_id=payload.subtopic_id)
    except AIServiceError as e:
        if paid:
            await ai_budget.refund("chat", user.id)
        # Подробности (адрес внутреннего сервиса, текст ошибки) — в лог, не ученику.
        logger.error("AI service error: %s", e)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Ассистент временно недоступен. Попробуйте чуть позже.")

    if paid and not result["ai_used"]:   # сервис ответил без модели — денег это не стоило
        await ai_budget.refund("chat", user.id)
    assistant_msg = ChatMessage(session_id=session.id, role="assistant", content=result["answer"],
                                sources=result["sources"] or None, visual_spec=result["visual_spec"])
    db.add(assistant_msg)
    await db.commit()

    return ChatResponse(
        session_id=session.id,
        answer=result["answer"],
        sources=result["sources"],
        visual_spec=result["visual_spec"],
        ai_used=result["ai_used"],
    )


@router.get("/context")
async def context(subject: str = "math", user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Что ассистент знает об ученике — ровно тот контекст, который уходит модели с каждым вопросом
    (app/core/student_context.py): слабые темы и последние неисправленные ошибки. Без id, email и имени."""
    require_enabled(subject)
    return {**await build_student_context(db, user, subject), "ai_enabled": not settings.ai_service_mock}


@router.get("/sessions/{session_id}/history", response_model=list[ChatMessageOut])
async def get_history(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")

    rows = (
        await db.scalars(
            select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at)
        )
    ).all()
    return rows
