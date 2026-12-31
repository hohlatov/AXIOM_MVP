"""Журнал действий учеников в админке (docs/security/user-action-log.md). Только владелец (право actions.read).

Одна лента из пяти источников, по-русски (названия — app/core/action_titles.py):
- ответы на задания всех разделов (task_attempts + задание: условие, ответ, эталон, вердикт; ответы входной проверки по
  номерам ОГЭ — из её сессии);
- ответы в практике №6–15 и в занятиях «Пути» (practice_attempts — с условием, ответом и вердиктом);
- действия, которые записал сервер (user_actions); у непринятых ответов — что ввёл ученик и причина отказа;
- события фронтенда (analytics_events);
- вопросы ассистенту (только факт и длина, без текста).
Каждый просмотр и выгрузка — запись в журнал сотрудников (admin_audit_log).
"""
import csv
import io
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.users_admin import mask_email
from app.core import action_titles as T
from app.core.admin import Staff, audit, require_permission
from app.core.device import device_text
from app.db.session import get_db
from app.models.analytics import AnalyticsEvent, UserAction
from app.models.assistant import ChatMessage, ChatSession
from app.models.practice import PracticeAttempt
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

router = APIRouter(prefix="/admin/actions", tags=["admin"])
can_read = require_permission("actions.read")

Kind = Literal["all", "answer", "action", "event", "practice", "assistant"]

ROUTE_TITLES = {
    "/api/v1/assistant/chat": "Вопрос ассистенту",
    "/api/v1/auth/logout": "Выход",
    "/api/v1/auth/password-reset/confirm": "Новый пароль",
    "/api/v1/classes": "Создан класс",
    "/api/v1/classes/join": "Вступил в класс",
    "/api/v1/classes/{class_id}": "Удалён класс",
    "/api/v1/classes/{class_id}/assignments": "Задание классу",
    "/api/v1/classes/{class_id}/challenge": "Вызов классу",
    "/api/v1/classes/{class_id}/code": "Новый код класса",
    "/api/v1/classes/{class_id}/members/{member_id}": "Ученик убран из класса",
    "/api/v1/classes/{class_id}/membership": "Вышел из класса",
    "/api/v1/daily/answer": "Ответ: задание дня",
    "/api/v1/diagnostics/answer": "Ответ: диагностика",
    "/api/v1/diagnostics/start": "Начал диагностику",
    "/api/v1/diagnostics/{session_id}/finalize": "Завершил диагностику",
    "/api/v1/feedback": "Сообщение команде",
    "/api/v1/lessons": "Начал занятие",
    "/api/v1/lessons/{lesson_id}/action": "Действие в занятии",
    "/api/v1/lessons/{lesson_id}/answer": "Ответ: занятие",
    "/api/v1/lessons/{lesson_id}/finish": "Завершил занятие",
    "/api/v1/mistakes/{mistake_id}/review": "Разбор ошибки",
    "/api/v1/mistakes/{mistake_id}/answer": "Ответ: журнал ошибок",
    "/api/v1/oge/answer": "Ответ: вариант ОГЭ",
    "/api/v1/oge/grade": "Проверка части 2",
    "/api/v1/oge/hint": "Подсказка: вариант ОГЭ",
    "/api/v1/oge/together": "«Решим вместе»",
    "/api/v1/oge/variants": "Начал вариант ОГЭ",
    "/api/v1/oge/variants/{variant_id}/finish": "Завершил вариант ОГЭ",
    "/api/v1/oge/variants/{variant_id}/solution": "Открыл решение: вариант ОГЭ",
    "/api/v1/parent": "Родитель: подключение",
    "/api/v1/parent/confirm": "Родитель подтвердил",
    "/api/v1/parent/unsubscribe": "Родитель отписался",
    "/api/v1/placement": "Начал входную проверку",
    "/api/v1/placement/{placement_id}/answer": "Ответ: входная проверка",
    "/api/v1/placement/{placement_id}/finish": "Завершил входную проверку",
    "/api/v1/practice/6/blitz": "Быстрая проверка №6",
    "/api/v1/practice/{number}/check": "Ответ: практика",
    "/api/v1/practice/{number}/hint": "Подсказка: практика",
    "/api/v1/practice/{number}/ask": "Спросил ИИ: практика",
    "/api/v1/topic-lessons": "Открыл урок",
    "/api/v1/topic-lessons/{id}/check": "Ответ: урок",
    "/api/v1/topic-lessons/{id}/hint": "Подсказка: урок",
    "/api/v1/topic-lessons/{id}/ask": "Спросил ИИ: урок",
    "/api/v1/topic-lessons/{id}/position": "Следующий шаг урока",
    "/api/v1/topic-lessons/{id}/abandon": "Оставил урок",
    "/api/v1/topic-lessons/{id}/finish": "Закончил урок",
    "/api/v1/practice/{number}/next": "Новое задание: практика",
    "/api/v1/progress/achievements/seen": "Просмотрел награды",
    "/api/v1/progress/goal": "Изменил цель",
    "/api/v1/progress/rhythm/pauses": "Поставил паузу",
    "/api/v1/progress/rhythm/pauses/{pause_id}": "Снял паузу",
    "/api/v1/progress/settings": "Изменил настройки",
    "/api/v1/quiz": "Начал быструю проверку",
    "/api/v1/quiz/{quiz_id}/answer": "Ответ: быстрая проверка",
    "/api/v1/quiz/{quiz_id}/claim": "Сохранил результат проверки",
    "/api/v1/referral/claim": "Пришёл по приглашению",
    "/api/v1/reminders": "Настройки напоминаний",
    "/api/v1/skills/answer": "Ответ: навыки",
    "/api/v1/staff/invite/accept": "Принял приглашение в команду",
    "/api/v1/trainer/submit": "Ответ: тренажёр",
}
# Принятые ответы видны подробнее своими строками (попытка с заданием, ответом и вердиктом) — действие не дублируем.
# Непринятый ответ (код ≥ 400) попытки не оставил: его показываем действием — с тем, что ввёл ученик, и причиной.
ANSWER_ROUTES = {"/api/v1/practice/{number}/check", "/api/v1/topic-lessons/{id}/check", "/api/v1/trainer/submit", "/api/v1/daily/answer",
                 "/api/v1/oge/answer", "/api/v1/skills/answer", "/api/v1/lessons/{lesson_id}/answer",
                 "/api/v1/placement/{placement_id}/answer", "/api/v1/mistakes/{mistake_id}/answer"}
