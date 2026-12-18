"""Замер E2: сколько ученик ждёт редактор части 2 и не тормозят ли ответы 1–19 (docs/qa/e2-part2-editor.md).

Один прогон — один ученик с пустым кэшем браузера: открывает вариант ОГЭ, отвечает на задания 1–19, нажимает
«Следующее задание →» и попадает на №20. Связь — «медленный 4G», процессор замедлен в 4 раза (Chrome DevTools).

Метрики прогона:
  editor_ready_ms — от нажатия «Следующее задание →» на №19 до момента, когда поле формулы (mathlive, <math-field>)
                    на №20 отрисовано и принимает ввод;
  check_ms        — по каждому заданию 1–19: от нажатия «Ответить» (или варианта ответа) до появления вердикта;
  inp_ms          — INP: самая долгая реакция страницы на нажатие или ввод за прогон (Event Timing API);
  editor_chunk    — скачивание модуля редактора: когда начато и сколько заняло (Resource Timing).

Запуск (из корня репозитория, см. документ):
docker compose -f docker-compose.yml -f docs/qa/e3/docker-compose.e3.yml --profile e3 run --rm --no-deps
  -v ./docs/qa/e2:/e2 -w /e2 runner python run_e2.py --label A --runs 10
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import secrets
import statistics
import time
from datetime import datetime
from pathlib import Path

from playwright.async_api import Page, async_playwright

STAND = os.environ.get("STAND_URL", "http://stand")
HEADERS = {"X-Requested-With": "axiom"}
# «Медленный 4G» Lighthouse: 150 мс, 1,6 Мбит/с вниз, 750 кбит/с вверх
SLOW_4G = {"offline": False, "latency": 150, "downloadThroughput": 1_600_000 / 8, "uploadThroughput": 750_000 / 8}
CPU_SLOWDOWN = 4
OUT = Path(__file__).parent / "results"

# Event Timing API: INP — самая долгая обработка взаимодействия (нажатие, ввод) за время жизни страницы
INP_OBSERVER = """
window.__e2 = {interactions: {}};
new PerformanceObserver((list) => {
  for (const e of list.getEntries()) {
    if (!e.interactionId) continue;
    const prev = window.__e2.interactions[e.interactionId] || 0;
    window.__e2.interactions[e.interactionId] = Math.max(prev, e.duration);
  }
}).observe({type: 'event', durationThreshold: 16, buffered: true});
"""

EDITOR_READY = """
() => {
  const f = document.querySelector('math-field');
  return !!(f && f.isConnected && f.shadowRoot && f.shadowRoot.childElementCount > 0 && f.getBoundingClientRect().height > 0);
}
"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


async def answer(page: Page, n: int, think: float) -> float:
    """Ответить на задание n. Возвращает мс от нажатия до вердикта."""
    card = page.locator(f'article[aria-label="Задание {n}"]')
    await card.wait_for(timeout=60_000)
    await asyncio.sleep(think)                                     # ученик читает условие и решает
    options = card.locator('ol[aria-label="Варианты ответа"] button')
    if await options.count():
        target = options.first
    else:
        await card.get_by_label(f"Ответ на задание {n}").fill("1")
        target = card.get_by_role("button", name="Ответить")
    started = time.perf_counter()
    await target.click()
    verdict = card.get_by_text(re.compile(r"^(Верно|Не сошлось|Неверно)")).or_(card.locator(".text-brick"))
    await verdict.first.wait_for(timeout=60_000)
    return (time.perf_counter() - started) * 1000


