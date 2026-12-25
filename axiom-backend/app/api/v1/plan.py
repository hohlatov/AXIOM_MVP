"""
План до экзамена — «где лежат баллы» (docs/product/growth-features.md R1; «Экспедиция», §5 п.1).

Цель ученика («4») → первичные баллы по шкале; до ОГЭ — N недель; на эту неделю — три номера ОГЭ, где баллы
прибавятся быстрее всего. Детерминированно, без ИИ:
- кандидаты — не освоенные к началу недели номера 6–25 (1–5 — блок с общим условием, его закрывают вариантом);
  задания части 2 (20–25) — только при цели «4» и «5», 23–25 — только при «5»;
- вес = баллы номера × «быстрота»: у номера в процессе — доля верных за 30 дней (почти освоен — быстрый выигрыш),
  у нового — ориентир по сложности номера (6–14 проще, 15–19 сложнее, часть 2 — дольше всего);
- план считается по результатам до понедельника — за неделю он не «прыгает», а освоенное отмечается сразу.
Шкала перевода — 2026 года: шкалу ОГЭ-2027 должен утвердить методист (до этого — с пометкой). Дата ОГЭ — ориентир
(OGE_EXAM_DATE), точную дату объявляет расписание Рособрнадзора.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.forecast import build, load_results, oge_subtopics_total
from app.core import oge_topics
from app.core.config import settings
from app.db.session import get_db
from app.models.trainer import TrainerTask
from app.models.user import User

router = APIRouter(tags=["progress"])

# Первичный балл → отметка, математика ОГЭ-2026 (для «3» ещё нужно ≥ 2 баллов за геометрию — показываем отдельно)
SCALE_FROM = {3: 8, 4: 15, 5: 22}
SCALE_NOTE = "по шкале 2026 года; шкалу 2027 года уточним"
FOCUS_SIZE = 3


def number_points(n: int) -> int:
    return 2 if n >= 20 else 1


def base_speed(n: int) -> float:
    """Насколько быстро обычно осваивается новый номер — грубый ориентир по месту в варианте."""
    if n <= 14:
        return 0.5
    if n <= 19:
        return 0.35
    if n <= 22:
        return 0.25
    return 0.1


def candidates_for(target: int | None) -> range:
    if target == 5:
        return range(6, 26)
    if target == 4:
        return range(6, 23)
    return range(6, 20)


class FocusNumber(BaseModel):
    number: int
    title: str
    points: int
    state: str          # состояние сейчас: mastered | learning | new
    accuracy: float | None
    done: bool          # освоен на этой неделе


class PlanOut(BaseModel):
    exam_date: date
    days_left: int
    weeks_left: int
    target_grade: int | None
    target_points: int | None
    scale_note: str
    forecast: int | None
    points_gap: int | None
    mastered_numbers: int
    week_start: date
    focus: list[FocusNumber]


def _week_start(now: datetime, tz: str | None) -> datetime:
    try:
        zone = ZoneInfo(tz or "Europe/Moscow")
    except Exception:
        zone = ZoneInfo("Europe/Moscow")
    local = now.astimezone(zone)
    monday = local.date() - timedelta(days=local.weekday())
    return datetime.combine(monday, time.min, tzinfo=zone)


def choose_focus(results, week_start: datetime, total_subtopics: int, target: int | None) -> list[tuple[int, float | None]]:
    before = [r for r in results if r.at < week_start]
    state = {n.number: n.state for n in build(before, total_subtopics, week_start).numbers}
    accuracy: dict[int, list[float]] = {}
    for r in before:
        if r.at >= week_start - timedelta(days=30):
            accuracy.setdefault(r.number, []).append(r.score / r.max_score if r.max_score else 0)
    scored = []
    for n in candidates_for(target):
        if state.get(n) == "mastered":
            continue
        acc = sum(accuracy[n]) / len(accuracy[n]) if accuracy.get(n) else None
        speed = acc if state.get(n) == "learning" and acc is not None else base_speed(n)
        scored.append((-(number_points(n) * max(speed, 0.05)), n, acc))
    return [(n, acc) for _, n, acc in sorted(scored)[:FOCUS_SIZE]]


async def number_titles(db: AsyncSession) -> dict[int, str]:
    """Название номера ОГЭ — тема его заданий в банке (как в плане и достижениях)."""
    titles = dict((await db.execute(select(TrainerTask.oge_number, func.min(TrainerTask.topic))
                                    .where(TrainerTask.source == "oge", TrainerTask.oge_number.is_not(None))
                                    .group_by(TrainerTask.oge_number))).all())
    return {n: oge_topics.NUMBER_TITLES.get(n, title) for n, title in titles.items()}


@router.get("/progress/plan", response_model=PlanOut)
async def exam_plan(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    results = await load_results(db, user.id)
    total_subtopics = oge_subtopics_total()
    current = build(results, total_subtopics, now)
    week_start = _week_start(now, user.timezone)
    focus = choose_focus(results, week_start, total_subtopics, user.target_grade)
    titles = await number_titles(db)
    now_state = {n.number: n.state for n in current.numbers}
    exam = settings.oge_exam_date
    days_left = max(0, (exam - now.date()).days)
    target_points = SCALE_FROM.get(user.target_grade) if user.target_grade else None
    return PlanOut(
        exam_date=exam, days_left=days_left, weeks_left=days_left // 7, target_grade=user.target_grade,
        target_points=target_points, scale_note=SCALE_NOTE, forecast=current.forecast,
        points_gap=max(0, target_points - current.forecast) if target_points is not None and current.forecast is not None else None,
        mastered_numbers=current.mastered_numbers, week_start=week_start.date(),
        focus=[FocusNumber(number=n, title=titles.get(n) or f"Задание {n}", points=number_points(n),
                           state=now_state.get(n, "new"), accuracy=round(acc, 2) if acc is not None else None,
                           done=now_state.get(n) == "mastered") for n, acc in focus],
    )
