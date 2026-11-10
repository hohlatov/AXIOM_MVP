"""Вход через VK ID (id.vk.ru): авторизация по коду с PKCE, обмен кода на бэкенде, почта из user_info.

Документация VK ID «Авторизация без SDK для Web» и «Без SDK с обменом кода на бэкенде» (проверено 10.11.2026).
Старый oauth.vk.com новые приложения из кабинета id.vk.com не принимают. code_verifier создаёт и хранит сервер
(в Redis рядом со state), в браузер уходит только code_challenge. Конфиденциальному приложению при обмене кода нужен
«Сервисный ключ доступа» (VK_SERVICE_TOKEN); публичному — нет, тогда защищает один PKCE.
"""
import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx

from app.core.config import settings

VK_AUTHORIZE_URL = "https://id.vk.ru/authorize"
VK_TOKEN_URL = "https://id.vk.ru/oauth2/auth"
VK_USER_INFO_URL = "https://id.vk.ru/oauth2/user_info"


def new_code_verifier() -> str:
    """43–128 символов из a-z, A-Z, 0-9, «_», «-» (требование VK ID)."""
    return secrets.token_urlsafe(64)[:96]


def code_challenge(verifier: str) -> str:
    """BASE64URL(SHA256(verifier)) без «=» в конце (S256)."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def build_authorize_url(state: str, verifier: str) -> str:
    return VK_AUTHORIZE_URL + "?" + urlencode({
        "response_type": "code",
        "client_id": settings.vk_client_id,
        "redirect_uri": settings.vk_redirect_uri,
        "state": state,
        "code_challenge": code_challenge(verifier),
        "code_challenge_method": "S256",
        "scope": "email",
    })


async def exchange_code(code: str, verifier: str, device_id: str, state: str) -> dict:
    """Код → токены → данные пользователя. Возвращает {'user_id': str, 'email': str | None}."""
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "device_id": device_id,
        "redirect_uri": settings.vk_redirect_uri,
        "client_id": settings.vk_client_id,
        "state": state,
    }
    if settings.vk_service_token:
        form["service_token"] = settings.vk_service_token
    async with httpx.AsyncClient(timeout=10) as client:
        tokens = (await client.post(VK_TOKEN_URL, data=form)).json()
        if "error" in tokens or not tokens.get("access_token"):
            raise ValueError(tokens.get("error_description") or tokens.get("error") or "VK ID: нет токена")
        info = (await client.post(VK_USER_INFO_URL, data={"client_id": settings.vk_client_id,
                                                          "access_token": tokens["access_token"]})).json()
    user = info.get("user") or {}
    user_id = user.get("user_id") or tokens.get("user_id")
    if not user_id:
        raise ValueError(info.get("error_description") or "VK ID: нет данных пользователя")
    return {"user_id": str(user_id), "email": (user.get("email") or None)}
