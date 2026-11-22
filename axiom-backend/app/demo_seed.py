"""
Демо-ученики для показа на защите (docs/audit/defense-audit-2026-10.md, раздел 11).

- «Маша» (demo_masha@example.com) — занимается месяц: диагностика пройдена, Проценты и Уравнения освоены и повторены,
  Вероятность освоена 9 дней назад и «пора повторить», Неравенства начаты вчера, есть ошибки в журнале.
- «Дима» (demo_dima@example.com) — только что зарегистрировался и задал цель.

История строится не вставками в таблицы, а прохождением настоящих сценариев через API (в процессе, без сети):
диагностика, занятия, повторения. После каждого «дня» все записи ученика сдвигаются в прошлое. Поэтому статусы пути,
карта навыков, XP, ритм и журнал ошибок получаются той же логикой, что у живого ученика.

Запуск (пересоздаёт обоих учеников с нуля; другие пользователи не затрагиваются):
    DEMO_PASSWORD=... python -m app.demo_seed
Пароль обязателен и не хранится в коде: на общем стенде демо-аккаунты не должны открываться известным паролем.
"""
import asyncio
import os
import sys
from dataclasses import dataclass, field
from datetime import timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import Date, DateTime, delete, select, update

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.core.write_limit import user_write_limit
import app.db.session as db_session
from app.db.session import Base
from app.main import app
from app.models.trainer import TrainerTask
from app.models.user import User

MASHA = "demo_masha@example.com"
DIMA = "demo_dima@example.com"
WRONG = "-99999"  # заведомо неверный ответ


@dataclass
class Day:
    """Что ученик делает в один день; `ago` — сколько дней назад это было."""
    ago: int
    actions: list[tuple] = field(default_factory=list)


# Сценарий «Маши». Интервалы повторения: первое — через 7 дней, следующее — через 21 (app/core/path.py).
MASHA_DAYS = [
    Day(30, [("goal", 4), ("placement",)]),
    Day(29, [("lesson", "Проценты", {"wrong": 2})]),
    Day(20, [("lesson", "Уравнения", {"wrong": 3})]),
    Day(12, [("review", "Проценты")]),              # 2 подтверждения → следующее повторение через 21 день
    Day(9, [("review", "Уравнения"), ("lesson", "Вероятность", {"wrong": 1})]),  # Вероятность: 1 подтверждение, 9 ≥ 7 → «пора повторить»
    Day(1, [("partial", "Неравенства")]),           # начато, две ошибки, прервано → «в работе», на карте — «практика»
]


async def _correct_answers() -> dict[str, str]:
    async with db_session.AsyncSessionLocal() as db:
        rows = (await db.execute(select(TrainerTask.id, TrainerTask.correct_answer))).all()
    return {str(i): a for i, a in rows}


