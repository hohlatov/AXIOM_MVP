"""
Обратная связь: общая форма из меню (components/FeedbackButton.tsx) и «Сообщить об ошибке» у заданий и ответов
ассистента (components/ReportProblem.tsx) — с категорией, заданием и коротким контекстом, чтобы на сообщение можно
было отреагировать. Оператор разбирает сообщения на /admin/feedback (доступ — ADMIN_EMAILS, app/core/admin.py).

Оператору не показываем почту автора: для разбора ошибки в задании она не нужна.
"""
import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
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


AI_CATEGORIES = ("ai_wrong", "ai_unclear")


def _filtered(status_filter: str, kind: str):
    """kind: tasks — об ошибках в заданиях, ai — об ответах ассистента, general — общие отзывы."""
    query = select(Feedback).order_by(Feedback.created_at.desc())
    if status_filter != "all":
        query = query.where(Feedback.status == status_filter)
    if kind == "ai":
        query = query.where(Feedback.category.in_(AI_CATEGORIES))
    elif kind == "tasks":
        query = query.where(Feedback.task_id.is_not(None))
    elif kind == "general":
        query = query.where(Feedback.task_id.is_(None), or_(Feedback.category.is_(None), Feedback.category.not_in(AI_CATEGORIES)))
    return query


@admin_router.get("", response_model=list[FeedbackItem])
async def list_feedback(
    status_filter: str = Query("new", alias="status", pattern="^(new|done|all)$"),
    kind: str = Query("all", alias="type", pattern="^(all|tasks|ai|general)$"),
    _: Staff = Depends(require_permission("feedback.read")),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.scalars(_filtered(status_filter, kind).limit(ADMIN_PAGE))).all()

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


@admin_router.get("/export.csv")
async def export_feedback(
    status_filter: str = Query("all", alias="status", pattern="^(new|done|all)$"),
    kind: str = Query("ai", alias="type", pattern="^(all|tasks|ai|general)$"),
    _: Staff = Depends(require_permission("feedback.read")),
    db: AsyncSession = Depends(get_db),
):
    """CSV для оценки качества (ответы ассистента — Валентине). Без автора: почты и id ученика здесь нет."""
    rows = (await db.scalars(_filtered(status_filter, kind))).all()
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["дата", "категория", "статус", "страница", "задание", "вопрос ученика", "ответ / ответ ученика", "комментарий"])
    for r in rows:
        ctx = r.context or {}
        writer.writerow([r.created_at.isoformat(timespec="minutes"), r.category or "", r.status, r.page or "", r.task_id or "",
                         ctx.get("question", ""), ctx.get("answer") or ctx.get("student_answer", ""), r.message])
    # BOM — чтобы Excel открыл кириллицу без перекодировки
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="axiom-feedback-{kind}.csv"'})
