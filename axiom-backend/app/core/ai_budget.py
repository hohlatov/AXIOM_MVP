"""
Дневной бюджет платных вызовов модели (LLM) — чтобы пилот не исчерпал ключ за вечер.

Каждый настоящий вызов модели (проверка части 2 ОГЭ, ответ ассистента) сначала берёт «билет»:
  - лимит на ученика в сутки по виду вызова (AI_DAILY_LIMIT_OGE_GRADE_PER_USER, AI_DAILY_LIMIT_CHAT_PER_USER);
  - общий лимит на всё приложение в сутки (AI_DAILY_LIMIT_GLOBAL) — потолок расхода, сколько бы учеников ни пришло.
Сутки — по Москве, счётчики в Redis живут 40 дней (для отчёта `python -m app.core.ai_budget`).

Если вызов не состоялся (ошибка сервиса) или прошёл без модели (ai_used=false), билет возвращается — refund().
В демо-режиме (AI_SERVICE_MOCK=true) бюджет не расходуется: денег это не стоит, вызывающий код take() не зовёт.
Без Redis — отказ (fail closed): лучше самопроверка по образцу, чем неучтённый расход.
"""
import argparse
import asyncio
import logging
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.core.redis import get_redis

logger = logging.getLogger("axiom.ai_budget")

KINDS = ("oge_grade", "chat", "skill_check", "theory", "hint", "together")
TTL_SECONDS = 40 * 24 * 3600
TZ = ZoneInfo("Europe/Moscow")


def _today() -> date:
    return datetime.now(TZ).date()


def user_limit(kind: str) -> int:
    return {"oge_grade": settings.ai_daily_limit_oge_grade_per_user, "chat": settings.ai_daily_limit_chat_per_user,
            "skill_check": settings.ai_daily_limit_skill_check_per_user,
            "theory": settings.ai_daily_limit_theory_per_user, "hint": settings.ai_daily_limit_hint_per_user,
            "together": settings.ai_daily_limit_together_per_user}[kind]


def _keys(kind: str, user_id: uuid.UUID | str, day: date) -> tuple[str, str, str]:
    d = day.isoformat()
    return f"ai:{d}:{kind}:u:{user_id}", f"ai:{d}:all", f"ai:{d}:{kind}"


async def _incr(redis, key: str) -> int:
    value = await redis.incr(key)
    if value == 1:
        await redis.expire(key, TTL_SECONDS)
    return value


BONUS_KEY = "ai-bonus:{user_id}:{kind}"


async def bonus(kind: str, user_id: uuid.UUID | str) -> int:
    """Временная добавка к дневному лимиту ученика (награда «Позови друга», app/referral_rewards.py)."""
    try:
        return int(await get_redis().get(BONUS_KEY.format(user_id=user_id, kind=kind)) or 0)
    except Exception:
        return 0


async def grant_bonus(user_id: uuid.UUID | str, amounts: dict[str, int], days: int = 7) -> None:
    redis = get_redis()
    for kind, n in amounts.items():
        key = BONUS_KEY.format(user_id=user_id, kind=kind)
        await redis.incrby(key, n)
        await redis.expire(key, days * 24 * 3600)   # новая награда продлевает неделю


async def limit_for(kind: str, user_id: uuid.UUID | str) -> int:
    return user_limit(kind) + await bonus(kind, user_id)


async def take(kind: str, user_id: uuid.UUID | str) -> tuple[str | None, int]:
    """Берёт билет на один вызов модели. Возвращает (отказ, использовано учеником сегодня):
    отказ None — можно звать модель; "user" — ученик исчерпал дневной лимит; "global" — исчерпан общий;
    "unavailable" — Redis недоступен."""
    user_key, all_key, kind_key = _keys(kind, user_id, _today())
    redis = get_redis()
    try:
        used = await _incr(redis, user_key)
        if used > await limit_for(kind, user_id):
            await redis.decr(user_key)
            return "user", used - 1
        if await _incr(redis, all_key) > settings.ai_daily_limit_global:
            await redis.decr(all_key)
            await redis.decr(user_key)
            return "global", used - 1
        await _incr(redis, kind_key)
        return None, used
    except Exception:
        logger.exception("ai budget: redis unavailable, denying paid AI call")
        return "unavailable", 0


async def record(kind: str, user_id: uuid.UUID | str) -> None:
    """Учёт уже состоявшегося вызова модели, который нельзя было отменить заранее: проверка в практике по шагам
    зовёт модель только для редких карточек без готовой подсказки, и узнаём мы об этом из ответа (ai_used).
    Лимит не проверяется, но расход виден в отчёте и съедает дневной лимит ученика на подсказки."""
    user_key, all_key, kind_key = _keys(kind, user_id, _today())
    try:
        redis = get_redis()
        for key in (user_key, all_key, kind_key):
            await _incr(redis, key)
    except Exception:
        logger.exception("ai budget: record failed")


async def refund(kind: str, user_id: uuid.UUID | str) -> None:
    """Вызов модели не состоялся — билет возвращается (best effort)."""
    redis = get_redis()
    try:
        for key in _keys(kind, user_id, _today()):
            await redis.decr(key)
    except Exception:
        logger.exception("ai budget: refund failed")


async def usage(days: int = 14) -> list[dict]:
    """Расход по дням (новые сверху): всего и по видам вызовов."""
    redis = get_redis()
    rows = []
    for i in range(days):
        day = _today() - timedelta(days=i)
        d = day.isoformat()
        values = await redis.mget([f"ai:{d}:all", *(f"ai:{d}:{k}" for k in KINDS)])
        rows.append({"day": d, "all": int(values[0] or 0), **{k: int(v or 0) for k, v in zip(KINDS, values[1:])}})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Расход платных вызовов модели по дням")
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()

    async def run() -> list[dict]:
        try:
            return await usage(args.days)
        finally:
            await get_redis().aclose()   # иначе соединение закрывается уже после цикла событий — шум в выводе

    rows = asyncio.run(run())
    print(f"Лимиты в сутки: всего {settings.ai_daily_limit_global}; на ученика — проверка части 2 "
          f"{settings.ai_daily_limit_oge_grade_per_user}, ассистент {settings.ai_daily_limit_chat_per_user}, "
          f"проверка навыков {settings.ai_daily_limit_skill_check_per_user}, теория {settings.ai_daily_limit_theory_per_user}, "
          f"подсказки {settings.ai_daily_limit_hint_per_user}")
    print(f"{'день':<12}{'всего':>8}{'часть 2':>10}{'ассистент':>11}{'навыки':>9}{'теория':>9}{'подсказки':>11}")
    for r in rows:
        print(f"{r['day']:<12}{r['all']:>8}{r['oge_grade']:>10}{r['chat']:>11}{r['skill_check']:>9}{r['theory']:>9}{r['hint']:>11}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
