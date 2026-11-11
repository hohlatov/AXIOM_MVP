"""
«Навыки» — отработка навыков по каталогу Валентины (docs/architecture/valentina-ui-migration.md, фаза 3).

Ученик выбирает номер ОГЭ (или «Мост к ЕГЭ»), тему и объём — всю тему или одну подтему. Задания берутся из её
проверенного банка (source="skills"), без генерации. Сложность подбирается её правилом, но по истории попыток
на нашем сервере: после ошибки — уровень 1, один верный из трёх последних — 2, два и больше — 3. Навыки внутри
объёма чередуются: сначала тот, который ученик трогал меньше всего.

Проверка: краткий ответ, который надёжно сверяется (auto_check, решено при экспорте), — нашей answer_check, бесплатно
и мгновенно; выражения, текст, доказательства, решения с графиком или чертежом — моделью Валентины в рамках
дневного бюджета (app/core/ai_budget.py). Без модели или сверх лимита — самопроверка: эталон и решение, попытка
не засчитывается. Теория по навыку пишется её моделью один раз и хранится у нас (skill_theory).
"""
import logging
import random
import uuid
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.trainer import record_answer
from app.content.skills_import import SOURCE, load_bank
from app.content.task_edits import active_task
from app.core import ai_budget, ai_client
from app.core.config import settings
from app.core.experiment import help_guard
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.trainer import SkillTheory, TaskAttempt, TrainerTask
from app.models.user import User
from app.schemas.skills import (
    CatalogueOut, NextTaskOut, SkillAnswerIn, SkillAnswerOut, SkillTaskOut, TheoryOut,
)

logger = logging.getLogger("axiom.skills")
router = APIRouter(prefix="/skills", tags=["skills"])

SELF_CHECK = {
    "mock": "Сравни свой ответ с эталоном и решением ниже. Автопроверка таких заданий работает, когда подключена модель.",
    "user": "Сегодня ты уже проверил {limit} заданий с развёрнутым ответом, это дневной лимит автопроверки. "
            "Сравни свой ответ с эталоном и решением ниже, завтра проверка снова заработает.",
    "global": "Автопроверка на сегодня закончилась. Сравни свой ответ с эталоном и решением ниже.",
    "unavailable": "Автопроверка сейчас недоступна. Сравни свой ответ с эталоном и решением ниже.",
}


def require_skills() -> None:
    if not settings.skills_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Навыки пока недоступны")


@lru_cache(maxsize=1)
def _catalogue_index() -> tuple[dict, dict[str, list[str]], dict[str, dict]]:
    """(каталог с числом заданий, тема → её подтемы, навык → {subtopic_id, title})."""
    bank = load_bank()
    counts: dict[str, int] = {}
    for t in bank["tasks"]:
        counts[t["subtopic_id"]] = counts.get(t["subtopic_id"], 0) + 1
    sections, topic_subs, skills = [], {}, {}
    for s in bank["catalogue"]["sections"]:
        topics = []
        for tp in s["topics"]:
            subs = []
            for sub in tp["subtopics"]:
                for k in sub["skills"]:
                    skills[k["skill_id"]] = {"subtopic_id": sub["id"], "title": k["title"]}
                if counts.get(sub["id"]):
                    subs.append({"id": sub["id"], "title": sub["title"], "oge_number": sub.get("oge_task_number"),
                                 "skills": sub["skills"], "task_count": counts[sub["id"]],
                                 "difficulty_levels": sub.get("difficulty_levels") or {}})
            if subs:
                topic_subs[tp["id"]] = [x["id"] for x in subs]
                topics.append({"id": tp["id"], "title": tp["title"], "subtopics": subs})
        if topics:
            sections.append({"id": s["id"], "title": s["title"], "topics": topics})
    return {"sections": sections}, topic_subs, skills


def solution_visual(t: TrainerTask) -> bool:
    """Координатная прямая в банке Валентины рисует ответ (штриховка решения неравенства), а не условие —
    показываем её только вместе с разбором, после попытки."""
    return bool(t.visual) and t.visual.get("type") == "number_line"


