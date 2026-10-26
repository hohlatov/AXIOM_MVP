"""
Проверяет, что удаление пользователя больше не падает на FK-констрейнтах
(technical-debt.md, H5 — 152-ФЗ, право на удаление). Нет отдельного API-
эндпоинта для удаления аккаунта — это чисто схемный гарант на уровне БД,
поэтому тест работает напрямую через сессию SQLAlchemy, а не через client.
"""
import uuid
from datetime import date

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models.analytics import AnalyticsEvent
from app.models.assistant import ChatMessage, ChatSession
from app.models.diagnostics import DiagnosticAnswer, DiagnosticSession
from app.models.feedback import Feedback
from app.models.knowledge import KnowledgeState
from app.models.practice import PracticeAttempt, PracticeState
from app.models.progress import Mistake, XpEvent
from app.models.session import LearningSession, RhythmPause
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User


async def test_deleting_user_cascades_through_all_personal_data():
    async with AsyncSessionLocal() as db:
        user = User(email="cascade_unit@example.com", password_hash=hash_password("x"), grade=9,
                    parental_consent_given=True)
        db.add(user)
        await db.flush()
        user_id = user.id

        chat_session = ChatSession(user_id=user_id, subject="math")
        db.add(chat_session)
        await db.flush()
        db.add(ChatMessage(session_id=chat_session.id, role="user", content="привет"))

        diag_session = DiagnosticSession(user_id=user_id, subject="math", status="in_progress")
        db.add(diag_session)
        await db.flush()
        db.add(DiagnosticAnswer(session_id=diag_session.id, item_id="mock-1", answer="4"))

        task = (await db.scalars(select(TrainerTask).limit(1))).first()
        learning_session = LearningSession(user_id=user_id, subject="math", plan={}, skills_before={},
                                           counted=True, counted_local_date=date(2026, 9, 14))
        db.add(learning_session)
        db.add(RhythmPause(user_id=user_id, start_date=date(2026, 9, 20), end_date=date(2026, 9, 22)))
        await db.flush()
        attempt = TaskAttempt(id=uuid.uuid4(), user_id=user_id, task_id=task.id,
                              submitted_answer="4", is_correct=True, session_id=learning_session.id)
        db.add(attempt)
        await db.flush()
        db.add(XpEvent(user_id=user_id, amount=15, reason="correct_answer", attempt_id=attempt.id))
        db.add(Mistake(user_id=user_id, task_id=task.id, subject="math", topic=task.topic, status="open",
                       submitted_answer="5", attempt_id=attempt.id))
        db.add(KnowledgeState(user_id=user_id, subject="math", topic=task.topic, ability_score=1.0, attempts_count=1))
        db.add(Feedback(user_id=user_id, message="тест"))
        db.add(PracticeState(user_id=user_id, number=7, branch="", receipts=["r"], previous_ids=["c"]))
        db.add(PracticeAttempt(user_id=user_id, number=7, task_id="c", answer="4", assessment="correct"))
        event = AnalyticsEvent(
            anonymous_id="unit-test-anon", user_id=user_id, event_name="dashboard_viewed",
            properties={}, occurred_at=diag_session.started_at,
        )
        db.add(event)
        await db.commit()
        event_id = event.id

        # Само удаление не должно бросить IntegrityError/ForeignKeyViolationError —
        # раньше это было ровно то, что делало "право на удаление" невозможным.
        await db.delete(user)
        await db.commit()

    async with AsyncSessionLocal() as db:
        assert await db.get(ChatSession, chat_session.id) is None
        assert await db.scalar(select(ChatMessage).where(ChatMessage.session_id == chat_session.id)) is None
        assert await db.get(DiagnosticSession, diag_session.id) is None
        assert await db.scalar(
            select(DiagnosticAnswer).where(DiagnosticAnswer.session_id == diag_session.id)
        ) is None
        assert await db.scalar(select(TaskAttempt).where(TaskAttempt.user_id == user_id)) is None
        assert await db.scalar(select(KnowledgeState).where(KnowledgeState.user_id == user_id)) is None
        assert await db.scalar(select(Feedback).where(Feedback.user_id == user_id)) is None
        assert await db.scalar(select(XpEvent).where(XpEvent.user_id == user_id)) is None
        assert await db.scalar(select(Mistake).where(Mistake.user_id == user_id)) is None
        assert await db.scalar(select(LearningSession).where(LearningSession.user_id == user_id)) is None
        assert await db.scalar(select(RhythmPause).where(RhythmPause.user_id == user_id)) is None
        assert await db.scalar(select(PracticeState).where(PracticeState.user_id == user_id)) is None
        assert await db.scalar(select(PracticeAttempt).where(PracticeAttempt.user_id == user_id)) is None

        # analytics_events — SET NULL, не CASCADE: событие остаётся для агрегатной
        # статистики, но привязка к удалённому человеку пропадает.
        surviving_event = await db.get(AnalyticsEvent, event_id)
        assert surviving_event is not None
        assert surviving_event.user_id is None
