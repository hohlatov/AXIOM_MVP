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
from app.core.ai_client import AIServiceError, get_chat_answer
from app.core.rate_limit import rate_limit_by_key
from app.core.student_context import build_student_context
from app.core.subjects import require_enabled
from app.db.session import get_db
from app.models.assistant import ChatMessage, ChatSession
from app.models.user import User
from app.schemas.assistant import ChatMessageOut, ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["assistant"])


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

    user_msg = ChatMessage(session_id=session.id, role="user", content=payload.message)
    db.add(user_msg)
    await db.commit()

    student_context = await build_student_context(db, user, session.subject)
    try:
        result = await get_chat_answer(payload.message, history, student_context)
    except AIServiceError as e:
        # Подробности (адрес внутреннего сервиса, текст ошибки) — в лог, не ученику.
        logger.error("AI service error: %s", e)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Ассистент временно недоступен. Попробуйте чуть позже.")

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
