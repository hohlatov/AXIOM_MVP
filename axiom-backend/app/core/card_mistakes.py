"""
Журнал ошибок по карточкам занятий «Пути» (движок Валентины, app/core/lesson_cards.py).

Карточки живут в её сервисе, поэтому запись журнала хранит саму карточку, номер ОГЭ и навык. Правила:
- одна открытая ошибка на навык: слабое занятие не заваливает журнал десятком записей об одном и том же;
- закрывает её другая карточка того же навыка, решённая с первой попытки и без подсказки, не раньше следующего
  календарного дня ученика; ошибся в навыке снова — день отсчитывается заново (то же правило дня, что у заданий нашего банка — app/api/v1/progress.py);
- карточка, решение которой ученик видел примером, заданием не выдаётся и ошибку не закрывает;
- похожую карточку выбирает её движок, без языковой модели.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.practice import _task_out as card_out
from app.core import ai_client, lesson_cards
from app.core import progress as rules
from app.models.practice import PracticeAttempt
from app.models.progress import Mistake, XpEvent
from app.models.session import LearningSession
from app.models.user import User

ANSWER_CHARS = 255          # длина mistakes.submitted_answer


def fixable_before(user: User, now: datetime) -> datetime:
    """Ошибку закрывает верный ответ не раньше следующего дня: сегодня по часам ученика — ещё не «через день»."""
    return rules.local_day_start(now, rules.resolve_timezone(user.timezone))


def issued(mistake: Mistake) -> dict | None:
    """Выданная похожая карточка, на которую ещё не ответили: {"card": …, "ctx": …, "shown": […]}."""
    return mistake.repeat_card if (mistake.repeat_card or {}).get("card") else None


async def waiting_cards(db: AsyncSession, user: User, number: int) -> list[str]:
    """Похожие карточки номера, которые уже выданы и ждут ответа в журнале или сегодняшней «Пятиминутке». В наборе
    карточка остаётся, даже если ошибку уже закрыла другая."""
    ids = [m.repeat_card["card"]["id"] for m in (await db.scalars(select(Mistake).where(
        Mistake.user_id == user.id, Mistake.number == number, Mistake.skill_id.is_not(None),
        Mistake.status != "fixed"))).all() if issued(m)]
    today = fixable_before(user, datetime.now(timezone.utc)).date().isoformat()
    plan = await db.scalar(select(LearningSession.plan).where(
        LearningSession.user_id == user.id, LearningSession.mode == "daily", LearningSession.status == "active",
        LearningSession.plan["date"].astext == today).limit(1)) or {}
    ids += [key for key, c in plan.get("cards", {}).items() if c["number"] == number and key not in plan.get("answers", {})]
    return list(dict.fromkeys(ids))


async def remember_shown(db: AsyncSession, user: User, number: int, skill_id: str, card_id: str) -> None:
    """Занятие показало решение карточки: открытую ошибку навыка она уже не закроет и похожей не станет."""
    mistake = await db.scalar(select(Mistake).where(
        Mistake.user_id == user.id, Mistake.number == number, Mistake.skill_id == skill_id, Mistake.status != "fixed",
    ).with_for_update().execution_options(populate_existing=True))
    if mistake:
        issue(mistake, issued(mistake), [card_id])


async def _in_lesson(db: AsyncSession, user: User) -> list[str]:
    """Карточка, которая сейчас открыта в незаконченном занятии."""
    plans = (await db.scalars(select(LearningSession.plan).where(
        LearningSession.user_id == user.id, LearningSession.status == "active",
        LearningSession.mode.in_(("lesson", "review"))))).all()
    return [p["pending"]["task_id"] for p in plans if (p or {}).get("pending")]


def _shown(mistake: Mistake) -> list[str]:
    return (mistake.repeat_card or {}).get("shown") or []


def issue(mistake: Mistake, given: dict | None, shown: list[str] = ()) -> None:
    """Запомнить выданную карточку (None — убрать) и показанные решения."""
    mistake.repeat_card = {"card": given and given["card"], "ctx": given and given["ctx"],
                           "shown": list(dict.fromkeys([*_shown(mistake), *shown]))[-lesson_cards.MAX_SEEN:]}


async def open_mistake(db: AsyncSession, user: User, attempt: PracticeAttempt, card: dict, subject: str, topic: str,
                       now: datetime, shown: list[str] = ()) -> uuid.UUID | None:
    """Записать ошибку. По навыку уже есть открытая — возвращаем её, а «завтра» отсчитываем заново. attempt уже добавлен
    в сессию. shown — карточки занятия, среди них примеры с решением."""
    if not attempt.skill_id:
        return None
    await db.flush()        # запись журнала ссылается на попытку
    created = await db.scalar(insert(Mistake).values(
        id=uuid.uuid4(), user_id=user.id, subject=subject, topic=topic, status="open", number=attempt.number,
        skill_id=attempt.skill_id, card=card, submitted_answer=attempt.answer[:ANSWER_CHARS],
        repeat_card={"card": None, "ctx": None, "shown": list(shown)}, practice_attempt_id=attempt.id, created_at=now,
    ).on_conflict_do_nothing(index_elements=["user_id", "number", "skill_id"],
                             index_where=text("status <> 'fixed' AND skill_id IS NOT NULL")).returning(Mistake.id))
    if created:
        return created
    existing = await db.scalar(select(Mistake).where(
        Mistake.user_id == user.id, Mistake.number == attempt.number, Mistake.skill_id == attempt.skill_id,
        Mistake.status != "fixed").with_for_update().execution_options(populate_existing=True))
    if existing is None:
        return None
    existing.last_wrong_at = now
    issue(existing, issued(existing), shown)
    return existing.id


def ripe(user: User, now: datetime):
    """Условие запроса: последняя ошибка навыка сделана раньше сегодняшнего дня ученика."""
    return func.coalesce(Mistake.last_wrong_at, Mistake.created_at) < fixable_before(user, now)


async def close_mistake(db: AsyncSession, user: User, attempt: PracticeAttempt, now: datetime, daily: float,
                        ) -> tuple[int, int]:
    """Верный ответ на карточку: (закрыто ошибок, XP за исправление). attempt уже добавлен в сессию."""
    if attempt.assessment != "correct" or attempt.assisted or not attempt.skill_id:
        return 0, 0
    await db.flush()
    mistake = await db.scalar(select(Mistake).where(
        Mistake.user_id == user.id, Mistake.number == attempt.number, Mistake.skill_id == attempt.skill_id,
        Mistake.status != "fixed", ripe(user, now),
    ).with_for_update().execution_options(populate_existing=True))
    if mistake is None or attempt.task_id in (mistake.card["id"], *_shown(mistake)):
        return 0, 0
    # после ошибки эту карточку уже решали: разбор видел — верный ответ теперь память, а не понимание
    seen = await db.scalar(select(PracticeAttempt.id).where(
        PracticeAttempt.user_id == user.id, PracticeAttempt.task_id == attempt.task_id, PracticeAttempt.id != attempt.id,
        PracticeAttempt.created_at >= mistake.created_at).limit(1))
    if seen:
        return 0, 0
    mistake.status, mistake.fixed_at, mistake.fixed_by_practice_attempt_id = "fixed", now, attempt.id
    mistake.repeat_card = None
    xp = round(rules.XP_MISTAKE_FIXED * daily)
    if xp:
        db.add(XpEvent(user_id=user.id, amount=xp, reason="mistake_fixed", session_id=attempt.session_id))
    return 1, xp


async def explain(mistake: Mistake) -> tuple[dict | None, dict | None]:
    """(правило навыка с шагами, разобранный пример). Пример не бывает карточкой, которую ученик ещё решает.
    Сбой сервиса — AIServiceError."""
    current = issued(mistake)
    solving = current["card"]["id"] if current else None
    data = await ai_client.practice("lesson_explain", {
        "number": mistake.number, "skill_id": mistake.skill_id, "seen": [x for x in (mistake.card["id"], solving) if x]})
    worked = data.get("worked") if isinstance(data.get("worked"), dict) and data["worked"].get("id") else None
    if worked and worked["id"] == solving:       # seen у движка — пожелание, а не запрет
        worked = None
    return data.get("theory"), worked


async def pick_repeat(db: AsyncSession, user: User, mistake: Mistake, shown: list[str] = ()) -> dict | None:
    """Похожая карточка: {"card": …, "ctx": …}. Выданная и не решённая отдаётся снова — она одна на журнал и
    «Пятиминутку». Запись не меняет: её сохраняет store_repeat под блокировкой. Сбой сервиса — AIServiceError."""
    since = (await db.scalars(select(PracticeAttempt.task_id).where(
        PracticeAttempt.user_id == user.id, PracticeAttempt.number == mistake.number,
        PracticeAttempt.skill_id == mistake.skill_id, PracticeAttempt.created_at >= mistake.created_at))).all()
    banned = {mistake.card["id"], *since, *_shown(mistake), *shown}
    current = issued(mistake)
    if current and current["card"]["id"] not in banned:
        return current
    ever = (await db.scalars(select(PracticeAttempt.task_id).where(
        PracticeAttempt.user_id == user.id, PracticeAttempt.number == mistake.number,
        PracticeAttempt.skill_id == mistake.skill_id)
        .order_by(PracticeAttempt.created_at.desc()).limit(lesson_cards.MAX_SEEN))).all()
    ever = [*ever, *await _in_lesson(db, user)]
    # сначала — карточка, которой ученик не видел никогда; кончились — та, что была до ошибки
    for seen in (list(dict.fromkeys([*ever, *banned]))[-lesson_cards.MAX_SEEN:], sorted(banned)[-lesson_cards.MAX_SEEN:]):
        raw = (await ai_client.practice("lesson_card", {
            "number": mistake.number, "skill_id": mistake.skill_id, "level": int(mistake.card.get("difficulty") or 1),
            "related": "none", "lesson_id": mistake.id.hex[:20], "seen": seen})).get("task")
        if isinstance(raw, dict) and raw.get("id"):
            return {"card": card_out(raw), "ctx": raw.get("context_token")}
    return None


async def store_repeat(db: AsyncSession, mistake: Mistake, before: dict | None, given: dict | None,
                       shown: list[str] = ()) -> dict | None:
    """Сохранить выданную карточку. Пока ходили в сервис, ошибку могли закрыть или выдать карточку в другой вкладке —
    тогда верим базе. before — issued(mistake) до похода в сервис. Возвращает карточку для ученика."""
    await db.refresh(mistake, with_for_update=True)
    if mistake.status == "fixed":
        return None
    now = issued(mistake)
    if (now and now["card"]["id"]) != (before and before["card"]["id"]):
        given = now
    if given and given["card"]["id"] in shown:
        given = None
    issue(mistake, given, shown)
    return issued(mistake)