def _task_out(t: TrainerTask) -> SkillTaskOut:
    return SkillTaskOut(
        id=t.id, question=t.question, topic=t.topic, subtopic_id=t.subtopic_id, subtopic=t.subtopic_title or "",
        skill_id=t.skill_id, skill=t.skill_title or "", difficulty=t.difficulty, oge_number=t.oge_number,
        answer_type=t.answer_type or "text", requires_solution=t.requires_solution,
        workspace_type=t.workspace_type or "short", graph_spec=None if solution_visual(t) else t.visual, checked_by="auto" if t.auto_check else "model",
    )


def adaptive_level(recent: list[bool]) -> int:
    """Правило Валентины (SkillsPage.adaptiveDifficulty): recent — последние ответы, свежий первым."""
    recent = recent[:3]
    if not recent or not recent[0]:
        return 1
    correct = sum(recent)
    return 3 if len(recent) >= 2 and correct >= 2 else 2 if correct else 1


@router.get("/catalogue", response_model=CatalogueOut, dependencies=[Depends(require_skills)])
async def catalogue(user: User = Depends(get_current_user)):
    return _catalogue_index()[0]


@router.get("/next", response_model=NextTaskOut, dependencies=[Depends(require_skills)])
async def next_task(
    subtopic_id: str | None = Query(None, max_length=16),
    topic_id: str | None = Query(None, max_length=16),
    exclude: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Следующее задание в выбранном объёме: вся тема (topic_id) или одна подтема (subtopic_id)."""
    _, topic_subs, _ = _catalogue_index()
    if subtopic_id:
        scope = [subtopic_id]
    elif topic_id and topic_id in topic_subs:
        scope = topic_subs[topic_id]
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Укажите тему или подтему")

    tasks = (await db.scalars(select(TrainerTask).where(TrainerTask.source == SOURCE, active_task(),
                                                         TrainerTask.subtopic_id.in_(scope)))).all()
    if not tasks:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="В этой теме пока нет заданий")
    history = (await db.execute(
        select(TaskAttempt.task_id, TaskAttempt.is_correct)
        .where(TaskAttempt.user_id == user.id, TaskAttempt.task_id.in_([t.id for t in tasks]))
        .order_by(TaskAttempt.created_at.desc())
    )).all()
    level = adaptive_level([ok for _, ok in history])

    attempted = {tid for tid, _ in history}
    solved = {tid for tid, ok in history if ok}
    by_task = {t.id: t for t in tasks}
    skill_attempts: dict[str, int] = {}
    for tid, _ in history:
        skill_attempts[by_task[tid].skill_id] = skill_attempts.get(by_task[tid].skill_id, 0) + 1
    order = {sid: i for i, sid in enumerate(dict.fromkeys(t.skill_id for t in sorted(tasks, key=lambda t: t.external_id)))}
    pool = [t for t in tasks if t.id != exclude] or tasks
    for skill in sorted({t.skill_id for t in pool}, key=lambda s: (skill_attempts.get(s, 0), order.get(s, 0))):
        candidates = [t for t in pool if t.skill_id == skill]
        best = min(abs(t.difficulty - level) for t in candidates)
        candidates = [t for t in candidates if abs(t.difficulty - level) == best]
        for tier in ([t for t in candidates if t.id not in attempted], [t for t in candidates if t.id not in solved], candidates):
            if tier:
                return NextTaskOut(task=_task_out(random.choice(tier)), level=level)
    return NextTaskOut(task=None, level=level)


async def _skills_task(db: AsyncSession, task_id: uuid.UUID) -> TrainerTask:
    task = await db.get(TrainerTask, task_id)
    if not task or task.source != SOURCE:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    return task


def _model_task(t: TrainerTask) -> dict:
    """Задание для её /api/skills/check/task — в формате её банка (с эталоном: проверка идёт на её стороне)."""
    return {"statement": t.question, "answer": t.correct_answer, "solution": t.explanation, "answer_type": t.answer_type,
            "requires_solution": t.requires_solution, "skill": t.skill_title, "skill_id": t.skill_id,
            "subtopic_id": t.subtopic_id, "workspace_type": t.workspace_type, "graph_spec": t.visual,
            "difficulty": t.difficulty, "oge_task_number": t.oge_number}


@router.post("/answer", response_model=SkillAnswerOut, dependencies=[Depends(require_skills), Depends(user_write_limit)])
async def answer(payload: SkillAnswerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    task = await _skills_task(db, payload.task_id)
    text = payload.answer.strip()
    out = SkillAnswerOut(assessment=None, verdict="", correct_answer=task.correct_answer, solution=task.explanation,
                         solution_visual=task.visual if solution_visual(task) else None)

    if task.auto_check:
        if not text:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Введите ответ")
        attempt, progress = await record_answer(db, user, task, text[:255], block="skills")
        out.assessment = "correct" if attempt.is_correct else "incorrect"
        out.verdict = "Верно." if attempt.is_correct else "Пока неверно."
        out.xp_awarded, out.mistake_id = progress.xp_awarded, progress.mistake_id
        out.error_title, out.error_hint = progress.error_title, progress.error_hint
        await db.commit()
        return out

    if not text and not payload.solution.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Введите ответ или решение")
    paid = ai_client.skills_use_model()
    denied, used = await ai_budget.take("skill_check", user.id) if paid else ("mock", 0)
    if denied:
        out.verdict = SELF_CHECK[denied].format(limit=ai_budget.user_limit("skill_check"))
        if paid and denied != "unavailable":
            out.ai_checks_left = 0
        return out
    try:
        result = await ai_client.check_skill_task(_model_task(task), text, payload.solution)
    except ai_client.AIGradeRejected as e:
        await ai_budget.refund("skill_check", user.id)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    except ai_client.AIServiceError:
        await ai_budget.refund("skill_check", user.id)
        logger.warning("skills: AI check unavailable")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Проверка сейчас недоступна. Попробуй через минуту.")
    correct = result["assessment"] == "correct"
    submitted = text or "[решение]"
    _, progress = await record_answer(db, user, task, submitted[:255], block="skills", is_correct=correct)
    await db.commit()
    return out.model_copy(update={
        **result, "ai_used": True, "ai_checks_left": max(0, ai_budget.user_limit("skill_check") - used),
        "xp_awarded": progress.xp_awarded, "mistake_id": progress.mistake_id,
    })


@router.get("/theory/{skill_id}", response_model=TheoryOut, dependencies=[Depends(require_skills), help_guard()])
async def theory(skill_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Теория по навыку: из кеша, иначе — один раз от модели Валентины (и в кеш для всех учеников)."""
    skill = _catalogue_index()[2].get(skill_id)
    if not skill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Навык не найден")
    cached = await db.get(SkillTheory, skill_id)
    if cached:
        return TheoryOut(skill_id=skill_id, **cached.content)
    if not ai_client.skills_use_model():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Теория по этому навыку появится, когда подключена модель.")
    denied, _ = await ai_budget.take("theory", user.id)
    if denied:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS if denied == "user" else status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Новую теорию сегодня открыть уже нельзя, попробуй завтра. Открытая теория доступна.")
    try:
        data = await ai_client.skill_theory(skill["subtopic_id"], skill_id)
        out = TheoryOut(skill_id=skill_id, **{k: data.get(k) for k in TheoryOut.model_fields if k != "skill_id"})
    except Exception as e:   # сбой сервиса или неполный ответ модели — билет возвращаем, в кеш не кладём
        await ai_budget.refund("theory", user.id)
        logger.warning("skills: theory unavailable: %s", type(e).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Теория сейчас недоступна. Попробуй через минуту.") from e
    await db.execute(insert(SkillTheory).values(skill_id=skill_id, subtopic_id=skill["subtopic_id"],
                                                content=out.model_dump(exclude={"skill_id"}))
                     .on_conflict_do_nothing(index_elements=["skill_id"]))
    await db.commit()
    return out
