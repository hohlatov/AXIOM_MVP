import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.diagnostics import router as diagnostics_router
from app.api.v1.events import router as events_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.progress import router as progress_router
from app.api.v1.rhythm import router as rhythm_router
from app.api.v1.lessons import router as lessons_router
from app.api.v1.path import router as path_router
from app.api.v1.trainer import router as trainer_router
from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

def docs_kwargs(enabled: bool) -> dict:
    """Адреса документации FastAPI: None выключает и страницу, и схему."""
    return {} if enabled else {"docs_url": None, "redoc_url": None, "openapi_url": None}


app = FastAPI(title="AXIOM API", version="0.1.0", **docs_kwargs(settings.docs_enabled))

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
app.include_router(progress_router, prefix="/api/v1")
app.include_router(rhythm_router, prefix="/api/v1")
app.include_router(lessons_router, prefix="/api/v1")
app.include_router(path_router, prefix="/api/v1")
app.include_router(trainer_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}
