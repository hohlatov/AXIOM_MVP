"""
«Узнай свой прогноз ОГЭ за 10 минут» — без регистрации (docs/product/growth-features.md, A1).

Посетитель лендинга решает 12 заданий части 1 (по одному на номера 6–19, без блоков с общим условием) и получает
ориентир: сколько первичных баллов части 1 он набрал бы, сильные и слабые номера, отметку по шкале. Чтобы сохранить
результат и получить план — регистрация; ответы переносятся в аккаунт (как входная разведка: без XP и журнала ошибок),
и прогноз с картой номеров сразу живые.

Ничего личного до регистрации не собираем: квиз — случайный id, ответы лежат в Redis сутки, в базу не пишутся.
Защита от накрутки — лимит на создание квизов с одного адреса.
"""
import json
import random
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.oge import SOURCE as OGE_SOURCE, task_out
from app.api.v1.plan import SCALE_FROM
from app.api.v1.trainer import record_answer
from app.content.task_edits import active_task
from app.core import answer_notation as notation
from app.core.answer_check import ambiguity_for_task, task_answer_matches
from app.core.rate_limit import rate_limit_by_ip
from app.core.redis import get_redis
from app.db.session import get_db
from app.models.trainer import TrainerTask
from app.models.user import User
from app.schemas.oge import OgeTaskOut

router = APIRouter(prefix="/quiz", tags=["quiz"])

QUIZ_NUMBERS = (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18)   # 12 номеров части 1; 17 и 19 — реже решают без подготовки
TTL = 24 * 3600
PREFIX = "quiz:"
# Как у регистрации (auth.py): прогноз открывает класс за одним школьным адресом
QUIZ_START_PER_IP_HOUR = 40
PART1_MAX = 19


class QuizOut(BaseModel):
    id: str
    tasks: list[OgeTaskOut]


class AnswerIn(BaseModel):
    task_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=255)


class QuizResult(BaseModel):
    answered: int
    correct: int
    part1_estimate: int            # ориентир: первичных баллов части 1 из 19
    grade_hint: int | None         # отметка по шкале, если бы часть 2 была не решена
    strong: list[int]
    weak: list[int]
    note: str


async def _load(quiz_id: str) -> dict:
    raw = await get_redis().get(f"{PREFIX}{quiz_id}")
    if not raw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Тест устарел. Начните заново")
    return json.loads(raw)


async def _save(quiz_id: str, data: dict) -> None:
    await get_redis().set(f"{PREFIX}{quiz_id}", json.dumps(data), ex=TTL)


@router.post("", response_model=QuizOut,
             dependencies=[Depends(rate_limit_by_ip("quiz-start", max_requests=QUIZ_START_PER_IP_HOUR, window_seconds=3600))])
async def start(db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(TrainerTask).where(
        TrainerTask.source == OGE_SOURCE, TrainerTask.oge_number.in_(QUIZ_NUMBERS), TrainerTask.context_key.is_(None),
        TrainerTask.difficulty <= 3, active_task()))).all()
    by_number: dict[int, list[TrainerTask]] = {}
    for t in rows:
        by_number.setdefault(t.oge_number, []).append(t)
    tasks = [random.choice(by_number[n]) for n in QUIZ_NUMBERS if by_number.get(n)]
    if len(tasks) < 6:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Банк заданий не загружен")
    quiz_id = secrets.token_urlsafe(16)
    await _save(quiz_id, {"tasks": [str(t.id) for t in tasks], "answers": {}})
    return QuizOut(id=quiz_id, tasks=[task_out(t) for t in tasks])


@router.post("/{quiz_id}/answer")
async def answer(quiz_id: str, payload: AnswerIn, db: AsyncSession = Depends(get_db)):
    data = await _load(quiz_id)
    tid = str(payload.task_id)
    if tid not in data["tasks"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не из этого теста")
    if tid in data["answers"]:
        return {"accepted": True}                       # первый ответ окончательный — как на экзамене
    task = await db.get(TrainerTask, payload.task_id)
    notation.raise_if_ambiguous(ambiguity_for_task(payload.answer, task.correct_answer, task.options))
    correct = task_answer_matches(payload.answer, task.correct_answer, task.options)
    data["answers"][tid] = {"answer": payload.answer[:255], "correct": correct}
    await _save(quiz_id, data)
    return {"accepted": True}                           # верно или нет — в итоге, чтобы не подсказывать по ходу


@router.get("/{quiz_id}/result", response_model=QuizResult)
async def result(quiz_id: str, db: AsyncSession = Depends(get_db)):
    data = await _load(quiz_id)
    numbers = {str(t.id): t.oge_number for t in (await db.scalars(select(TrainerTask).where(
        TrainerTask.id.in_([uuid.UUID(i) for i in data["tasks"]])))).all()}
    answers = data["answers"]
    correct = sum(1 for a in answers.values() if a["correct"])
    total = len(data["tasks"])
    estimate = round(PART1_MAX * correct / total) if total else 0
    grade = max((g for g, frm in SCALE_FROM.items() if estimate >= frm), default=None)
    return QuizResult(
        answered=len(answers), correct=correct, part1_estimate=estimate, grade_hint=grade,
        strong=sorted(numbers[i] for i, a in answers.items() if a["correct"] and i in numbers),
        weak=sorted(numbers[i] for i in data["tasks"] if i in numbers and not answers.get(i, {}).get("correct")),
        note="Это ориентир по 12 заданиям части 1, а не результат экзамена. Точный прогноз и план будут после регистрации.",
    )


@router.post("/{quiz_id}/claim")
async def claim(quiz_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """После регистрации: ответы теста — в аккаунт (как входная разведка: без XP и журнала ошибок)."""
    data = await _load(quiz_id)
    if data.get("claimed_by"):
        return {"claimed": 0}
    tasks = {str(t.id): t for t in (await db.scalars(select(TrainerTask).where(
        TrainerTask.id.in_([uuid.UUID(i) for i in data["answers"]])))).all()} if data["answers"] else {}
    for tid, a in data["answers"].items():
        if tid in tasks:
            await record_answer(db, user, tasks[tid], a["answer"], block="placement", with_progress=False,
                                is_correct=a["correct"])
    await db.commit()
    data["claimed_by"] = str(user.id)
    await _save(quiz_id, data)
    return {"claimed": len(tasks)}
