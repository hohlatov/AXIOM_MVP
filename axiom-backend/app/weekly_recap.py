"""
Итог недели ученику (docs/product/growth-features.md R5): что выросло, три ошибки на эту неделю, ритм.
Без «ты отстаёшь»: говорим о сделанном и о следующем шаге.

Неделя — прошлая полная (пн 00:00 — пн 00:00 по времени ученика), итог один и тот же всю текущую неделю.
Где видно:
- карточка «Итог недели» на пути (GET /api/v1/progress/recap);
- письмо в понедельник в час напоминаний — только тем, кто включил напоминания. Оно заменяет понедельничное
  напоминание о «Пятиминутке» (ссылка на неё в письме), так что писем по-прежнему не больше одного в день.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.forecast import build, load_results, oge_subtopics_total
from app.core.oge_topics import mistake_label
from app.models.progress import Mistake
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User
from app.reminders import _local

MISTAKES = 3


@dataclass
class Recap:
    week_start: date                 # понедельник прошлой недели
    active_days: int
    goal_days: int | None            # дней занятий в цели ученика (None — цель без дней)
    answers: int
    correct: int
    forecast: int | None             # сейчас
    forecast_before: int | None      # на начало прошлой недели
    new_numbers: list[int] = field(default_factory=list)       # номера ОГЭ, освоенные за неделю
    fixed_mistakes: int = 0
    mistake_topics: list[str] = field(default_factory=list)    # до трёх тем открытых ошибок — на эту неделю

    @property
    def empty(self) -> bool:
        return self.answers == 0 and not self.mistake_topics


def week_bounds(user: User, now: datetime) -> tuple[datetime, datetime]:
    local = _local(now, user.timezone)
    monday = datetime.combine(local.date() - timedelta(days=local.weekday()), time.min, tzinfo=local.tzinfo)
    return monday - timedelta(days=7), monday


async def collect_recap(db: AsyncSession, user: User, now: datetime) -> Recap:
    start, end = week_bounds(user, now)
    if user.created_at and user.created_at >= end:
        # зарегистрировался уже на этой неделе — прошлая неделя не его, итога нет (empty)
        return Recap(week_start=start.date(), active_days=0, goal_days=None, answers=0, correct=0,
                     forecast=None, forecast_before=None)
    rows = (await db.execute(select(TaskAttempt.created_at, TaskAttempt.is_correct).where(
        TaskAttempt.user_id == user.id, TaskAttempt.created_at >= start, TaskAttempt.created_at < end))).all()
    results = await load_results(db, user.id)
    total = oge_subtopics_total()
    # Освоенные за неделю — по состоянию номеров на начало и конец недели (достижения пишутся лениво, при открытии пути)
    before, after = build([r for r in results if r.at < start], total, start), build([r for r in results if r.at < end], total, end)
    was = {n.number for n in before.numbers if n.state == "mastered"}
    new_numbers = [n.number for n in after.numbers if n.state == "mastered" and n.number not in was]
    fixed = await db.scalar(select(func.count()).select_from(Mistake).where(
        Mistake.user_id == user.id, Mistake.fixed_at >= start, Mistake.fixed_at < end)) or 0
    # Темы открытых ошибок: сначала свежие, без повторов
    topics: list[str] = []
    for topic, source, number, subtopic, card_number, card in (await db.execute(
            select(Mistake.topic, TrainerTask.source, TrainerTask.oge_number, TrainerTask.subtopic_title, Mistake.number, Mistake.card)
                                 .outerjoin(TrainerTask, TrainerTask.id == Mistake.task_id)
                                 .where(Mistake.user_id == user.id, Mistake.status != "fixed")
                                 .order_by(Mistake.created_at.desc()).limit(50))).all():
        topic = (mistake_label(topic, "oge", card_number, card.get("skill")) if card is not None
                 else mistake_label(topic, source, number, subtopic))
        if topic not in topics:
            topics.append(topic)
        if len(topics) == MISTAKES:
            break
    goal = [d for d in (user.study_days or "").split(",") if d.strip().isdigit()]
    return Recap(
        week_start=start.date(), active_days=len({_local(at, user.timezone).date() for at, _ in rows}),
        goal_days=len(goal) or None, answers=len(rows), correct=sum(1 for _, ok in rows if ok),
        forecast=build(results, total, now).forecast,
        forecast_before=before.forecast, new_numbers=new_numbers, fixed_mistakes=fixed, mistake_topics=topics,
    )


def render_email(r: Recap, daily_link: str, mistakes_link: str, unsubscribe_link: str) -> tuple[str, str]:
    lines: list[str] = []
    if r.answers:
        rhythm = f"{r.active_days} дн. из {r.goal_days} по твоей цели" if r.goal_days else f"{r.active_days} дн."
        lines.append(f"Занимался: {rhythm}, решено заданий: {r.answers}, верно {round(100 * r.correct / r.answers)} %.")
    else:
        lines.append("На прошлой неделе занятий не было. Начни с пятиминутки.")
    if r.new_numbers:
        lines.append("Освоены номера ОГЭ: " + ", ".join(f"№{n}" for n in r.new_numbers) + ".")
    if r.forecast is not None and r.forecast_before is not None and r.forecast > r.forecast_before:
        lines.append(f"Прогноз вырос: {r.forecast_before} → {r.forecast} из 31.")
    if r.fixed_mistakes:
        lines.append(f"Ошибок исправлено: {r.fixed_mistakes}.")
    if r.mistake_topics:
        lines.append("\nНа эту неделю разобрать ошибки по темам:\n" + "\n".join(f"• {t}" for t in r.mistake_topics))
        lines.append(f"Журнал ошибок: {mistakes_link}")
    body = ("Итог недели в AXIOM.\n\n" + "\n".join(lines) + f"\n\nПятиминутка на сегодня: {daily_link}\n\n"
            f"Не хочешь получать письма? Отключить в один клик: {unsubscribe_link}")
    subject = f"AXIOM: итог недели, {r.active_days} дн. занятий" if r.answers else "AXIOM: план на неделю"
    return subject, body
