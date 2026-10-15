"""
Отчёт родителю раз в неделю (docs/product/growth-features.md, A2).

Родитель — тот, кто дал согласие и, скорее всего, платит, — сейчас пользы продукта не видит. Ученик указывает почту
родителя; родитель подтверждает её по ссылке (страница с кнопкой: почтовые сканеры ссылок не должны подтверждать сами);
дальше раз в неделю — в воскресенье после 18:00 по времени ученика — письмо: сколько занимался, что освоил, прогноз
и как он изменился за неделю, одна рекомендация. В письме — только учебные числа, без ответов и переписки ученика.

Токены подтверждения и отписки — JWT с почтой внутри: сменилась почта — старые ссылки не действуют.
Рассылку запускает воркер напоминаний (app/reminders.py) раз в минуту.
"""
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from jose import JWTError, jwt
from sqlalchemy import func, select

import app.db.session as db_session
from app.api.v1.daily import streak
from app.api.v1.forecast import build, load_results, oge_subtopics_total
from app.core.config import settings
from app.core.email import send_email
from app.models.trainer import TaskAttempt
from app.models.user import User

logger = logging.getLogger("axiom.parent_report")
CONFIRM_TTL = timedelta(days=7)
UNSUB_TTL = timedelta(days=90)
REPORT_WEEKDAY, REPORT_HOUR = 6, 18          # воскресенье, 18:00 по времени ученика


def make_token(user_id: uuid.UUID, email: str, purpose: str) -> str:
    exp = datetime.now(timezone.utc) + (CONFIRM_TTL if purpose == "parent_confirm" else UNSUB_TTL)
    return jwt.encode({"sub": str(user_id), "email": email.lower(), "typ": purpose, "exp": exp},
                      settings.jwt_secret, algorithm=settings.jwt_algorithm)


def read_token(token: str, purpose: str) -> tuple[uuid.UUID, str] | None:
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if data.get("typ") != purpose:
            return None
        return uuid.UUID(data["sub"]), data["email"]
    except (JWTError, KeyError, ValueError):
        return None


@dataclass
class Week:
    active_days: int
    answers: int
    correct: int
    forecast: int | None
    forecast_before: int | None
    readiness: int
    mastered_numbers: int
    streak: int
    focus_number: int | None


def _local(now: datetime, tz: str | None) -> datetime:
    try:
        return now.astimezone(ZoneInfo(tz or "Europe/Moscow"))
    except Exception:
        return now.astimezone(ZoneInfo("Europe/Moscow"))


async def collect(db, user: User, now: datetime) -> Week:
    since = now - timedelta(days=7)
    rows = (await db.execute(select(TaskAttempt.created_at, TaskAttempt.is_correct).where(
        TaskAttempt.user_id == user.id, TaskAttempt.created_at >= since))).all()
    days = {_local(at, user.timezone).date() for at, _ in rows}
    results = await load_results(db, user.id)
    total_subtopics = oge_subtopics_total()
    current = build(results, total_subtopics, now)
    before = build([r for r in results if r.at < since], total_subtopics, since)
    # Рекомендация: номер «в процессе» с самой низкой долей верных за 30 дней — там быстрее всего прибавятся баллы
    by_number: dict[int, list[int]] = {}
    for r in results:
        if r.at >= now - timedelta(days=30):
            by_number.setdefault(r.number, []).append(r.score / r.max_score if r.max_score else 0)
    learning = {n.number for n in current.numbers if n.state == "learning"}
    candidates = sorted((sum(v) / len(v), n) for n, v in by_number.items() if n in learning)
    return Week(active_days=len(days), answers=len(rows), correct=sum(1 for _, ok in rows if ok),
                forecast=current.forecast, forecast_before=before.forecast, readiness=current.readiness,
                mastered_numbers=current.mastered_numbers, streak=await streak(db, user, _local(now, user.timezone).date()),
                focus_number=candidates[0][1] if candidates else None)


