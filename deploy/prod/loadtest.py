"""Нагрузочный тест учебных страниц (гипотеза HB3, docs/product/archive/hypotheses-engineering-2026-10.md): выдержит ли один процесс
backend на сервере с 10 % процессора пилот на ~100 учеников.

Виртуальный ученик ходит как настоящий: путь → прогресс → «Пятиминутка» и ответ → номер ОГЭ и ответ → прогноз →
каталог навыков → урок → задание практики, с паузами между действиями. Вызовов модели нет (бюджет GigaChat). Ступени: 10 → 30 → 60 → 100
учеников. На каждой — запросов в секунду, p50/p95 и ошибки.

    python deploy/prod/loadtest.py http://localhost:18080 tokens.json [секунд на ступень] [пауза_мин] [пауза_макс]
    python deploy/prod/loadtest.py http://localhost:18080 tokens.json class [секунд] [новых учеников]

Режим class: 30 учеников решают задания, а новый класс за это же время открывает прогноз, регистрируется и входит с
одного адреса. Проверка пароля нагружает процессор, и видно, ждут ли её остальные. Счётчики лимитов по IP живут час:
перед повтором на стенде очистите Redis. Только для стенда, не для сайта.

Токены — deploy/prod/loadtest_users.py (create). После теста — delete.
"""
import asyncio
import json
import random
import sys
import time
from collections import defaultdict

import httpx

BASE, TOKENS = sys.argv[1], json.load(open(sys.argv[2]))
CLASS_MODE = len(sys.argv) > 3 and sys.argv[3] == "class"
ARGS = sys.argv[4:] if CLASS_MODE else sys.argv[3:]
STAGE_SECONDS = int(ARGS[0]) if ARGS else 60
NEWCOMERS = int(ARGS[1]) if CLASS_MODE and len(ARGS) > 1 else 30
THINK = (float(ARGS[1]), float(ARGS[2])) if not CLASS_MODE and len(ARGS) > 2 else (2.0, 6.0)
STAGES = [10, 30, 60, 100]

samples: list[tuple[float, str, int, float]] = []   # (момент, эндпоинт, статус, секунды)


async def call(client, method, path, label, **kw):
    start = time.perf_counter()
    try:
        r = await client.request(method, path, **kw)
        status = r.status_code
    except httpx.HTTPError:
        r, status = None, 0
    samples.append((time.time(), label, status, time.perf_counter() - start))
    return r if r is not None and status < 400 else None


async def student(token: str, stop_at: float):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(base_url=BASE, headers=headers, timeout=30, trust_env=False) as c:
        while time.time() < stop_at:
            await call(c, "GET", "/api/v1/auth/me", "auth/me")
            await call(c, "GET", "/api/v1/path", "path")
            await call(c, "GET", "/api/v1/progress/me", "progress/me")
            await asyncio.sleep(random.uniform(*THINK))
            daily = await call(c, "GET", "/api/v1/daily", "daily")
            if daily:
                todo = [t for t in daily.json()["tasks"] if t.get("answered") is None]
                if todo:
                    await asyncio.sleep(random.uniform(*THINK))
                    await call(c, "POST", "/api/v1/daily/answer", "daily/answer",
                               json={"task_id": todo[0]["id"], "answer": str(random.randint(1, 4))})
            await asyncio.sleep(random.uniform(*THINK))
            n = random.randint(6, 19)   # 1–5 решаются блоком с общим условием (/oge/blocks), отдельно — 422
            number = await call(c, "GET", f"/api/v1/oge/numbers/{n}", "oge/numbers/{n}")
            if number and number.json().get("tasks"):
                task = random.choice(number.json()["tasks"])
                await asyncio.sleep(random.uniform(*THINK))
                await call(c, "POST", "/api/v1/oge/answer", "oge/answer",
                           json={"task_id": task["id"], "answer": str(random.randint(1, 4))})
            await asyncio.sleep(random.uniform(*THINK))
            await call(c, "GET", "/api/v1/progress/oge-forecast", "oge-forecast")
            await call(c, "GET", "/api/v1/skills/catalogue", "skills/catalogue")
            await asyncio.sleep(random.uniform(*THINK))
            lesson = await call(c, "GET", "/api/v1/topic-lessons", "topic-lessons")
            if lesson and lesson.json().get("recommended"):
                await call(c, "POST", "/api/v1/topic-lessons", "topic-lessons/start",
                           json={"lesson_id": lesson.json()["recommended"]["id"]})
            await asyncio.sleep(random.uniform(*THINK))
            number = random.choice([6, 7, 8])
            task = await call(c, "POST", f"/api/v1/practice/{number}/next", "practice/next", json={})
            if task:
                await asyncio.sleep(random.uniform(*THINK))
                await call(c, "POST", f"/api/v1/practice/{number}/check", "practice/check",
                           json={"task_id": task.json()["id"], "answer": str(random.randint(1, 4))})
            await asyncio.sleep(random.uniform(*THINK))