async def one_run(browser, i: int, label: str, think_s: tuple[float, float]) -> dict:
    ctx = await browser.new_context(base_url=STAND, viewport={"width": 390, "height": 844}, locale="ru-RU")
    email, password = f"e2_{label}_{datetime.now():%H%M%S}_{i:02d}@example.com", secrets.token_urlsafe(12)
    r = await ctx.request.post("/api/v1/auth/register", headers=HEADERS,
                               data={"email": email, "password": password, "grade": 9, "parental_consent": True})
    assert r.ok, f"регистрация: {r.status}"
    r = await ctx.request.post("/api/v1/auth/login", headers=HEADERS, data={"email": email, "password": password})
    assert r.ok, f"вход: {r.status}"
    page = await ctx.new_page()
    await page.add_init_script(INP_OBSERVER)
    cdp = await ctx.new_cdp_session(page)
    await cdp.send("Network.enable")
    await cdp.send("Network.emulateNetworkConditions", SLOW_4G)
    await cdp.send("Emulation.setCPUThrottlingRate", {"rate": CPU_SLOWDOWN})
    rng = random.Random(f"{label}-{i}")

    t0 = time.perf_counter()
    await page.goto(STAND + "/oge", wait_until="domcontentloaded", timeout=120_000)
    await page.get_by_role("button", name="Начать вариант").click(timeout=120_000)
    checks: dict[int, float] = {}
    for n in range(1, 6):                                         # 1–5 — общий контекст на одной странице
        checks[n] = await answer(page, n, rng.uniform(*think_s))
    nxt = page.get_by_role("button", name=re.compile("^Следующее задание"))
    for n in range(6, 20):
        await nxt.click()
        checks[n] = await answer(page, n, rng.uniform(*think_s))
    await asyncio.sleep(rng.uniform(*think_s))
    pressed = time.perf_counter()
    await nxt.click()
    await page.wait_for_function(EDITOR_READY, timeout=120_000, polling="raf")
    ready_ms = (time.perf_counter() - pressed) * 1000

    stats = await page.evaluate("""() => {
      const big = performance.getEntriesByType('resource').filter(e => e.initiatorType === 'script' && e.transferSize > 150000)
        .map(e => ({name: e.name.split('/').pop(), start: e.startTime, duration: e.duration, transfer: e.transferSize}));
      return {inp: Math.max(0, ...Object.values(window.__e2.interactions)), big, now: performance.now()};
    }""")
    await ctx.close()
    res = {"run": i, "label": label, "email": email, "editor_ready_ms": round(ready_ms),
           "check_ms": {str(k): round(v) for k, v in checks.items()}, "inp_ms": round(stats["inp"]),
           "big_scripts": stats["big"], "page_ms_at_end": round(stats["now"]),
           "total_s": round(time.perf_counter() - t0, 1)}
    log(f"прогон {i}: редактор {res['editor_ready_ms']} мс, INP {res['inp_ms']} мс, "
        f"проверка p50 {statistics.median(checks.values()):.0f} мс")
    return res


def pctl(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="A", help="способ загрузки редактора: A (сейчас), B, C")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--think", type=float, nargs=2, default=(3.0, 6.0), help="пауза на чтение задания, с")
    args = ap.parse_args()
    runs = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for i in range(args.runs):                                # по одному: параллельные прогоны делят процессор
            try:
                runs.append(await one_run(browser, i, args.label, tuple(args.think)))
            except Exception as e:
                log(f"прогон {i} не удался: {e!r}")
                runs.append({"run": i, "label": args.label, "error": repr(e)})
        await browser.close()
    ok = [r for r in runs if "error" not in r]
    checks = [v for r in ok for v in r["check_ms"].values()]
    summary = {
        "label": args.label, "runs": len(runs), "failed": len(runs) - len(ok),
        "params": {"network": SLOW_4G, "cpu_slowdown": CPU_SLOWDOWN, "think_s": args.think},
        "editor_ready_ms": {"median": statistics.median([r["editor_ready_ms"] for r in ok]) if ok else None,
                            "p95": pctl([r["editor_ready_ms"] for r in ok], 0.95) if ok else None,
                            "all": [r["editor_ready_ms"] for r in ok]},
        "check_ms": {"median": statistics.median(checks) if checks else None,
                     "p95": pctl(checks, 0.95) if checks else None, "n": len(checks)},
        "inp_ms": {"median": statistics.median([r["inp_ms"] for r in ok]) if ok else None,
                   "max": max((r["inp_ms"] for r in ok), default=None)},
    }
    OUT.mkdir(exist_ok=True)
    name = f"e2-{args.label}-{datetime.now():%m%d%H%M}.json"
    (OUT / name).write_text(json.dumps({"summary": summary, "runs": runs}, ensure_ascii=False, indent=1), encoding="utf-8")
    log(json.dumps(summary, ensure_ascii=False))
    log(f"файл: results/{name}")


if __name__ == "__main__":
    asyncio.run(main())
