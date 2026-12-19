import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.db.session import Base
from app.models.user import User  # noqa: F401  — регистрирует модель в metadata
from app.models.trainer import TrainerTask, TaskAttempt  # noqa: F401
from app.models.diagnostics import DiagnosticSession, DiagnosticResult, DiagnosticAnswer  # noqa: F401
from app.models.assistant import ChatSession, ChatMessage  # noqa: F401
from app.models.knowledge import KnowledgeState  # noqa: F401
from app.models.feedback import Feedback  # noqa: F401
from app.models.analytics import AnalyticsEvent, UserAction  # noqa: F401
from app.models.progress import Achievement, Mistake, XpEvent  # noqa: F401
from app.models.session import LearningSession, RhythmPause  # noqa: F401
from app.models.classroom import Classroom, ClassMember, ClassAssignment, ClassChallenge  # noqa: F401
from app.models.staff import AdminAuditLog, AppSetting, StaffRole  # noqa: F401
from app.models.content import TaskEdit  # noqa: F401
from app.models.practice import PracticeAttempt, PracticeState  # noqa: F401
from app.models.idempotency import IdempotencyKey  # noqa: F401
from app.models.game import Avatar, CoinEvent, GameProfile, Gift  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = create_async_engine(settings.database_url)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