async def newcomer(i: int, delay: float):
    """Новый ученик класса: прогноз, регистрация и сразу вход, как делает форма на сайте."""
    await asyncio.sleep(delay)
    account = {"email": f"loadtest-new-{int(time.time())}-{i}@example.com", "password": f"loadtest-{random.random()}"}
    async with httpx.AsyncClient(base_url=BASE, timeout=30, trust_env=False) as c:
        await call(c, "POST", "/api/v1/quiz", "вход: прогноз")
        await call(c, "POST", "/api/v1/auth/register", "вход: регистрация",
                   json={**account, "grade": 9, "parental_consent": True})
        await call(c, "POST", "/api/v1/auth/login", "вход: пароль", json=account)


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p / 100 * len(values)))] if values else 0.0


def report(stage_users, t0, t1):
    rows = [s for s in samples if t0 <= s[0] < t1]
    errors = sum(1 for s in rows if s[2] == 0 or s[2] >= 400)
    lat = [s[3] for s in rows]
    print(f"\n== {stage_users}{'' if CLASS_MODE else ' учеников'}: {len(rows) / (t1 - t0):.1f} запр/с, p50 {pct(lat, 50) * 1000:.0f} мс, "
          f"p95 {pct(lat, 95) * 1000:.0f} мс, ошибок {errors} из {len(rows)}")
    by = defaultdict(list)
    for s in rows:
        by[s[1]].append(s)
    for label, ss in sorted(by.items()):
        bad = Counter_like([s[2] for s in ss if s[2] == 0 or s[2] >= 400])
        print(f"   {label:18} n={len(ss):4}  p50 {pct([s[3] for s in ss], 50) * 1000:6.0f}  "
              f"p95 {pct([s[3] for s in ss], 95) * 1000:6.0f} мс  {bad}")


def Counter_like(statuses):
    out = defaultdict(int)
    for s in statuses:
        out[s] += 1
    return ("ошибки " + ", ".join(f"{k}×{v}" for k, v in sorted(out.items()))) if out else ""


async def class_arrives():
    end = time.time() + 15 + STAGE_SECONDS * 2 + 60
    tasks = [asyncio.create_task(student(t, end)) for t in TOKENS[:30]]
    await asyncio.sleep(15)     # разгон
    for title, arriving in (("30 решают задания", 0), (f"30 решают, {NEWCOMERS} новых входят", NEWCOMERS)):
        t0 = time.time()
        # половина класса приходит в первые секунды («все открыли сайт»), остальные – до конца минуты
        came = [asyncio.create_task(newcomer(i, random.uniform(0, 5 if i % 2 else STAGE_SECONDS * 0.8))) for i in range(arriving)]
        await asyncio.sleep(STAGE_SECONDS)
        await asyncio.gather(*came)
        rows = [s for s in samples if t0 <= s[0] and not s[1].startswith("вход")]
        print(f"\n#### {title}. Учебные страницы: p95 {pct([s[3] for s in rows], 95) * 1000:.0f} мс, "
              f"максимум {max(s[3] for s in rows) * 1000:.0f} мс")
        report(title, t0, time.time())
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def main():
    if CLASS_MODE:
        return await class_arrives()
    tasks = []
    for users in STAGES:
        t0 = time.time()
        stop_stage = t0 + STAGE_SECONDS
        # каждая ступень добавляет учеников к уже идущим — нагрузка нарастает, как при наплыве
        while len(tasks) < users:
            tasks.append(asyncio.create_task(student(TOKENS[len(tasks)], t0 + STAGE_SECONDS * (len(STAGES) + 1))))
            await asyncio.sleep(0.05)
        await asyncio.sleep(max(0.0, stop_stage - time.time()))
        report(users, t0 + 10, time.time())   # первые 10 с ступени — разгон, не считаем
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


asyncio.run(main())