def render(week: Week, unsubscribe_link: str) -> tuple[str, str]:
    lines = []
    if week.answers == 0:
        subject = "AXIOM: на этой неделе занятий не было"
        lines.append("На этой неделе ваш ребёнок не занимался в AXIOM. Пятнадцати минут три раза в неделю хватает, "
                     "чтобы прогноз ОГЭ рос — можно предложить начать с «Пятиминутки».")
    else:
        subject = f"AXIOM: неделя подготовки — {week.active_days} дн. занятий"
        accuracy = round(100 * week.correct / week.answers)
        lines.append(f"Занимался дней: {week.active_days} из 7, решено заданий: {week.answers}, верно — {accuracy} %.")
        if week.streak:
            lines.append(f"«Пятиминутка» — {week.streak} дн. подряд.")
    lines.append(f"Освоено номеров ОГЭ: {week.mastered_numbers} из 25, готовность — {week.readiness} %.")
    if week.forecast is not None:
        delta = "" if week.forecast_before is None else (
            f" (неделю назад — {week.forecast_before})" if week.forecast != week.forecast_before else " (без изменений)")
        lines.append(f"Прогноз по тренировкам: {week.forecast} из 31 первичного балла{delta}. Это оценка по тренировке, "
                     "не результат экзамена.")
    if week.focus_number:
        lines.append(f"На что обратить внимание: задание №{week.focus_number} — по нему больше всего неверных ответов, "
                     "здесь быстрее всего прибавятся баллы.")
    body = ("Здравствуйте!\n\nКоротко о подготовке к ОГЭ по математике за неделю.\n\n" + "\n".join(lines) +
            "\n\nВ отчёте только учебные числа — ответы и сообщения ребёнка мы не пересылаем.\n"
            f"Не получать отчёты: {unsubscribe_link}\n\nAXIOM")
    return subject, body


def is_due(user: User, now: datetime) -> bool:
    if not (user.parent_email and user.parent_confirmed_at):
        return False
    local = _local(now, user.timezone)
    if local.weekday() != REPORT_WEEKDAY or local.hour < REPORT_HOUR:
        return False
    return user.parent_report_last_sent != local.date()


async def run_parent_reports(now: datetime | None = None, send=None) -> int:
    send = send or send_email
    now = now or datetime.now(timezone.utc)
    sent = 0
    async with db_session.AsyncSessionLocal() as db:
        users = (await db.scalars(select(User).where(User.parent_confirmed_at.is_not(None), User.blocked_at.is_(None)))).all()
        for user in users:
            if not is_due(user, now):
                continue
            user.parent_report_last_sent = _local(now, user.timezone).date()   # и при сбое письма: не повторяем в цикле
            link = f"{settings.frontend_url.rstrip('/')}/parent/unsubscribe?token={make_token(user.id, user.parent_email, 'parent_unsub')}"
            subject, body = render(await collect(db, user, now), link)
            sent += int(await send(user.parent_email, subject, body))
        await db.commit()
    if sent:
        logger.info("отчётов родителям отправлено: %d", sent)
    return sent


async def send_confirmation(user: User, email: str, send=None) -> bool:
    send = send or send_email
    link = f"{settings.frontend_url.rstrip('/')}/parent/confirm?token={make_token(user.id, email, 'parent_confirm')}"
    who = user.email or "ученик (вход через VK ID)"
    body = ("Здравствуйте!\n\n"
            f"Ваш ребёнок ({who}) готовится к ОГЭ по математике в AXIOM и хочет, чтобы вы раз в неделю получали короткий "
            "отчёт: сколько занимался, что освоил, прогноз и на что обратить внимание.\n\n"
            f"Подтвердить и получать отчёты: {link}\n\n"
            "Ссылка действует 7 дней. Если вы не ждали этого письма — просто не нажимайте: отчёты без подтверждения не придут.\n\n"
            "AXIOM")
    return await send(email, "AXIOM: подтвердите отчёты о подготовке к ОГЭ", body)


async def weekly_count(db) -> int:
    """Сколько учеников с подтверждённым родителем — для обзора."""
    return await db.scalar(select(func.count()).select_from(User).where(User.parent_confirmed_at.is_not(None))) or 0
