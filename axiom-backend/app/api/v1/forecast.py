"""
Прогноз баллов ОГЭ и готовность (docs/architecture/valentina-ui-migration.md, фаза 4) — формулы Валентины
(ProgressPage), но по попыткам на нашем сервере, а не в браузере.

- Прогноз = 31 × набрано / возможно за последние 30 дней: задания ОГЭ и навыков с номером ОГЭ — по 1 баллу,
  проверенные решения части 2 — их балл из 2. Показываем, только если решено хотя бы MIN_SAMPLE заданий:
  на трёх ответах «прогноз» вводит в заблуждение. Это оценка по тренировке, не результат экзамена; перевод в
  отметку — после шкалы ОГЭ-2027 от методиста.
- Готовность = 0,55 × освоенных номеров / 25 + 0,45 × освоенных подтем ОГЭ / всех подтем ОГЭ в каталоге навыков.
  Освоено — последний ответ верный и не меньше 70 % верных среди пяти последних.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.content.skills_import import load_bank
from app.db.session import get_db
from app.models.trainer import OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User

router = APIRouter(tags=["progress"])

MAX_POINTS = 31
WINDOW = timedelta(days=30)
MIN_SAMPLE = 10


@dataclass(frozen=True)
class Result:
    number: int
    subtopic_id: str | None     # подтема каталога навыков (у заданий вариантов ОГЭ её нет)
    score: int
    max_score: int
    at: datetime


class NumberState(BaseModel):
    number: int
    state: str                  # mastered | learning | new


class ForecastOut(BaseModel):
    forecast: int | None        # None — мало решений за 30 дней
    max_points: int = MAX_POINTS
    sample: int                 # сколько решений за 30 дней в расчёте
    min_sample: int = MIN_SAMPLE
    numbers_tried: int          # сколько номеров из 25 решались за 30 дней
    readiness: int              # 0–100
    mastered_numbers: int
    mastered_subtopics: int
    total_subtopics: int
    numbers: list[NumberState]


def mastered(results: list[Result]) -> bool:
    if not results:
        return False
    last5 = results[-5:]
    return results[-1].score == results[-1].max_score and sum(r.score == r.max_score for r in last5) / len(last5) >= 0.7


def build(results: list[Result], total_subtopics: int, now: datetime) -> ForecastOut:
    results = sorted(results, key=lambda r: r.at)
    recent = [r for r in results if r.at >= now - WINDOW]
    possible = sum(r.max_score for r in recent)
    earned = sum(r.score for r in recent)
    by_number: dict[int, list[Result]] = {}
    by_sub: dict[str, list[Result]] = {}
    for r in results:
        by_number.setdefault(r.number, []).append(r)
        if r.subtopic_id:
            by_sub.setdefault(r.subtopic_id, []).append(r)
    m_numbers = sum(mastered(v) for v in by_number.values())
    m_subs = sum(mastered(v) for v in by_sub.values())
    readiness = round(100 * (0.55 * m_numbers / 25 + 0.45 * m_subs / max(total_subtopics, 1)))
    return ForecastOut(
        forecast=round(MAX_POINTS * earned / possible) if len(recent) >= MIN_SAMPLE and possible else None,
        sample=len(recent), numbers_tried=len({r.number for r in recent}), readiness=min(100, readiness),
        mastered_numbers=m_numbers, mastered_subtopics=m_subs, total_subtopics=total_subtopics,
        numbers=[NumberState(number=n, state="mastered" if mastered(by_number.get(n, [])) else
                             "learning" if n in by_number else "new") for n in range(1, 26)],
    )


def oge_subtopics_total() -> int:
    return sum(1 for s in load_bank()["catalogue"]["sections"] for t in s["topics"] for sub in t["subtopics"]
               if sub.get("oge_task_number"))


async def load_results(db: AsyncSession, user_id) -> list[Result]:
    """Результаты ученика для прогноза: попытки ОГЭ и навыков с номером + проверенные решения части 2.
    Общая функция: ту же картину видит и учитель в кабинете (app/api/v1/classes.py)."""
    attempts = (await db.execute(
        select(TrainerTask.oge_number, TrainerTask.source, TrainerTask.subtopic_id, TaskAttempt.is_correct, TaskAttempt.created_at)
        .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
        .where(TaskAttempt.user_id == user_id, TrainerTask.oge_number.is_not(None), TrainerTask.source.in_(("oge", "skills")))
    )).all()
    # Часть 2: в попытки пишутся только полные баллы (ради XP) — берём сами проверенные решения, с частичным баллом.
    subs = (await db.execute(
        select(TrainerTask.oge_number, OgeSubmission.score, OgeSubmission.max_score, OgeSubmission.created_at)
        .join(TrainerTask, TrainerTask.id == OgeSubmission.task_id)
        .where(OgeSubmission.user_id == user_id, OgeSubmission.score.is_not(None))
    )).all()
    results = [Result(n, sub if src == "skills" else None, int(ok), 1, at)
               for n, src, sub, ok, at in attempts if not (src == "oge" and n >= 20)]
    results += [Result(n, None, score, max_score, at) for n, score, max_score, at in subs]
    return results


@router.get("/progress/oge-forecast", response_model=ForecastOut)
async def oge_forecast(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return build(await load_results(db, user.id), oge_subtopics_total(), datetime.now(timezone.utc))
