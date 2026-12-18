"""Замер E3: теряются ли и задваиваются ли ответы ученика при плохой связи (docs/qa/e3-answers-bad-network.md).

10 учеников (браузерных контекстов) дают по 100 ответов: 50 в практике №9 и 50 в заданиях ОГЭ №9. Связь между
браузерами и сайтом: медленный 3G (Chrome: задержка 2000 мс, 400 кбит/с в обе стороны), потеря 5 % пакетов
и обрывы на 3–15 с (iptables только для адреса стенда). Каждый ответ — уникальное число, поэтому после прогона его
можно найти в базе: 0 строк — ответ потерян, 2 и больше — задвоен.

Поведение ученика (текущий сайт, исходный вариант): ввёл ответ, нажал «Проверить»/«Ответить». Если сайт показал
«Не получилось проверить…» — через 5 с нажимает ещё раз (ответ остаётся в поле). Если проверка висит дольше 60 с —
перезагружает страницу и отправляет тот же ответ заново. После 5 попыток сдаётся. Это и есть «отправлять вручную».

Запуск (из корня репозитория, см. документ): docker compose -f docker-compose.yml -f docs/qa/e3/docker-compose.e3.yml
--profile e3 run --rm --no-deps runner python run_e3.py [--clean] [--students 10] [--answers 50]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import secrets
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import Browser, Page, async_playwright

STAND = os.environ.get("STAND_URL", "http://stand")
HEADERS = {"X-Requested-With": "axiom"}           # защитный заголовок API (axiom-frontend/lib/api.ts)
SLOW_3G = {"offline": False, "latency": 2000, "downloadThroughput": 400_000 / 8, "uploadThroughput": 400_000 / 8}
PATIENCE = {"s": 60}   # столько ученик ждёт крутящуюся проверку, потом перезагружает страницу (--patience)
RETRY_PAUSE_S = 5      # пауза перед повторным нажатием после ошибки
MAX_TRIES = 5          # после стольких попыток ученик сдаётся
LOSS = 0.05
OUTAGE_S = (3, 15)
GAP_S = (20, 60)
OUT = Path(__file__).parent / "results"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ipt(*args: str) -> None:
    subprocess.run(["iptables", *args], check=True)


class Network:
    """Плохая связь между браузерами и стендом: случайная потеря пакетов и обрывы по расписанию."""

    def __init__(self, seed: int):
        self.ip = socket.gethostbyname(STAND.split("//", 1)[1].split(":")[0])
        self.rng = random.Random(seed)
        self.outages: list[tuple[float, float]] = []

    def setup(self) -> None:
        ipt("-N", "E3")
        ipt("-I", "OUTPUT", "-d", self.ip, "-j", "E3")
        ipt("-I", "INPUT", "-s", self.ip, "-j", "E3")
        ipt("-A", "E3", "-m", "statistic", "--mode", "random", "--probability", str(LOSS), "-j", "DROP")

    def teardown(self) -> None:
        for args in (["-D", "OUTPUT", "-d", self.ip, "-j", "E3"], ["-D", "INPUT", "-s", self.ip, "-j", "E3"],
                     ["-F", "E3"], ["-X", "E3"]):
            subprocess.run(["iptables", *args], check=False)

    async def outages_loop(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), self.rng.uniform(*GAP_S))
                return
            except asyncio.TimeoutError:
                pass
            dur = self.rng.uniform(*OUTAGE_S)
            start = time.time()
            ipt("-I", "E3", "1", "-j", "DROP")
            await asyncio.sleep(dur)
            ipt("-D", "E3", "-j", "DROP")
            self.outages.append((start, time.time()))


async def goto(page: Page, path: str) -> None:
    """Открыть страницу; при обрыве — пробовать снова, как ученик, который жмёт «обновить»."""
    for _ in range(20):
        try:
            await page.goto(STAND + path, wait_until="domcontentloaded", timeout=45_000)
            return
        except Exception:
            await asyncio.sleep(RETRY_PAUSE_S)
    raise RuntimeError(f"не открылась {path}")


class Section:
    """Как ученик отвечает в разделе сайта: где поле, какая кнопка, какой текст ошибки."""
    name = ""
    path = ""
    error_text = ""

    async def open(self, page: Page) -> None:
        await goto(page, self.path)

    def field(self, page: Page):
        raise NotImplementedError

    def submit(self, page: Page):
        raise NotImplementedError

    async def after_result(self, page: Page) -> None:
        pass


class Practice(Section):
    name, path, error_text = "practice", "/practice?number=9", "Не получилось проверить"

    async def open(self, page: Page) -> None:
        await goto(page, self.path)
        start = page.get_by_role("button", name=re.compile(r"^(Начать|Продолжить)"))
        field = page.locator("#practice-answer")
        for _ in range(60):
            if await field.count() and await field.is_visible():
                return
            if await start.count() and await start.first.is_visible():
                await start.first.click()
            await asyncio.sleep(1)
        raise RuntimeError("практика не открылась")

    def field(self, page: Page):
        return page.locator("#practice-answer")

    def submit(self, page: Page):
        return page.get_by_role("button", name=re.compile(r"^(Проверить|Проверяем)"))

    async def after_result(self, page: Page) -> None:
        nxt = page.get_by_role("button", name="Дальше")
        if await nxt.count() and await nxt.first.is_visible():
            await nxt.first.click()


class Oge(Section):
    name, path, error_text = "oge", "/oge?number=9", "Не получилось проверить ответ"

    async def open(self, page: Page) -> None:
        await goto(page, self.path)
        await self.field(page).wait_for(timeout=60_000)

    def field(self, page: Page):
        return page.get_by_label(re.compile(r"^Ответ на задание")).first

    def submit(self, page: Page):
        return page.get_by_role("button", name=re.compile(r"^(Ответить|Проверяем)")).first

    async def after_result(self, page: Page) -> None:
        for name in ("Ещё раз", "Следующее", "Другое задание", "Дальше"):
            b = page.get_by_role("button", name=re.compile("^" + name))
            if await b.count() and await b.first.is_visible():
                await b.first.click()
                return


async def busy(page: Page, section: Section) -> bool:
    b = section.submit(page)
    return bool(await b.count()) and "Проверяем" in (await b.inner_text())


async def answer_once(page: Page, section: Section, value: str, rec: dict) -> str:
    """Одна попытка: ввести, нажать, дождаться итога. Возвращает done | error | hung."""
    await section.field(page).fill(value, timeout=30_000)
    rec["clicks"].append(time.time())
    await section.submit(page).click(timeout=30_000)
    deadline = time.time() + PATIENCE["s"]
    await asyncio.sleep(0.3)
    while time.time() < deadline:
        if not await busy(page, section):
            err = page.get_by_text(section.error_text)
            return "error" if (await err.count() and await err.first.is_visible()) else "done"
        await asyncio.sleep(0.5)
    return "hung"


async def student(i: int, browser: Browser, run: str, n_answers: int, clean: bool, records: list) -> None:
    email, password = f"e3_{run}_{i:02d}@example.com", secrets.token_urlsafe(12)
    ctx = await browser.new_context(base_url=STAND, viewport={"width": 390, "height": 844}, locale="ru-RU")
    r = await ctx.request.post("/api/v1/auth/register", headers=HEADERS,
                               data={"email": email, "password": password, "grade": 9, "parental_consent": True})
    assert r.ok, f"регистрация {email}: {r.status} {await r.text()}"
    r = await ctx.request.post("/api/v1/auth/login", headers=HEADERS, data={"email": email, "password": password})
    assert r.ok, f"вход {email}: {r.status}"
    page = await ctx.new_page()
    if not clean:
        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Network.enable")
        await cdp.send("Network.emulateNetworkConditions", SLOW_3G)
    rng = random.Random(f"{run}-{i}")
    for section in (Practice(), Oge()):
        await section.open(page)
        for k in range(n_answers):
            value = f"7{run[-3:]}{i:02d}{k:03d}" if section.name == "practice" else f"8{run[-3:]}{i:02d}{k:03d}"
            rec = {"student": i, "email": email, "section": section.name, "answer": value,
                   "clicks": [], "reloads": 0, "outcome": None}
            records.append(rec)
            for _ in range(MAX_TRIES):
                try:
                    res = await answer_once(page, section, value, rec)
                except Exception as e:                 # поле или кнопка не появились — страница сломалась на обрыве
                    res = "hung"
                    rec.setdefault("errors", []).append(type(e).__name__)
                if res == "done":
                    rec["outcome"] = "done"
                    break
                if res == "error":
                    await asyncio.sleep(RETRY_PAUSE_S)
                    continue
                rec["reloads"] += 1                     # висит: ученик обновляет страницу и отправляет ответ снова
                await section.open(page)
            else:
                rec["outcome"] = "gave_up"
            rec["finished"] = time.time()
            try:
                await section.after_result(page)
                if rec["outcome"] == "gave_up":
                    await section.open(page)
            except Exception:
                await section.open(page)
            await asyncio.sleep(rng.uniform(2, 6))      # ученик читает итог и думает над следующим
        log(f"ученик {i}: {section.name} готово")
    await ctx.close()


def db_rows(run: str) -> dict[str, list[datetime]]:
    import psycopg
    url = re.sub(r"^postgresql\+\w+://", "postgresql://", os.environ["DATABASE_URL"])
    rows: dict[str, list[datetime]] = {}
    with psycopg.connect(url) as conn:
        for table, col in (("practice_attempts", "answer"), ("task_attempts", "submitted_answer")):
            for value, created in conn.execute(
                    f"SELECT a.{col}, a.created_at FROM {table} a JOIN users u ON u.id = a.user_id "
                    "WHERE u.email LIKE %s", (f"e3\\_{run}\\_%@example.com",)):
                rows.setdefault(value, []).append(created)
    return rows


def analyse(run: str, records: list, outages: list[tuple[float, float]], clean: bool, started: float) -> dict:
    rows = db_rows(run)
    out = {"run": run, "mode": "clean" if clean else "bad_network", "started": started, "outages": outages,
           "params": {"loss": LOSS, "outage_s": OUTAGE_S, "gap_s": GAP_S, "slow_3g": SLOW_3G, "patience_s": PATIENCE["s"],
                      "retry_pause_s": RETRY_PAUSE_S, "max_tries": MAX_TRIES}, "sections": {}}
    for sec in ("practice", "oge", "all"):
        recs = [r for r in records if sec == "all" or r["section"] == sec]
        counts = [len(rows.get(r["answer"], [])) for r in recs]
        lost = sum(c == 0 for c in counts)
        dup = sum(c >= 2 for c in counts)
        delays = []
        for r, c in zip(recs, counts):
            if c and r["clicks"]:
                first = r["clicks"][0]
                hit = next((e for s, e in outages if s <= first <= e), None)
                if hit:
                    delays.append(min(rows[r["answer"]]).timestamp() - hit)
        delays.sort()
        out["sections"][sec] = {
            "answers": len(recs), "lost": lost, "lost_pct": round(100 * lost / max(len(recs), 1), 2),
            "duplicated": dup, "extra_rows": sum(max(c - 1, 0) for c in counts),
            "gave_up": sum(r["outcome"] == "gave_up" for r in recs),
            "retried": sum(len(r["clicks"]) > 1 for r in recs), "reloads": sum(r["reloads"] for r in recs),
            "after_outage_n": len(delays),
            "after_outage_median_s": round(delays[len(delays) // 2], 1) if delays else None,
            "after_outage_p95_s": round(delays[int(0.95 * (len(delays) - 1))], 1) if delays else None,
        }
    return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true", help="без плохой связи: проверка стенда и подсчёта")
    ap.add_argument("--students", type=int, default=10)
    ap.add_argument("--answers", type=int, default=50, help="ответов в каждом разделе на ученика")
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--patience", type=int, default=60, help="через сколько секунд «Проверяем…» ученик обновляет страницу")
    args = ap.parse_args()
    PATIENCE["s"] = args.patience
    run = datetime.now().strftime("%m%d%H%M%S")[-6:]
    records: list = []
    net = Network(args.seed)
    stop = asyncio.Event()
    started = time.time()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        if not args.clean:
            net.teardown()
            net.setup()
        tasks = [asyncio.create_task(student(i, browser, run, args.answers, args.clean, records))
                 for i in range(args.students)]
        outages = None if args.clean else asyncio.create_task(net.outages_loop(stop))
        log(f"прогон {run}: {args.students} учеников × {2 * args.answers} ответов, "
            f"{'чистая связь' if args.clean else 'плохая связь'}")
        try:
            results = await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            stop.set()
            if outages:
                await outages
            net.teardown()
        for i, res in enumerate(results):
            if isinstance(res, Exception):
                log(f"ученик {i} не закончил: {res!r}")
        await browser.close()
    await asyncio.sleep(3)
    report = analyse(run, records, net.outages, args.clean, started)
    report["students_failed"] = [i for i, r in enumerate(results) if isinstance(r, Exception)]
    OUT.mkdir(exist_ok=True)
    (OUT / f"e3-{run}.json").write_text(json.dumps({"report": report, "records": records}, ensure_ascii=False,
                                                   indent=1, default=str), encoding="utf-8")
    log(json.dumps(report["sections"], ensure_ascii=False, indent=1))
    log(f"обрывов: {len(net.outages)}; файл: results/e3-{run}.json")


if __name__ == "__main__":
    asyncio.run(main())