class Student:
    def __init__(self, client: AsyncClient, user: User):
        self.client = client
        self.headers = {"Authorization": f"Bearer {create_access_token(user.id, user.token_version)}"}
        self.answers: dict[str, str] = {}

    async def call(self, method: str, url: str, **kw):
        resp = await self.client.request(method, f"/api/v1{url}", headers=self.headers, **kw)
        if resp.status_code >= 400:
            raise RuntimeError(f"{method} {url} → {resp.status_code}: {resp.text[:200]}")
        return resp.json() if resp.content else None

    async def answer_for(self, task_id: str, correct: bool) -> str:
        if not correct:
            return WRONG
        if task_id not in self.answers:
            self.answers = await _correct_answers()
        return self.answers[task_id]

    async def goal(self, grade: int | None):
        await self.call("PUT", "/progress/goal", json={"target_grade": grade, "rhythm_goal": 3, "study_days": [0, 2, 4]})

    async def placement(self):
        step = await self.call("POST", "/placement")
        n = 0
        while not step["done"] and step["task"]:
            # Сильные стороны — Проценты и Вероятность, пробелы — в функциях: два неверных из каждых пяти.
            correct = n % 5 not in (3, 4)
            step = await self.call("POST", f"/placement/{step['id']}/answer",
                                   json={"task_id": step["task"]["id"], "answer": await self.answer_for(step["task"]["id"], correct)})
            n += 1
        await self.call("POST", f"/placement/{step['id']}/finish")

    async def lesson(self, topic: str, mode: str = "lesson", wrong: int = 0, stop_after: int | None = None):
        """Проходит занятие до конца: в чеке и контроле — верно, в тренировке — `wrong` ошибок в начале.
        `stop_after` — прервать после стольких ответов (занятие останется «в работе»)."""
        step = await self.call("POST", "/lessons", json={"topic": topic, "mode": mode})
        answered = 0
        for _ in range(200):  # предохранитель от бесконечного цикла при изменении правил занятия
            phase = step["phase"]
            if phase == "done":
                break
            if stop_after is not None and answered >= stop_after:
                await self.call("POST", f"/lessons/{step['id']}/finish")
                return
            if phase in ("check", "training", "control", "review") and step["task"]:
                correct = not (phase == "training" and wrong > 0)
                if not correct:
                    wrong -= 1
                await self.call("POST", f"/lessons/{step['id']}/answer",
                                json={"task_id": step["task"]["id"], "answer": await self.answer_for(step["task"]["id"], correct)})
                answered += 1
                step = await self.call("GET", f"/lessons/{step['id']}/next")
            elif phase == "branch":
                actions = step["branch"]["actions"]
                step = await self.call("POST", f"/lessons/{step['id']}/action",
                                       json={"action": "train" if "train" in actions else actions[0]})
            elif phase == "block_break":
                step = await self.call("POST", f"/lessons/{step['id']}/action", json={"action": "continue"})
            elif phase == "stuck":
                step = await self.call("POST", f"/lessons/{step['id']}/action", json={"action": "keep_going"})
            else:
                raise RuntimeError(f"неожиданный этап занятия: {phase}")
        else:
            raise RuntimeError(f"занятие «{topic}» не завершилось за 200 шагов")
        await self.call("POST", f"/lessons/{step['id']}/finish")

    async def run(self, action: tuple):
        kind, *args = action
        if kind == "goal":
            await self.goal(args[0])
        elif kind == "placement":
            await self.placement()
        elif kind == "lesson":
            await self.lesson(args[0], wrong=args[1].get("wrong", 0))
        elif kind == "review":
            await self.lesson(args[0], mode="review")
        elif kind == "partial":
            await self.lesson(args[0], wrong=2, stop_after=6)


async def _shift_into_past(user_id, days: int) -> None:
    """Сдвигает все даты ученика на `days` дней назад — во всех таблицах с user_id и в самой строке users."""
    delta = timedelta(days=days)
    async with db_session.AsyncSessionLocal() as db:
        for table in Base.metadata.sorted_tables:
            key = table.c.get("user_id") if table.name != "users" else table.c.id
            if key is None:
                continue
            cols = [c for c in table.columns if isinstance(c.type, (DateTime, Date))]
            if cols:
                await db.execute(update(table).where(key == user_id).values({c.name: c - delta for c in cols}))
        await db.commit()


async def _recreate(email: str, password: str) -> User:
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.email == email))  # каскадом уходят все данные ученика
        user = User(email=email, password_hash=hash_password(password), grade=9, parental_consent_given=True)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


async def seed(password: str) -> None:
    app.dependency_overrides[user_write_limit] = lambda: None  # скрипт проходит десятки занятий подряд
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://demo") as client:
            masha = await _recreate(MASHA, password)
            student = Student(client, masha)
            for i, day in enumerate(MASHA_DAYS):
                for action in day.actions:
                    await student.run(action)
                next_ago = MASHA_DAYS[i + 1].ago if i + 1 < len(MASHA_DAYS) else 0
                await _shift_into_past(masha.id, day.ago - next_ago)
            print(f"{MASHA}: история за 30 дней готова")

            dima = await _recreate(DIMA, password)
            await Student(client, dima).goal(None)
            print(f"{DIMA}: цель задана, путь чистый")
    finally:
        app.dependency_overrides.pop(user_write_limit, None)


def main() -> int:
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 8:
        print("Задайте DEMO_PASSWORD (не короче 8 символов): python -m app.demo_seed", file=sys.stderr)
        return 2
    # История строится по прежней диагностике (по темам пути, задания нашего банка с известными ответами);
    # диагностика по номерам ОГЭ (app/core/placement_oge.py) выбирает задания в сервисе Валентины.
    settings.oge_placement_enabled = False
    asyncio.run(seed(password))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
