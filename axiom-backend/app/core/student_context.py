"""
Контекст ученика для ИИ-репетитора: то, что делает AXIOM не «просто чатом». Берём только то, что уже есть в данных платформы:
слабые темы из knowledge_state и незакрытые ошибки.

Что уходит во внешний сервис (и дальше провайдеру LLM): названия тем и тексты
заданий из нашего банка. Не уходят: id/email/имя ученика, дата рождения.
Ответ ученика на задание — свободный текст ребёнка, поэтому он обрезан и
нужен только как «ответил X».
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeState
from app.models.progress import Mistake
from app.models.trainer import TrainerTask
from app.models.user import User

WEAK_BELOW = 0.6       # ability_score ниже — тема считается слабой (стартовая гипотеза)
MIN_ATTEMPTS = 2       # по одной попытке слабой темой не называем
MAX_WEAK = 3
MAX_MISTAKES = 3
ANSWER_CHARS = 40
QUESTION_CHARS = 160


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def build_student_context(db: AsyncSession, user: User, subject: str) -> dict:
    weak = (await db.scalars(
        select(KnowledgeState.topic)
        .where(KnowledgeState.user_id == user.id, KnowledgeState.subject == subject,
               KnowledgeState.ability_score < WEAK_BELOW, KnowledgeState.attempts_count >= MIN_ATTEMPTS)
        .order_by(KnowledgeState.ability_score)
        .limit(MAX_WEAK)
    )).all()

    rows = (await db.execute(
        select(Mistake.submitted_answer, func.coalesce(TrainerTask.question, Mistake.card["statement"].astext), Mistake.topic)
        .outerjoin(TrainerTask, TrainerTask.id == Mistake.task_id)
        .where(Mistake.user_id == user.id, Mistake.subject == subject, Mistake.status != "fixed")
        .order_by(Mistake.created_at.desc())
        .limit(MAX_MISTAKES)
    )).all()

    return {
        "weak_topics": list(weak),
        "recent_mistakes": [
            f"{topic}: «{_clip(question, QUESTION_CHARS)}», ответил «{_clip(answer, ANSWER_CHARS)}»"
            for answer, question, topic in rows
        ],
    }