CHAT_ROUTE = "/api/v1/assistant/chat"     # вопрос ассистенту — своей строкой (без текста)

ASSESSMENT = {"correct": "верно", "partial": "частично", "incorrect": "неверно", "skipped": "пропущено"}


class ActionEntry(BaseModel):
    at: datetime
    user_id: uuid.UUID | None
    user: str | None
    group: str | None = None     # группа эксперимента: full | control (docs/product/experiment-groups.md)
    kind: str
    title: str
    details: str
    device: str | None = None    # только у действий, которые записал сервер


def _window(since: date | None, until: date | None) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(since, time.min, timezone.utc) if since else None
    end = datetime.combine(until + timedelta(days=1), time.min, timezone.utc) if until else None
    return start, end


def _bounded(query, column, user_column, user_id, start, end, limit):
    if user_id:
        query = query.where(user_column == user_id)
    if start:
        query = query.where(column >= start)
    if end:
        query = query.where(column < end)
    return query.order_by(column.desc()).limit(limit)


def _action_line(a: UserAction) -> tuple[str, str]:
    title = ROUTE_TITLES.get(a.route, f"{a.method} {a.route}")
    params = dict(a.params or {})
    params.pop("device", None)        # отдельным полем ленты
    answer, error = params.pop("answer", None), params.pop("error", None)
    # id из адреса (занятия, сессии, паузы) читать человеку незачем — они остаются в выгрузке user_actions
    parts = [f"№{v}" if k == "number" else f"{k}={v}" for k, v in params.items() if not k.endswith("_id")]
    if a.status >= 400:
        if a.route in ANSWER_ROUTES or answer is not None:
            title = f"Ответ не принят · {title.removeprefix('Ответ: ')}"
        if answer is not None:
            parts.append(f"ввёл «{answer}»")
        parts.append(f"{T.status_text(a.status)} (код {a.status})" + (f": {error}" if error else ""))
    if a.duration_ms >= 3000:
        parts.append(f"долго: {a.duration_ms / 1000:.1f} с")
    return title, " · ".join(parts)


