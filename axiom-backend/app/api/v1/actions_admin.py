"""Журнал действий учеников в админке (docs/security/user-action-log.md). Только владелец (право actions.read).

Одна лента из четырёх источников: действия, которые записал сервер (user_actions), события фронтенда
(analytics_events), попытки практики (practice_attempts — с ответом и вердиктом) и вопросы ассистенту (только факт и
длина, без текста). Каждый просмотр и выгрузка — запись в журнал сотрудников (admin_audit_log).
"""
import csv
import io
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.users_admin import mask_email
from app.core.admin import Staff, audit, require_permission
from app.db.session import get_db
from app.models.analytics import AnalyticsEvent, UserAction
from app.models.assistant import ChatMessage, ChatSession
from app.models.practice import PracticeAttempt
from app.models.user import User

router = APIRouter(prefix="/admin/actions", tags=["admin"])
can_read = require_permission("actions.read")

Kind = Literal["all", "action", "event", "practice", "assistant"]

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
    "/api/v1/oge/answer": "Ответ: вариант ОГЭ",
    "/api/v1/oge/grade": "Проверка части 2",
    "/api/v1/oge/hint": "Подсказка: вариант ОГЭ",
    "/api/v1/oge/together": "«Решим вместе»",
    "/api/v1/oge/variants": "Начал вариант ОГЭ",
    "/api/v1/oge/variants/{variant_id}/finish": "Завершил вариант ОГЭ",
    "/api/v1/parent": "Родитель: подключение",
    "/api/v1/parent/confirm": "Родитель подтвердил",
    "/api/v1/parent/unsubscribe": "Родитель отписался",
    "/api/v1/placement": "Начал входную проверку",
    "/api/v1/placement/{placement_id}/answer": "Ответ: входная проверка",
    "/api/v1/placement/{placement_id}/finish": "Завершил входную проверку",
    "/api/v1/practice/6/blitz": "Быстрая проверка №6",
    "/api/v1/practice/{number}/check": "Ответ: практика",
    "/api/v1/practice/{number}/hint": "Подсказка: практика",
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
# Эти действия в ленте показаны подробнее своими источниками (попытка с ответом, вопрос ассистенту) — без дублей
COVERED = {"/api/v1/practice/{number}/check", "/api/v1/assistant/chat"}

ASSESSMENT = {"correct": "верно", "partial": "частично", "incorrect": "неверно", "skipped": "пропущено"}


class ActionEntry(BaseModel):
    at: datetime
    user_id: uuid.UUID | None
    user: str | None
    group: str | None = None     # группа эксперимента: full | control (docs/product/experiment-groups.md)
    kind: str
    title: str
    details: str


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


def _short(properties: dict) -> str:
    return ", ".join(f"{k}={str(v)[:60]}" for k, v in list((properties or {}).items())[:6])


async def collect(db: AsyncSession, user_id: uuid.UUID | None, kind: str, since: date | None, until: date | None,
                  limit: int) -> list[ActionEntry]:
    start, end = _window(since, until)
    rows: list[tuple] = []   # (время, user_id, вид, заголовок, подробности)
    if kind in ("all", "action"):
        query = select(UserAction)
        if kind == "all":
            query = query.where(UserAction.route.not_in(COVERED))
        for a in (await db.scalars(_bounded(query, UserAction.created_at, UserAction.user_id, user_id,
                                            start, end, limit))).all():
            extra = ", ".join(f"{k}={v}" for k, v in (a.params or {}).items())
            rows.append((a.created_at, a.user_id, "action", ROUTE_TITLES.get(a.route, f"{a.method} {a.route}"),
                         f"{extra + ' · ' if extra else ''}код {a.status}, {a.duration_ms} мс"))
    if kind in ("all", "event"):
        query = select(AnalyticsEvent).where(AnalyticsEvent.user_id.is_not(None))
        for e in (await db.scalars(_bounded(query, AnalyticsEvent.occurred_at, AnalyticsEvent.user_id, user_id,
                                            start, end, limit))).all():
            rows.append((e.occurred_at, e.user_id, "event", e.event_name,
                         " · ".join(x for x in (e.page or "", _short(e.properties)) if x)))
    if kind in ("all", "practice"):
        for p in (await db.scalars(_bounded(select(PracticeAttempt), PracticeAttempt.created_at,
                                            PracticeAttempt.user_id, user_id, start, end, limit))).all():
            branch = f", ветка {p.branch}" if p.branch else ""
            title = (f"Занятие по карточкам №{p.number}, этап {p.session_block}" if p.session_id
                     else f"Практика №{p.number}{branch}")
            rows.append((p.created_at, p.user_id, "practice", title,
                         f"ответ «{p.answer[:80]}» — {ASSESSMENT.get(p.assessment, p.assessment)}"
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
                        group=people.get(uid, (None, None))[1], kind=k, title=title, details=details)
            for at, uid, k, title, details in rows]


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
    writer.writerow(["Когда (UTC)", "Ученик", "id ученика", "Группа", "Вид", "Действие", "Подробности"])
    for e in entries:
        writer.writerow([e.at.isoformat(timespec="seconds"), e.user or "", e.user_id or "", e.group or "", e.kind,
                         e.title, e.details])
    audit(db, staff, "actions.export", "user" if user_id else None, user_id, {"kind": kind, "rows": len(entries)})
    await db.commit()
    # BOM — чтобы Excel сразу открыл кириллицу
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="axiom-actions.csv"'})
