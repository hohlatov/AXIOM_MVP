import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from jose import jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


# bcrypt считает ~0,3 с и занимает ядро целиком. В основном потоке на это время вставали запросы всех учеников: пока класс
# входил, остальные ждали до 10 с (docs/deploy/prod.md, «Нагрузка»). Поток один: на сервере два ядра, второе остаётся сайту.
_password_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="password")


async def hash_password_async(password: str) -> str:
    return await asyncio.get_running_loop().run_in_executor(_password_thread, hash_password, password)


async def verify_password_async(plain: str, hashed: str) -> bool:
    return await asyncio.get_running_loop().run_in_executor(_password_thread, verify_password, plain, hashed)


def _create_token(subject: uuid.UUID, expires_delta: timedelta, token_type: str, version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(subject), "type": token_type, "ver": version, "iat": now, "exp": now + expires_delta}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: uuid.UUID, version: int = 0) -> str:
    return _create_token(user_id, timedelta(minutes=settings.access_token_expire_minutes), "access", version)


def create_refresh_token(user_id: uuid.UUID, version: int = 0) -> str:
    return _create_token(user_id, timedelta(days=settings.refresh_token_expire_days), "refresh", version)


def token_is_current(payload: dict, token_version: int | None) -> bool:
    """Токен без claim "ver" (выдан до появления версий) считается версией 0."""
    return int(payload.get("ver", 0)) == int(token_version or 0)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