def _verdict(correct: bool | None) -> str:
    return {True: "верно", False: "неверно", None: "без проверки"}[correct]


async def _task_answers(db: AsyncSession, user_id, start, end, limit) -> list[tuple]:
    query = (select(TaskAttempt, TrainerTask.oge_number, TrainerTask.topic, TrainerTask.question,
                    TrainerTask.correct_answer)
             .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id))
    rows = []
    for a, number, topic, question, correct in (await db.execute(_bounded(
            query, TaskAttempt.created_at, TaskAttempt.user_id, user_id, start, end, limit))).all():
        where = T.BLOCK_TITLES.get(a.session_block, a.session_block or "Тренажёр")
        if a.session_block == "oge" and a.session_id:
            where = "Вариант ОГЭ"
        task = " ".join(x for x in (f"№{number}" if number else "", topic or "") if x)
        answer = "«не знаю»" if a.submitted_answer == "не знаю" else f"ответ «{a.submitted_answer[:80]}»"
        details = " · ".join(x for x in (f"«{T.task_snippet(question)}»", answer, f"эталон «{correct[:60]}»",
                                         _verdict(a.is_correct)) if x)
        rows.append((a.created_at, a.user_id, "answer", f"{where} · {task}" if task else where, details))
    return rows


async def _placement_answers(db: AsyncSession, user_id, start, end, limit) -> list[tuple]:
    """Ответы входной проверки по номерам ОГЭ: лежат в её сессии (вердикт — у её движка, в итоге проверки)."""
    query = select(LearningSession).where(LearningSession.mode == "placement")
    if end:
        query = query.where(LearningSession.started_at < end)
    if start:
        query = query.where(or_(LearningSession.finished_at.is_(None), LearningSession.finished_at >= start))
    if user_id:
        query = query.where(LearningSession.user_id == user_id)
    rows = []
    for s in (await db.scalars(query.order_by(LearningSession.started_at.desc()).limit(limit))).all():
        if (s.plan or {}).get("engine") != "oge":
            continue        # прежняя диагностика пишет обычные попытки — они уже в ленте
        for a in s.plan.get("answers", []):
            try:
                at = datetime.fromisoformat(a["at"])
            except (KeyError, TypeError, ValueError):
                continue
            if (start and at < start) or (end and at >= end):
                continue
            typed = a.get("typed", a.get("answer")) or ""
            kind = "задание ОГЭ" if str(a.get("question_id", "")).startswith("oge:") else "лёгкое задание-проба"
            number = f" · №{a['number']}" if a.get("number") else ""
            details = (f"ответ «{typed[:80]}»" if typed else "«не знаю»") + f" · {kind}"
            if a.get("answer") and a.get("answer") != typed:
                details += f" · проверке ушло «{a['answer'][:60]}»"
            rows.append((at, s.user_id, "answer", f"Входная проверка{number}", details + " · вердикт — в итоге проверки"))
    return rows


