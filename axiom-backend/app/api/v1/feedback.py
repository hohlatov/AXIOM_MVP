"""
Обратная связь: общая форма из меню (components/FeedbackButton.tsx) и «Сообщить об ошибке» у заданий и ответов
ассистента (components/ReportProblem.tsx) — с категорией, заданием и коротким контекстом, чтобы на сообщение можно
было отреагировать. Оператор разбирает сообщения на /admin/feedback (доступ — ADMIN_EMAILS, app/core/admin.py).

Оператору не показываем почту автора: для разбора ошибки в задании она не нужна.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.admin import Staff, audit, require_permission
from app.core.rate_limit import rate_limit_by_key
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.feedback import Feedback
from app.models.trainer import TrainerTask
from app.models.user import User
from app.schemas.feedback import FeedbackIn, FeedbackItem, FeedbackOut, FeedbackStatusIn, FeedbackTask

router = APIRouter(prefix="/feedback", tags=["feedback"])
admin_router = APIRouter(prefix="/admin/feedback", tags=["admin"])

ADMIN_PAGE = 100


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(user_write_limit)])
async def submit_feedback(
    payload: FeedbackIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await rate_limit_by_key("feedback", str(user.id), max_requests=10, window_seconds=3600)

    db.add(Feedback(user_id=user.id, message=payload.message, page=payload.page, category=payload.category,
                    task_id=str(payload.task_id) if payload.task_id else None, context=payload.context))
    await db.commit()

    return FeedbackOut(detail="Спасибо! Мы получили ваше сообщение.")


@admin_router.get("", response_model=list[FeedbackItem])
async def list_feedback(
    status_filter: str = Query("new", alias="status", pattern="^(new|done|all)$"),
    _: Staff = Depends(require_permission("feedback.read")),
    db: AsyncSession = Depends(get_db),
):
    query = select(Feedback).order_by(Feedback.created_at.desc()).limit(ADMIN_PAGE)
    if status_filter != "all":
        query = query.where(Feedback.status == status_filter)
    rows = (await db.scalars(query)).all()

    ids = {uuid.UUID(r.task_id) for r in rows if r.task_id}
    tasks = {str(t.id): t for t in (await db.scalars(select(TrainerTask).where(TrainerTask.id.in_(ids)))).all()} if ids else {}
    out = []
    for r in rows:
        t = tasks.get(r.task_id or "")
        out.append(FeedbackItem(
            id=r.id, task_id=r.task_id, created_at=r.created_at, page=r.page, category=r.category, message=r.message, context=r.context,
            status=r.status,
            task=FeedbackTask(source=t.source, topic=t.topic, oge_number=t.oge_number, question=t.question,
                              correct_answer=t.correct_answer) if t else None,
        ))
    return out


@admin_router.patch("/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
async def set_feedback_status(
    feedback_id: uuid.UUID,
    payload: FeedbackStatusIn,
    staff: Staff = Depends(require_permission("feedback.triage")),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(Feedback, feedback_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сообщение не найдено")
    if row.status != payload.status:
        audit(db, staff, "feedback.status", "feedback", row.id, {"from": row.status, "to": payload.status})
        row.status = payload.status
    await db.commit()
