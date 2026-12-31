import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

import app.db.session as db_session
from app.core import runtime_settings

from app.api.v1.auth import router as auth_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.diagnostics import router as diagnostics_router
from app.api.v1.events import router as events_router
from app.api.v1.feedback import admin_router as feedback_admin_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.progress import router as progress_router
from app.api.v1.mistake_cards import router as mistake_cards_router
from app.api.v1.forecast import router as forecast_router
from app.api.v1.game import router as game_router
from app.api.v1.daily import router as daily_router
from app.api.v1.reminders import router as reminders_router
from app.api.v1.classes import router as classes_router
from app.api.v1.rhythm import router as rhythm_router
from app.api.v1.lessons import router as lessons_router
from app.api.v1.topic_lessons import router as topic_lessons_router
from app.api.v1.oge import router as oge_router
from app.api.v1.skills import router as skills_router
from app.api.v1.practice import router as practice_router
from app.api.v1.admin import router as admin_router
from app.api.v1.content import router as content_router
from app.api.v1.users_admin import router as users_admin_router
from app.api.v1.actions_admin import router as actions_admin_router
from app.api.v1.experiment_admin import router as experiment_admin_router
from app.api.v1.overview import router as overview_router
from app.api.v1.ai_admin import router as ai_admin_router
from app.api.v1.parent import router as parent_router
from app.api.v1.plan import router as plan_router
from app.api.v1.achievements import router as achievements_router
from app.api.v1.recap import router as recap_router
from app.api.v1.quiz import router as quiz_router
from app.api.v1.referral import router as referral_router
from app.api.v1.staff import invite_router as staff_invite_router
from app.api.v1.staff import router as staff_router
from app.api.v1.metrics import router as metrics_router
from app.api.v1.path import router as path_router
from app.api.v1.trainer import router as trainer_router
from app.core.action_log import log_user_actions
from app.core.experiment import strip_help_for_control
from app.core.config import settings
from app.core.redis import get_redis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("axiom.health")

def docs_kwargs(enabled: bool) -> dict:
    """Адреса документации FastAPI: None выключает и страницу, и схему."""
    return {} if enabled else {"docs_url": None, "redoc_url": None, "openapi_url": None}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """При запуске — настройки ИИ, изменённые в админке (app/core/runtime_settings.py), поверх .env."""
    try:
        async with db_session.AsyncSessionLocal() as db:
            await runtime_settings.load(db)
    except Exception:   # база ещё не готова или нет таблицы — остаются значения из .env
        logging.getLogger("axiom.settings").exception("настройки из админки не загружены")
    yield


app = FastAPI(title="AXIOM API", version="0.1.0", lifespan=lifespan, **docs_kwargs(settings.docs_enabled))

app.middleware("http")(log_user_actions)   # журнал действий пользователей (app/core/action_log.py)
app.middleware("http")(strip_help_for_control)   # эксперимент: контрольной группе — без помощи (app/core/experiment.py)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(diagnostics_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(feedback_router, prefix="/api/v1")
app.include_router(feedback_admin_router, prefix="/api/v1")
app.include_router(progress_router, prefix="/api/v1")
app.include_router(mistake_cards_router, prefix="/api/v1")
app.include_router(forecast_router, prefix="/api/v1")
app.include_router(daily_router, prefix="/api/v1")
app.include_router(reminders_router, prefix="/api/v1")
app.include_router(classes_router, prefix="/api/v1")
app.include_router(rhythm_router, prefix="/api/v1")
app.include_router(lessons_router, prefix="/api/v1")
app.include_router(topic_lessons_router, prefix="/api/v1")
app.include_router(path_router, prefix="/api/v1")
app.include_router(trainer_router, prefix="/api/v1")
app.include_router(oge_router, prefix="/api/v1")
app.include_router(skills_router, prefix="/api/v1")
app.include_router(practice_router, prefix="/api/v1")
app.include_router(metrics_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(content_router, prefix="/api/v1")
app.include_router(users_admin_router, prefix="/api/v1")
app.include_router(actions_admin_router, prefix="/api/v1")
app.include_router(experiment_admin_router, prefix="/api/v1")
app.include_router(overview_router, prefix="/api/v1")
app.include_router(ai_admin_router, prefix="/api/v1")
app.include_router(parent_router, prefix="/api/v1")
app.include_router(plan_router, prefix="/api/v1")
app.include_router(achievements_router, prefix="/api/v1")
app.include_router(recap_router, prefix="/api/v1")
app.include_router(game_router, prefix="/api/v1")
app.include_router(quiz_router, prefix="/api/v1")
app.include_router(referral_router, prefix="/api/v1")
app.include_router(staff_router, prefix="/api/v1")
app.include_router(staff_invite_router, prefix="/api/v1")


HEALTH_CHECK_TIMEOUT_SECONDS = 2


async def _check_db() -> None:
    async with db_session.engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def _check_redis() -> None:
    await get_redis().ping()


HEALTH_CHECKS = {"db": _check_db, "redis": _check_redis}


@app.get("/health")
async def health():
    """Готовность backend: отвечают БД и Redis. 503, если хоть что-то не отвечает за 2 с — по нему ждут CI, стенд и мониторинг.
    ИИ-сервис сюда не входит намеренно: занятия и путь работают без него. Причина сбоя — только в лог, наружу — «fail»."""
    results = {}
    for name, check in HEALTH_CHECKS.items():
        try:
            await asyncio.wait_for(check(), HEALTH_CHECK_TIMEOUT_SECONDS)
            results[name] = "ok"
        except Exception as exc:  # любой сбой зависимости — «не готов», детали не раскрываем
            logger.warning("health: %s unavailable: %s", name, type(exc).__name__)
            results[name] = "fail"
    healthy = all(v == "ok" for v in results.values())
    return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", **results})