async def collect(db: AsyncSession, user_id: uuid.UUID | None, kind: str, since: date | None, until: date | None,
                  limit: int) -> list[ActionEntry]:
    start, end = _window(since, until)
    rows: list[tuple] = []   # (время, user_id, вид, заголовок, подробности[, устройство])
    if kind in ("all", "answer"):
        rows += await _task_answers(db, user_id, start, end, limit)
        rows += await _placement_answers(db, user_id, start, end, limit)
    if kind in ("all", "action"):
        query = select(UserAction)
        if kind == "all":
            query = query.where(UserAction.route != CHAT_ROUTE, or_(
                UserAction.route.not_in(ANSWER_ROUTES), and_(UserAction.route.in_(ANSWER_ROUTES), UserAction.status >= 400)))
        for a in (await db.scalars(_bounded(query, UserAction.created_at, UserAction.user_id, user_id,
                                            start, end, limit))).all():
            rows.append((a.created_at, a.user_id, "action", *_action_line(a), device_text((a.params or {}).get("device"))))
    if kind in ("all", "event"):
        query = select(AnalyticsEvent).where(AnalyticsEvent.user_id.is_not(None))
        if kind == "all":
            query = query.where(AnalyticsEvent.event_name.not_in(T.DUPLICATED_BY_ANSWERS))
        for e in (await db.scalars(_bounded(query, AnalyticsEvent.occurred_at, AnalyticsEvent.user_id, user_id,
                                            start, end, limit))).all():
            rows.append((e.occurred_at, e.user_id, "event", *T.event_line(e.event_name, e.page, e.properties)))
    if kind in ("all", "practice"):
        for p in (await db.scalars(_bounded(select(PracticeAttempt), PracticeAttempt.created_at,
                                            PracticeAttempt.user_id, user_id, start, end, limit))).all():
            branch = f", ветка {p.branch}" if p.branch else ""
            title = (f"Урок №{p.number}" if p.session_block == "topic" else f"Занятие «Пути» №{p.number} · {T.LESSON_STAGES.get(p.session_block, p.session_block)}"
                     if p.session_id and p.session_block != "daily"
                     else f"{T.LESSON_STAGES[p.session_block].capitalize()} №{p.number}" if p.session_block in ("daily", "journal")
                     else f"Практика №{p.number}{branch}")
            task = f"«{T.task_snippet(p.task_text)}» · " if p.task_text else ""
            rows.append((p.created_at, p.user_id, "practice", title,
                         f"{task}ответ «{p.answer[:80]}» — {ASSESSMENT.get(p.assessment, p.assessment)}"
                         f"{', после подсказки' if p.assisted else ''}"))
    if kind in ("all", "assistant"):
        query = (select(ChatMessage.created_at, ChatSession.user_id, ChatSession.subject,
                        func.length(ChatMessage.content))
                 .join(ChatSession, ChatSession.id == ChatMessage.session_id).where(ChatMessage.role == "user"))
        for at, uid, subject, length in (await db.execute(_bounded(query, ChatMessage.created_at, ChatSession.user_id,
                                                                   user_id, start, end, limit))).all():
            rows.append((at, uid, "assistant", "Вопрос ассистенту", f"{subject}, {length} символов (текст не показываем)"))

    rows.sort(key=lambda r: r[0], reverse=True)
    rows = rows[:limit]
    ids = {r[1] for r in rows if r[1]}
    people = {uid: (email, group) for uid, email, group in (await db.execute(
        select(User.id, User.email, User.experiment_group).where(User.id.in_(ids)))).all()} if ids else {}
    return [ActionEntry(at=at, user_id=uid, user=mask_email(people.get(uid, (None, None))[0]),
                        group=people.get(uid, (None, None))[1], kind=k, title=title, details=details,
                        device=device[0] if device else None)
            for at, uid, k, title, details, *device in rows]


@router.get("", response_model=list[ActionEntry])
async def actions(user_id: uuid.UUID | None = None, kind: Kind = "all", since: date | None = None,
                  until: date | None = None, limit: int = Query(300, ge=1, le=2000),
                  staff: Staff = Depends(can_read), db: AsyncSession = Depends(get_db)):
    entries = await collect(db, user_id, kind, since, until, limit)
    audit(db, staff, "actions.view", "user" if user_id else None, user_id,
          {"kind": kind, "since": str(since) if since else None, "until": str(until) if until else None})
    await db.commit()
    return entries


@router.get("/export.csv")
async def export_actions(user_id: uuid.UUID | None = None, kind: Kind = "all", since: date | None = None,
                         until: date | None = None, limit: int = Query(5000, ge=1, le=20000),
                         staff: Staff = Depends(can_read), db: AsyncSession = Depends(get_db)):
    entries = await collect(db, user_id, kind, since, until, limit)
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Когда (UTC)", "Ученик", "id ученика", "Группа", "Вид", "Действие", "Подробности",
                     "Устройство"])
    for e in entries:
        writer.writerow([e.at.isoformat(timespec="seconds"), e.user or "", e.user_id or "", e.group or "", e.kind,
                         e.title, e.details, e.device or ""])
    audit(db, staff, "actions.export", "user" if user_id else None, user_id, {"kind": kind, "rows": len(entries)})
    await db.commit()
    # BOM — чтобы Excel сразу открыл кириллицу
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="axiom-actions.csv"'})
