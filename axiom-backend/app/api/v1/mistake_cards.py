"""
Похожая карточка после ошибки в занятии «Пути»: ответ из журнала ошибок и из «Пятиминутки».

Карточку проверяет движок Валентины (app/api/v1/practice.engine_check), попытку, XP и закрытие ошибки пишем мы.
Правила закрытия — app/core/card_mistakes.py.
"""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.practice import _lesson as practice_lesson_out, attempt_row, engine_check
from app.api.v1.progress import active_seconds_today, card_answer_xp, xp_total
from app.api.v1.trainer import update_topic_knowledge
from app.core import card_mistakes
from app.core import progress as rules
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.progress import Mistake
from app.models.session import LearningSession
from app.models.user import User
from app.schemas.progress import CardAnswerIn, CardAnswerOut

router = APIRouter(tags=["progress"])
CHANGED = "Это задание уже сменилось. Открой разбор ещё раз."


async def check_card(user: User, given: dict, answer: str) -> tuple[dict, str] | None:
    """Проверка выданной карточки её движком. None — карточку сняли из банка: ответить на неё уже нельзя.
    Уточнение записи (answer_ambiguous) и недоступность сервиса — исключением, как в тренажёре."""
    try:
        return await engine_check(user, given["card"], given.get("ctx"), None, answer)
    except HTTPException as e:
        if e.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY and answer.strip() and isinstance(e.detail, str):
            return None
        raise


async def record_card_answer(db: AsyncSession, user: User, mistake: Mistake, card: dict, data: dict, assessment: str,
                             answer: str, block: str, session_id: uuid.UUID | None = None) -> tuple[int, int]:
    """Проверенный ответ на похожую карточку: попытка, карта навыков, XP и закрытие ошибки. → (XP, закрыто ошибок)."""
    now = datetime.now(timezone.utc)
    correct = assessment == "correct"
    xp = await card_answer_xp(db, user, card["id"], now, session_id) if correct else 0
    attempt = attempt_row(user, card, mistake.number, "", answer, assessment, data, id=uuid.uuid4(),
                          session_id=session_id, session_block=block)
    db.add(attempt)
    fixed = 0
    if correct:
        daily = rules.daily_multiplier(await active_seconds_today(db, user, now))
        fixed, fix_xp = await card_mistakes.close_mistake(db, user, attempt, now, daily)
        xp += fix_xp
    elif mistake.status == "fixed":       # ошибку уже закрыла карточка занятия, а эта из набора не сошлась — новая запись
        await card_mistakes.open_mistake(db, user, attempt, card, mistake.subject, mistake.topic, now)
    else:
        mistake.last_wrong_at = now       # не сошлось снова — следующая попытка закрыть ошибку завтра
    # после журнала, как в занятии: одинаковый порядок блокировок — без взаимных
    await update_topic_knowledge(db, user, mistake.subject, mistake.topic, correct)
    return xp, fixed


def settle_daily(session: LearningSession, key: str, correct: bool | None) -> None:
    """Карточка в наборе «Пятиминутки»: ответ или (None) убрать из набора. Решено всё — набор закончен."""
    plan = dict(session.plan)
    if correct is None:
        plan["tasks"] = [x for x in plan["tasks"] if x != key]
        plan["cards"] = {k: c for k, c in plan["cards"].items() if k != key}
    else:
        plan["answers"] = {**plan.get("answers", {}), key: correct}
    session.plan = plan
    if plan["tasks"] and len(plan.get("answers", {})) == len(plan["tasks"]):
        session.status, session.finished_at = "completed", datetime.now(timezone.utc)


async def daily_with(db: AsyncSession, user: User, key: str) -> LearningSession | None:
    """Сегодняшний набор, где эта карточка ждёт ответа: решать её второй раз не нужно."""
    today = rules.local_day_start(datetime.now(timezone.utc), rules.resolve_timezone(user.timezone)).date().isoformat()
    session = await db.scalar(select(LearningSession).where(
        LearningSession.user_id == user.id, LearningSession.mode == "daily", LearningSession.status == "active",
        LearningSession.plan["date"].astext == today).with_for_update().limit(1))
    waits = session is not None and key in session.plan.get("cards", {}) and key not in session.plan.get("answers", {})
    return session if waits else None


@router.post("/mistakes/{mistake_id}/answer", response_model=CardAnswerOut, dependencies=[Depends(user_write_limit)])
async def answer_repeat_card(mistake_id: uuid.UUID, payload: CardAnswerIn, user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)):
    """Ответ на похожую карточку из журнала. Одна карточка — один ответ: следующую выдаст новый разбор."""
    mistake = await db.get(Mistake, mistake_id)
    if not mistake or mistake.user_id != user.id or mistake.card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ошибка не найдена")

    def current() -> dict:
        given = card_mistakes.issued(mistake)
        if not given or given["card"]["id"] != payload.card_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
        return given

    given = current()
    checked = await check_card(user, given, payload.answer)
    daily = await daily_with(db, user, payload.card_id)      # набор блокируем раньше ошибки — как в «Пятиминутке»
    await db.refresh(mistake, with_for_update=True)     # двойное нажатие: второй ответ на ту же карточку не пишем
    current()
    card_mistakes.issue(mistake, None, [payload.card_id] if checked is None else [])
    if checked is None:
        if daily:
            settle_daily(daily, payload.card_id, None)
        await db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
    data, assessment = checked
    level_before = rules.level_for_xp(await xp_total(db, user.id)).level
    xp, fixed = await record_card_answer(db, user, mistake, given["card"], data, assessment, payload.answer, "journal")
    if daily:
        settle_daily(daily, payload.card_id, assessment == "correct")
    await db.commit()
    level = rules.level_for_xp(await xp_total(db, user.id))
    return CardAnswerOut(
        is_correct=assessment == "correct", xp_awarded=xp, xp_total=level.xp_total, level=level.level,
        level_up=level.level > level_before, mistakes_fixed=fixed, verdict=str(data.get("verdict") or "")[:1000],
        hint=str(data.get("hint") or "")[:3000], lesson=practice_lesson_out(data.get("lesson")))
