"""
Замер задержек API под нагрузкой — инструмент для инженерных гипотез
(docs/product/archive/hypotheses-engineering-2026-10.md). Повторяемо: один и тот же сценарий, заданные
число одновременных учеников и размер истории, на выходе p50/p95/p99 и доля ошибок по каждому запросу.

  python -m scripts.bench_api lesson --users 50 --history 0       # цикл занятия
  python -m scripts.bench_api lesson --users 50 --history 2000    # то же при большой истории попыток
  python -m scripts.bench_api chat --users 10 --msgs 8            # чат через backend
  python -m scripts.bench_api chat --users 10 --msgs 8 --direct-ai http://127.0.0.1:8100
                                                                  # + тот же чат напрямую в axiom-ai (baseline «transport-only»)

Что делает: создаёт пользователей bench_*@bench.local прямо в БД (регистрация ограничена 5/час с IP),
выпускает им токены тем же кодом, что и backend, при --history засевает попытки, гонит сценарий и
по умолчанию удаляет пользователей (данные учеников каскадно). Работает ТОЛЬКО с локальной БД.

Замер честен лишь при зафиксированном окружении: запишите железо, число воркеров, режим --reload,
размер БД. Прогревочный прогон одного ученика не учитывается.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import platform
import random
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_DB = "postgresql+asyncpg://axiom:axiom@localhost:5432/axiom"


def _bootstrap_env(db_url: str) -> None:
    """Секрет JWT берём из .env репозитория (тот, которым подписывает работающий backend)."""
    from dotenv import dotenv_values

    env = dotenv_values(ROOT.parent / ".env")
    os.environ["DATABASE_URL"] = db_url
    os.environ.setdefault("JWT_SECRET", env.get("JWT_SECRET") or "")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")


def _assert_local(db_url: str) -> None:
    host = db_url.split("@", 1)[-1].split("/", 1)[0].split(":")[0]
    if host not in ("localhost", "127.0.0.1"):
        raise SystemExit(f"Отказ: замер создаёт пользователей и пишет попытки, а БД «{host}» не локальная.")


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return float("nan")
    return sorted_values[max(0, math.ceil(p * len(sorted_values)) - 1)]


class Recorder:
    def __init__(self) -> None:
        self.samples: dict[str, list[tuple[float, int]]] = defaultdict(list)
        self.counters: dict[str, int] = defaultdict(int)   # ai_used, visual_spec — для чата
        self.lengths: list[int] = []                       # длины ответов, символов

    def add(self, label: str, seconds: float, status: int) -> None:
        self.samples[label].append((seconds, status))

    def report(self) -> dict[str, dict]:
        out = {}
        for label, rows in sorted(self.samples.items()):
            times = sorted(s for s, _ in rows)
            errors = sum(1 for _, st in rows if st >= 400 or st == 0)
            out[label] = {
                "n": len(rows), "p50_ms": round(percentile(times, 0.50) * 1000), "p95_ms": round(percentile(times, 0.95) * 1000),
                "p99_ms": round(percentile(times, 0.99) * 1000), "max_ms": round(times[-1] * 1000),
                "min_ms": round(times[0] * 1000), "mean_ms": round(sum(times) / len(times) * 1000),
                "over_5s_pct": round(100 * sum(1 for t in times if t > 5) / len(times), 1),
                "raw_ms": [round(t * 1000) for t in times],
                "error_rate_pct": round(100 * errors / len(rows), 2),
            }
        return out


def print_table(title: str, report: dict[str, dict]) -> None:
    print(f"\n{title}")
    print(f"{'запрос':34}{'n':>6}{'min':>8}{'p50':>8}{'mean':>8}{'p95':>8}{'p99':>8}{'max':>8}{'err%':>7}")
    for label, r in report.items():
        print(f"{label:34}{r['n']:>6}{r['min_ms']:>8}{r['p50_ms']:>8}{r['mean_ms']:>8}{r['p95_ms']:>8}{r['p99_ms']:>8}{r['max_ms']:>8}{r['error_rate_pct']:>7}")


async def timed(client, rec: Recorder, label: str, method: str, url: str, **kw):
    started = time.perf_counter()
    try:
        resp = await client.request(method, url, **kw)
        status = resp.status_code
    except Exception:
        resp, status = None, 0
    rec.add(label, time.perf_counter() - started, status)
    return resp


# --- пользователи -------------------------------------------------------------------------------


async def create_users(n: int, history: int, tag: str) -> list[tuple[uuid.UUID, str]]:
    from sqlalchemy import text

    from app.core.security import create_access_token
    from app.db.session import AsyncSessionLocal
    from app.models.user import User

    users = []
    async with AsyncSessionLocal() as db:
        for i in range(n):
            u = User(email=f"bench_{tag}_{i}@bench.local", password_hash="x", grade=9, parental_consent_given=True)
            db.add(u)
            users.append(u)
        await db.flush()
        if history:
            # history попыток на ученика по случайным заданиям математики (неверные: журнал ошибок не засеваем)
            for u in users:
                await db.execute(text("""
                    INSERT INTO task_attempts (id, user_id, task_id, submitted_answer, is_correct, created_at)
                    SELECT gen_random_uuid(), :uid, t.id, '1', false, now() - (n || ' seconds')::interval
                    FROM generate_series(1, :h) AS n
                    CROSS JOIN LATERAL (SELECT id FROM trainer_tasks WHERE subject = 'math' AND n > 0
                                        ORDER BY random() LIMIT 1) t
                """), {"uid": u.id, "h": history})
        await db.commit()
        return [(u.id, create_access_token(u.id)) for u in users]


async def delete_users(tag: str) -> None:
    from sqlalchemy import text

    from app.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        await db.execute(text("DELETE FROM users WHERE email LIKE :p"), {"p": f"bench\\_{tag}\\_%@bench.local"})
        await db.commit()


# --- сценарии -----------------------------------------------------------------------------------


async def lesson_user(client, rec: Recorder, token: str, think: float = 0.0) -> None:
    """Занятие «Проценты»: чек (4 ответа) → «с нуля» → тренировка до зависания. ~17 запросов.
    think — среднее «время на размышление» перед ответом, с (0.5–1.5 от среднего); 0 — жёсткий замер без пауз."""
    h = {"Authorization": f"Bearer {token}"}
    r = await timed(client, rec, "POST /lessons (старт)", "POST", "/api/v1/lessons", headers=h, json={"topic": "Проценты"})
    if r is None or r.status_code != 200:
        return
    step = r.json()
    lesson_id = step["id"]
    for _ in range(30):
        task = step.get("task")
        if task:
            if think:
                await asyncio.sleep(think * random.uniform(0.5, 1.5))
            r = await timed(client, rec, "POST /lessons/{id}/answer", "POST", f"/api/v1/lessons/{lesson_id}/answer",
                            headers=h, json={"task_id": task["id"], "answer": "-99999"})
            if r is None or r.status_code != 200:
                return
            r = await timed(client, rec, "GET /lessons/{id}/next", "GET", f"/api/v1/lessons/{lesson_id}/next", headers=h)
        elif step.get("phase") == "branch":
            r = None
            for act in ("intro_done", "start_training"):
                r = await timed(client, rec, "POST /lessons/{id}/action", "POST", f"/api/v1/lessons/{lesson_id}/action",
                                headers=h, json={"action": act})
                if r is not None and r.status_code == 200:
                    break
        else:
            return
        if r is None or r.status_code != 200:
            return
        step = r.json()


QUESTIONS = [
    "Как решать линейные уравнения? Объясни коротко.",
    "Найди 35% от 180 и объясни, как считать проценты.",
    "Реши систему x + y = 10, x - y = 2.",
    "Как решить неравенство 2x + 9 <= 1? Запиши ответ интервалом.",
    "Найди разность арифметической прогрессии 12, 9, 6 и сумму первых 5 членов.",
    "Реши квадратное уравнение x^2 - 5x + 6 = 0.",
    "Нарисуй график функции y = x^2 - 4 и найди нули.",
    "Какова вероятность выбрать число, кратное 3, среди чисел от 1 до 12?",
    "Объясни, чем отличается функция y = 2x + 1 от y = -x + 3 на графике.",
    "Почему при делении неравенства на отрицательное число знак меняется?",
]


async def chat_user(client, rec: Recorder, token: str, msgs: int, fresh: bool = False, offset: int = 0) -> None:
    """msgs сообщений от одного ученика. fresh — каждое в новой сессии (история не растёт, замеряется «чистый» ответ)."""
    h = {"Authorization": f"Bearer {token}"}
    session_id = None
    for i in range(msgs):
        body = {"message": QUESTIONS[(offset + i) % len(QUESTIONS)]}
        body.update({"session_id": session_id} if (session_id and not fresh) else {"subject": "math"})
        r = await timed(client, rec, "POST /assistant/chat", "POST", "/api/v1/assistant/chat", headers=h, json=body)
        if r is not None and r.status_code == 200:
            data = r.json()
            session_id = data["session_id"]
            rec.counters["ai_used=true" if data.get("ai_used") else "ai_used=false"] += 1
            rec.counters["visual_spec"] += 1 if data.get("visual_spec") else 0
            rec.lengths.append(len(data.get("answer", "")))


async def direct_ai_user(client, rec: Recorder, url: str, token: str | None, msgs: int, offset: int = 0) -> None:
    h = {"X-Service-Token": token} if token else {}
    for i in range(msgs):
        await timed(client, rec, "POST axiom-ai /ai-tutor/chat (напрямую)", "POST", f"{url}/api/ai-tutor/chat", headers=h,
                    json={"message": QUESTIONS[(offset + i) % len(QUESTIONS)], "history": []})


# --- запуск -------------------------------------------------------------------------------------


async def run(args) -> int:
    import httpx

    tag = uuid.uuid4().hex[:6]
    if args.tokens:   # готовые токены (стенд с недоступной с хоста БД): пользователей не создаём и не удаляем
        tokens = json.loads(Path(args.tokens).read_text(encoding="utf-8"))
        if len(tokens) < args.users + 1:
            raise SystemExit(f"В {args.tokens} токенов {len(tokens)}, нужно {args.users + 1} (ученики + один на прогрев).")
        users = [(None, t) for t in tokens[: args.users + 1]]
    else:
        users = await create_users(args.users + 1, args.history, tag)  # +1 — прогрев
    warm, users = users[0], users[1:]
    try:
        limits = httpx.Limits(max_connections=max(args.users * 2, 20))
        async with httpx.AsyncClient(base_url=args.api, timeout=args.timeout, trust_env=False, limits=limits) as client:
            scenario = (lambda rec, t, i: lesson_user(client, rec, t, args.think)) if args.cmd == "lesson"                 else (lambda rec, t, i: chat_user(client, rec, t, args.msgs, args.fresh, offset=i))
            # прогрев: импорты, пул соединений, кэши (в чате — ещё и первая загрузка модели эмбеддингов).
            # В основную статистику не входит, но для чата печатается отдельно: это «холодный» первый запрос.
            cold = Recorder()
            if args.cmd == "chat":
                await chat_user(client, cold, warm[1], 1, True)
                print_table("холодный первый запрос (не входит в статистику ниже)", cold.report())
            else:
                await scenario(cold, warm[1], 0)

            rec = Recorder()
            started = time.perf_counter()

            async def staggered(i: int, token: str) -> None:
                if args.ramp:
                    await asyncio.sleep(args.ramp * i / max(len(users), 1))  # ученики приходят постепенно, а не в одну миллисекунду
                await scenario(rec, token, i)

            await asyncio.gather(*(staggered(i, token) for i, (_, token) in enumerate(users)))
            wall = time.perf_counter() - started
            title = (f"{args.cmd}: учеников одновременно={args.users}, история попыток={args.history}, "
                     f"пауза на размышление={args.think} с, вход за {args.ramp} с, wall={wall:.1f} с")
            print_table(title, rec.report())
            if rec.counters:
                mean_len = round(sum(rec.lengths) / len(rec.lengths)) if rec.lengths else 0
                print(f"ответы: {dict(rec.counters)}; средняя длина ответа {mean_len} символов")
            result = {"counters": dict(rec.counters), "scenario": args.cmd, "users": args.users, "history": args.history, "think_s": args.think, "ramp_s": args.ramp, "wall_s": round(wall, 1),
                      "env": {"platform": platform.platform(), "cpus": os.cpu_count()}, "report": rec.report()}

            if args.cmd == "chat" and args.direct_ai:
                base = Recorder()
                await asyncio.gather(*(direct_ai_user(client, base, args.direct_ai, args.ai_token, args.msgs, i)
                                       for i, _ in enumerate(users)))
                print_table("baseline: тот же чат напрямую в axiom-ai (без нашего backend)", base.report())
                result["baseline_direct_ai"] = base.report()
        if args.out:
            Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        if not args.keep and not args.tokens:   # с готовыми токенами пользователей в хостовой БД мы не создавали
            await delete_users(tag)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["lesson", "chat"])
    ap.add_argument("--users", type=int, default=10, help="одновременных учеников")
    ap.add_argument("--history", type=int, default=0, help="попыток в истории каждого ученика (засев в БД)")
    ap.add_argument("--think", type=float, default=0.0, help="среднее время на размышление перед ответом, с (lesson)")
    ap.add_argument("--ramp", type=float, default=0.0, help="за сколько секунд ученики равномерно входят (0 — все сразу)")
    ap.add_argument("--msgs", type=int, default=8, help="сообщений на ученика (chat; лимит чата — 30/час на ученика)")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--direct-ai", default="", help="адрес axiom-ai для baseline чата без backend")
    ap.add_argument("--ai-token", default=os.environ.get("AXIOM_SERVICE_TOKEN"))
    ap.add_argument("--db-url", default=DEFAULT_DB)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--tokens", default="", help="JSON-список готовых токенов (scripts/mint_bench_tokens.py) вместо создания пользователей в БД")
    ap.add_argument("--fresh", action="store_true", help="chat: каждое сообщение в новой сессии (история не растёт)")
    ap.add_argument("--keep", action="store_true", help="не удалять созданных пользователей")
    ap.add_argument("--out", default="", help="сохранить результат в JSON")
    args = ap.parse_args()
    if not args.tokens:
        _assert_local(args.db_url)
        _bootstrap_env(args.db_url)
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
