"""
Раздел «ИИ» админки (docs/architecture/admin-panel.md §6.7) — команда (право ai.settings).

- Расход вызовов модели по дням и видам (app/core/ai_budget.py) против лимитов.
- Настройки: проверка части 2 моделью и дневные лимиты — меняются кнопкой, без SSH и перезапуска
  (app/core/runtime_settings.py); «по умолчанию» возвращает значение из .env. Каждое изменение — в журнал.
- Модель (GigaChat Lite / Pro) выбирается в сервисе ИИ (его .env, `GIGACHAT_MODEL`): переключение из админки требует
  изменения сервиса Валентины — показываем как есть, решаем с ней.
Сообщения учеников об ответах ассистента — в «Сообщениях» (фильтр «ИИ», выгрузка CSV).
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ai_budget, runtime_settings
from app.core.admin import Staff, audit, require_permission
from app.core.config import settings
from app.db.session import get_db
from app.models.staff import AppSetting

router = APIRouter(prefix="/admin/ai", tags=["admin"])
can_ai = require_permission("ai.settings")

KIND_LIMIT = {"oge_grade": "ai_daily_limit_oge_grade_per_user", "chat": "ai_daily_limit_chat_per_user",
              "skill_check": "ai_daily_limit_skill_check_per_user", "theory": "ai_daily_limit_theory_per_user",
              "hint": "ai_daily_limit_hint_per_user", "together": "ai_daily_limit_together_per_user"}


class SettingOut(BaseModel):
    key: str
    label: str
    kind: str
    group: str
    value: Any
    default: Any
    overridden: bool
    minimum: int
    maximum: int


class SettingIn(BaseModel):
    key: str
    value: bool | int | None   # None — вернуть значение из .env


@router.get("")
async def ai_overview(days: int = Query(14, ge=1, le=60), _: Staff = Depends(can_ai), db: AsyncSession = Depends(get_db)):
    rows = {r.key: r for r in (await db.execute(AppSetting.__table__.select())).all()}
    items = [SettingOut(key=s.key, label=s.label, kind=s.kind, group=s.group, value=getattr(settings, s.key),
                        default=runtime_settings.env_default(s.key), overridden=s.key in rows,
                        minimum=s.minimum, maximum=s.maximum) for s in runtime_settings.SPECS.values()]
    return {
        "usage": await ai_budget.usage(days),
        "limits": {"global": settings.ai_daily_limit_global, **{k: getattr(settings, v) for k, v in KIND_LIMIT.items()}},
        "settings": items,
        "model": {"where": "сервис ИИ, переменная GIGACHAT_MODEL в .env сервера",
                  "note": "Переключение Lite/Pro из админки появится после доработки сервиса ИИ вместе с Валентиной"},
    }


@router.patch("/settings", status_code=status.HTTP_204_NO_CONTENT)
async def change_setting(payload: SettingIn, staff: Staff = Depends(can_ai), db: AsyncSession = Depends(get_db)):
    if payload.key not in runtime_settings.SPECS:
        raise HTTPException(status_code=422, detail="Такой настройки нет")
    before = getattr(settings, payload.key)
    row = await db.get(AppSetting, payload.key)
    if payload.value is None:
        if row:
            await db.delete(row)
    else:
        try:
            value = runtime_settings.validate(payload.key, payload.value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if row:
            row.value, row.updated_by = value, staff.user.id
        else:
            db.add(AppSetting(key=payload.key, value=value, updated_by=staff.user.id))
    runtime_settings.apply(payload.key, payload.value)
    audit(db, staff, "ai.setting", "setting", payload.key,
          {"from": before, "to": getattr(settings, payload.key), "reset": payload.value is None})
    await db.commit()
