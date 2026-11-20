"""Настройки ИИ, которые команда меняет в админке без SSH (docs/architecture/admin-panel.md §6.7).

Значение из таблицы app_settings перекрывает .env и сразу записывается в общий объект settings — его читают все места
кода (ai_client, ai_budget), ничего в них не меняя. При запуске backend строки из таблицы накладываются заново
(lifespan в main.py). Удалить строку — вернуть значение из .env (оно запоминается при первом обращении).

Ограничение: применяется в процессе, где сделано изменение, и при перезапуске. Backend сейчас — один процесс; при
переходе на несколько процессов нужно перечитывать таблицу периодически.
"""
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.staff import AppSetting


@dataclass(frozen=True)
class Spec:
    key: str
    label: str
    kind: str          # "bool" | "int"
    minimum: int = 0
    maximum: int = 0
    group: str = "limits"


SPECS: dict[str, Spec] = {s.key: s for s in (
    Spec("oge_ai_grading_enabled", "Проверка решений части 2 моделью", "bool", group="features"),
    Spec("ai_daily_limit_global", "Вызовов модели в сутки на всё приложение", "int", 0, 100_000),
    Spec("ai_daily_limit_oge_grade_per_user", "Проверок части 2 на ученика в день", "int", 0, 1000),
    Spec("ai_daily_limit_chat_per_user", "Сообщений ассистенту на ученика в день", "int", 0, 1000),
    Spec("ai_daily_limit_skill_check_per_user", "Проверок навыков моделью на ученика в день", "int", 0, 1000),
    Spec("ai_daily_limit_theory_per_user", "Новой теории по навыкам на ученика в день", "int", 0, 1000),
    Spec("ai_daily_limit_hint_per_user", "Подсказок к заданиям ОГЭ на ученика в день", "int", 0, 1000),
    Spec("ai_daily_limit_together_per_user", "Шагов «Решаем вместе» на ученика в день", "int", 0, 1000),
)}

# Тумблер эксперимента (docs/product/experiment-groups.md) — только владельцу, на странице «Эксперимент»: в SPECS
# (страница ИИ для команды) его нет, но хранится и восстанавливается при запуске так же.
EXPERIMENT_SPEC = Spec("experiment_enabled", "Эксперимент: распределять новых учеников по группам", "bool",
                       group="experiment")
ALL_SPECS: dict[str, Spec] = {**SPECS, EXPERIMENT_SPEC.key: EXPERIMENT_SPEC}

_env_defaults: dict[str, Any] = {}


def env_default(key: str) -> Any:
    _env_defaults.setdefault(key, getattr(settings, key))
    return _env_defaults[key]


def validate(key: str, value: Any) -> Any:
    spec = ALL_SPECS.get(key)
    if spec is None:
        raise ValueError("Такой настройки нет")
    if spec.kind == "bool":
        if not isinstance(value, bool):
            raise ValueError("Нужно «вкл» или «выкл»")
        return value
    if isinstance(value, bool) or not isinstance(value, int) or not (spec.minimum <= value <= spec.maximum):
        raise ValueError(f"Целое число от {spec.minimum} до {spec.maximum}")
    return value


def apply(key: str, value: Any | None) -> None:
    """Записать значение в settings; None — вернуть значение из .env."""
    default = env_default(key)
    setattr(settings, key, default if value is None else value)


async def load(db: AsyncSession) -> int:
    """При запуске: наложить значения из таблицы на settings."""
    rows = (await db.scalars(select(AppSetting))).all()
    applied = 0
    for row in rows:
        if row.key in ALL_SPECS:
            try:
                apply(row.key, validate(row.key, row.value))
                applied += 1
            except ValueError:
                continue   # испорченная строка — остаётся значение из .env
    return applied
