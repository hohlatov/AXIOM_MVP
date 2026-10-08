"""
Лимит записей на ученика: защита от скрипта с валидным токеном, который засыпает БД попытками, ответами
занятия и обратной связью (technical-debt.md, C2). Считается по ученику, а не по IP — как лимит чата.

120 запросов в минуту с запасом перекрывает живого ученика (ответ на задание — раз в десяток секунд, даже с быстрым
«отвечу не читая» это единицы в секунду на пике) и не мешает нагрузочному замеру. Читающие GET-запросы не лимитируются.
"""
from fastapi import Depends

from app.api.v1.auth import get_current_user
from app.core.rate_limit import rate_limit_by_key
from app.models.user import User

WRITE_LIMIT = 120    # запросов
WRITE_WINDOW = 60    # секунд


async def user_write_limit(user: User = Depends(get_current_user)) -> None:
    """Зависимость роутов: Depends(user_write_limit). Значения читаются при вызове — тесты могут их подменять."""
    await rate_limit_by_key("user-writes", str(user.id), max_requests=WRITE_LIMIT, window_seconds=WRITE_WINDOW)
