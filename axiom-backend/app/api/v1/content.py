"""
Контент (docs/architecture/admin-panel.md §6.4) — команда исправляет задания, не трогая файлы банков.

- Поиск задания: id, кусок текста или external_id, номер ОГЭ, банк; со статистикой (ответов, доля верных, новых
  сообщений). «Подозрительные» — доля верных < 10 % при ≥ 20 ответах или есть новые сообщения: вероятна ошибка в банке.
- Правка поля (условие, варианты, ответ, разбор) — в задание и в историю (app/content/task_edits.py), с откатом.
- Снять с выдачи / вернуть. Конфликт с новой версией банка — вернуть правку или оставить версию банка.
Каждое действие — в журнал. Почты учеников здесь нет: сообщения — без автора, как на /admin/feedback.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.task_edits import latest_active_edits
from app.core.admin import Staff, audit, require_permission
from app.db.session import get_db
from app.models.content import TaskEdit
from app.models.feedback import Feedback
from app.models.trainer import OgeContext, TaskAttempt, TrainerTask

router = APIRouter(prefix="/admin/content", tags=["admin"])
can_edit = require_permission("content.edit")

SUSPICIOUS_MIN_ATTEMPTS = 20
SUSPICIOUS_MAX_ACCURACY = 0.10
LIST_LIMIT = 50


class TaskRow(BaseModel):
    id: uuid.UUID
    source: str
    oge_number: int | None
    topic: str
    question: str
    correct_answer: str
    disabled: bool
    edited: bool
    conflict: bool
    attempts: int
    accuracy: float | None
    reports_new: int


class EditOut(BaseModel):
    id: uuid.UUID
    field: str
    bank_value: Any
    new_value: Any
    reason: str | None
    status: str
    author_email: str | None
    created_at: datetime


class ReportOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    category: str | None
    message: str
    context: dict | None
    status: str


class TaskDetail(TaskRow):
    external_id: str | None
    subtopic_title: str | None
    options: list[str] | None
    explanation: str
    answer_type: str | None
    has_visual: bool
    context_text: str | None
    disabled_reason: str | None
    edits: list[EditOut]
    reports: list[ReportOut]


class EditIn(BaseModel):
    field: Literal["question", "options", "correct_answer", "explanation"]
    value: str | list[str] | None
    reason: str = Field(min_length=3, max_length=300)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _validate(field: str, value: Any) -> Any:
    if field == "options":
        if value is None:
            return None
        if not isinstance(value, list) or not (2 <= len(value) <= 8) or not all(isinstance(v, str) and v.strip() for v in value):
            raise HTTPException(status_code=422, detail="Варианты — от 2 до 8 непустых строк (или без вариантов)")
        return [v.strip() for v in value]
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=422, detail="Поле не может быть пустым")
    limit = {"question": 5000, "correct_answer": 255, "explanation": 10000}[field]
    if len(value) > limit:
        raise HTTPException(status_code=422, detail=f"Слишком длинно (до {limit} символов)")
    return value.strip()


async def _stats(db: AsyncSession, task_ids: list[uuid.UUID] | None = None) -> dict[uuid.UUID, tuple[int, int]]:
    query = select(TaskAttempt.task_id, func.count(), func.sum(case((TaskAttempt.is_correct, 1), else_=0))) \
        .group_by(TaskAttempt.task_id)
    if task_ids is not None:
        query = query.where(TaskAttempt.task_id.in_(task_ids))
    return {r[0]: (r[1], int(r[2] or 0)) for r in (await db.execute(query)).all()}


async def _reports_new(db: AsyncSession) -> dict[str, int]:
    rows = (await db.execute(select(Feedback.task_id, func.count()).where(
        Feedback.task_id.is_not(None), Feedback.status == "new").group_by(Feedback.task_id))).all()
    return {r[0]: r[1] for r in rows}


async def _flags(db: AsyncSession, task_ids) -> tuple[set, set]:
    rows = (await db.execute(select(TaskEdit.task_id, TaskEdit.status).where(
        TaskEdit.task_id.in_(task_ids), TaskEdit.status.in_(("active", "conflict"))))).all()
    return {r[0] for r in rows if r[1] == "active"}, {r[0] for r in rows if r[1] == "conflict"}


def _row(t: TrainerTask, stats, report_counts, edited, conflicts, cls=TaskRow, **extra):
    total, right = stats.get(t.id, (0, 0))
    return cls(id=t.id, source=t.source, oge_number=t.oge_number, topic=t.topic, question=t.question,
               correct_answer=t.correct_answer, disabled=t.disabled_at is not None, edited=t.id in edited,
               conflict=t.id in conflicts, attempts=total, accuracy=round(right / total, 3) if total else None,
               reports_new=report_counts.get(str(t.id), 0), **extra)


@router.get("/tasks", response_model=list[TaskRow])
async def find_tasks(
    q: str | None = Query(None, max_length=200),
    number: int | None = Query(None, ge=1, le=25),
    source: str | None = Query(None, max_length=16),
    view: Literal["all", "suspicious", "disabled", "edited"] = "all",
    _: Staff = Depends(can_edit),
    db: AsyncSession = Depends(get_db),
):
    query = select(TrainerTask)
    if q:
        try:
            query = query.where(TrainerTask.id == uuid.UUID(q.strip()))
        except ValueError:
            like = f"%{q.strip()}%"
            query = query.where(or_(TrainerTask.question.ilike(like), TrainerTask.external_id.ilike(like)))
    if number:
        query = query.where(TrainerTask.oge_number == number)
    if source:
        query = query.where(TrainerTask.source == source)
    reports = await _reports_new(db)

    if view == "disabled":
        query = query.where(TrainerTask.disabled_at.is_not(None))
    elif view == "edited":
        query = query.where(TrainerTask.id.in_(select(TaskEdit.task_id).where(TaskEdit.status.in_(("active", "conflict")))))
    elif view == "suspicious":
        stats_all = await _stats(db)
        ids = {tid for tid, (total, right) in stats_all.items()
               if total >= SUSPICIOUS_MIN_ATTEMPTS and right / total < SUSPICIOUS_MAX_ACCURACY}
        ids |= {uuid.UUID(k) for k in reports}
        if not ids:
            return []
        query = query.where(TrainerTask.id.in_(ids))

    tasks = (await db.scalars(query.order_by(TrainerTask.oge_number.nulls_last(), TrainerTask.topic,
                                             TrainerTask.external_id).limit(LIST_LIMIT))).all()
    ids = [t.id for t in tasks]
    if not ids:
        return []
    stats = await _stats(db, ids)
    edited, conflicts = await _flags(db, ids)
    rows = [_row(t, stats, reports, edited, conflicts) for t in tasks]
    if view == "suspicious":
        rows.sort(key=lambda r: (-r.reports_new, r.accuracy if r.accuracy is not None else 1))
    return rows


async def _task(db: AsyncSession, task_id: uuid.UUID) -> TrainerTask:
    task = await db.get(TrainerTask, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    return task


@router.get("/tasks/{task_id}", response_model=TaskDetail)
async def task_detail(task_id: uuid.UUID, _: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    t = await _task(db, task_id)
    stats = await _stats(db, [t.id])
    edited, conflicts = await _flags(db, [t.id])
    edits = (await db.scalars(select(TaskEdit).where(TaskEdit.task_id == t.id).order_by(TaskEdit.created_at.desc()))).all()
    reports = (await db.scalars(select(Feedback).where(Feedback.task_id == str(t.id)).order_by(Feedback.created_at.desc()))).all()
    context = await db.get(OgeContext, t.context_key) if t.context_key else None
    return _row(
        t, stats, {str(t.id): sum(1 for r in reports if r.status == "new")}, edited, conflicts, cls=TaskDetail,
        external_id=t.external_id, subtopic_title=t.subtopic_title, options=t.options, explanation=t.explanation,
        answer_type=t.answer_type, has_visual=bool(t.visual), context_text=context.text if context else None,
        disabled_reason=t.disabled_reason,
        edits=[EditOut(id=e.id, field=e.field, bank_value=e.bank_value, new_value=e.new_value, reason=e.reason,
                       status=e.status, author_email=e.author_email, created_at=e.created_at) for e in edits],
        reports=[ReportOut(id=r.id, created_at=r.created_at, category=r.category, message=r.message, context=r.context,
                           status=r.status) for r in reports],
    )


@router.patch("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def edit_task(task_id: uuid.UUID, payload: EditIn, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    t = await _task(db, task_id)
    value = _validate(payload.field, payload.value)
    current = getattr(t, payload.field)
    if value == current:
        return
    previous = (await latest_active_edits(db, [t.id])).get((t.id, payload.field))
    bank_value = previous.bank_value if previous else current
    if previous:
        previous.status = "superseded"
    db.add(TaskEdit(task_id=t.id, field=payload.field, bank_value=bank_value, new_value=value, reason=payload.reason,
                    author_id=staff.user.id, author_email=staff.user.email))
    setattr(t, payload.field, value)
    audit(db, staff, "content.edit", "task", t.id, {"field": payload.field, "from": current, "to": value,
                                                   "reason": payload.reason})
    await db.commit()


@router.post("/tasks/{task_id}/disable", status_code=status.HTTP_204_NO_CONTENT)
async def disable_task(task_id: uuid.UUID, payload: ReasonIn, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    t = await _task(db, task_id)
    if t.disabled_at is None:
        t.disabled_at, t.disabled_reason = datetime.now(timezone.utc), payload.reason
        audit(db, staff, "content.disable", "task", t.id, {"reason": payload.reason})
        await db.commit()


@router.post("/tasks/{task_id}/enable", status_code=status.HTTP_204_NO_CONTENT)
async def enable_task(task_id: uuid.UUID, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    t = await _task(db, task_id)
    if t.disabled_at is not None:
        audit(db, staff, "content.enable", "task", t.id, {"was": t.disabled_reason})
        t.disabled_at, t.disabled_reason = None, None
        await db.commit()


async def _edit(db: AsyncSession, edit_id: uuid.UUID) -> tuple[TaskEdit, TrainerTask]:
    edit = await db.get(TaskEdit, edit_id)
    if not edit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Правка не найдена")
    return edit, await _task(db, edit.task_id)


@router.post("/edits/{edit_id}/revert", status_code=status.HTTP_204_NO_CONTENT)
async def revert_edit(edit_id: uuid.UUID, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    """Откатить правку: в задании снова значение банка. У конфликта — оставить новую версию банка."""
    edit, t = await _edit(db, edit_id)
    if edit.status not in ("active", "conflict"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Эта правка уже не действует")
    if edit.status == "active":
        setattr(t, edit.field, edit.bank_value)
    audit(db, staff, "content.revert", "task", t.id, {"field": edit.field, "status": edit.status})
    edit.status = "reverted"
    await db.commit()


@router.post("/edits/{edit_id}/reapply", status_code=status.HTTP_204_NO_CONTENT)
async def reapply_edit(edit_id: uuid.UUID, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    """Конфликт с новой версией банка: вернуть правку поверх новой версии."""
    edit, t = await _edit(db, edit_id)
    if edit.status != "conflict":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Правка не в конфликте")
    edit.bank_value = getattr(t, edit.field)   # новая версия банка — теперь основа правки
    setattr(t, edit.field, edit.new_value)
    edit.status = "active"
    audit(db, staff, "content.reapply", "task", t.id, {"field": edit.field})
    await db.commit()


# --- Новые задания от команды (шаг 3б, §6.4) -----------------------------------------------------------------------
# Новое задание — черновик (снято с выдачи): команда смотрит его как ученик и сама публикует («Вернуть в выдачу»).
# Номер ОГЭ 6–19 — в банк вариантов (source="oge", external_id «custom-…»: импорт банка трогает только свои
# external_id); тема — в занятия, тренажёр и «Пятиминутку» (source="custom"). Блоки 1–5, часть 2 и задания с рисунком
# через форму не создаются: им нужны общее условие, критерии или чертёж.
CUSTOM_OGE_NUMBERS = range(6, 20)
DRAFT_REASON = "черновик — проверьте и опубликуйте"


class CreateIn(BaseModel):
    oge_number: int | None = Field(default=None, ge=6, le=19)
    topic: str = Field(min_length=2, max_length=128)
    subtopic_title: str | None = Field(default=None, max_length=128)
    difficulty: int = Field(default=2, ge=1, le=5)
    question: str = Field(min_length=5, max_length=5000)
    options: list[str] | None = None
    correct_answer: str = Field(min_length=1, max_length=255)
    explanation: str = Field(min_length=5, max_length=10000)


class CheckIn(BaseModel):
    correct_answer: str = Field(min_length=1, max_length=255)
    options: list[str] | None = None
    answer: str = Field(min_length=1, max_length=255)


@router.get("/topics", response_model=list[str])
async def topics(_: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    """Темы занятий и тренажёра — для нового задания вне номеров ОГЭ."""
    from app.content.kb_import import visible_clause
    return sorted(set((await db.scalars(select(TrainerTask.topic).where(TrainerTask.subject == "math", visible_clause()))).all()))


@router.post("/check-answer")
async def check_answer(payload: CheckIn, _: Staff = Depends(can_edit)):
    """Примет ли автопроверка такой ответ ученика — та же функция, что при решении (app/core/answer_check.py)."""
    from app.core.answer_check import normalize_answer, task_answer_matches
    options = _validate("options", payload.options) if payload.options else None
    return {"correct": task_answer_matches(payload.answer, payload.correct_answer, options),
            "normalized": normalize_answer(payload.answer), "expected": normalize_answer(payload.correct_answer)}


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(payload: CreateIn, staff: Staff = Depends(can_edit), db: AsyncSession = Depends(get_db)):
    options = _validate("options", payload.options) if payload.options else None
    if options and not (payload.correct_answer.strip().isdigit() and 1 <= int(payload.correct_answer) <= len(options)):
        raise HTTPException(status_code=422, detail="В задании с вариантами ответ — номер верного варианта")
    is_oge = payload.oge_number is not None
    task = TrainerTask(
        subject="math", topic=payload.topic.strip(), difficulty=payload.difficulty, question=payload.question.strip(),
        options=options, correct_answer=payload.correct_answer.strip(), explanation=payload.explanation.strip(),
        source="oge" if is_oge else "custom", external_id=f"custom-{uuid.uuid4().hex[:12]}", notation="latex",
        oge_number=payload.oge_number, subtopic_title=(payload.subtopic_title or "").strip() or None,
        disabled_at=datetime.now(timezone.utc), disabled_reason=DRAFT_REASON,
    )
    db.add(task)
    await db.flush()
    audit(db, staff, "content.create", "task", task.id,
          {"oge_number": payload.oge_number, "topic": task.topic, "source": task.source})
    await db.commit()
    return {"id": str(task.id)}
