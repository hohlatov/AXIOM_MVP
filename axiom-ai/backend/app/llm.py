"""
Единая точка вызова LLM. Все модули (репетитор, подсказки, проверка, навыки)
ходят в модель только через `complete()` — так смена провайдера (OpenAI → Yandex
Cloud и т. п.) делается конфигом, а не правкой четырёх файлов.

Конфиг (переменные окружения):
  AXIOM_LLM_API_KEY | OPENAI_API_KEY   ключ провайдера
  OPENAI_BASE_URL                      адрес OpenAI-совместимого API (пусто = OpenAI)
  AXIOM_LLM_MODEL | AXIOM_OPENAI_MODEL модель (иначе default_model вызывающего)
  AXIOM_LLM_API                        "responses" | "chat" — какой вызов использовать.
                                       По умолчанию: "chat", если задан OPENAI_BASE_URL
                                       (чужие провайдеры чаще всего поддерживают его),
                                       иначе то, что просит вызывающий.
  AXIOM_LLM_TIMEOUT                    секунд на один вызов, по умолчанию 60

  AXIOM_LLM_PROVIDER=gigachat          GigaChat (Сбер) вместо OpenAI-совместимого API: OpenAI отвечает 403
                                       на запросы с российских серверов (14.10). Тогда нужны:
  GIGACHAT_AUTH_KEY                    «ключ авторизации» из личного кабинета developers.sber.ru
  GIGACHAT_SCOPE                       GIGACHAT_API_PERS (физлицо, freemium) | _B2B | _CORP
  GIGACHAT_MODEL                       по умолчанию GigaChat-2 (Lite — входит во freemium)
  GIGACHAT_CA_BUNDLE                   корневой сертификат Минцифры (по умолчанию certs/ рядом с app/)

Параметры, которых нет у других провайдеров (reasoning.effort, store, строгий
json_schema), применяются только в режиме "responses". В режиме "chat" схема
дописывается в промпт, а ответ должен проверять вызывающий. GigaChat не умеет
response_format: схема тоже идёт в промпт, а из ответа адаптер сам вырезает JSON-объект.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import threading
import time
import uuid
from pathlib import Path
from typing import Any


DEFAULT_BASE_URL = "https://api.openai.com/v1"
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://gigachat.devices.sberbank.ru/api/v1"
GIGACHAT_CA_DEFAULT = Path(__file__).resolve().parents[1] / "certs" / "russian_trusted_root_ca.pem"


class LLMError(RuntimeError):
    pass


def provider() -> str:
    return "gigachat" if (os.getenv("AXIOM_LLM_PROVIDER") or "").strip().lower() == "gigachat" else "openai"


def api_key() -> str | None:
    if provider() == "gigachat":
        return os.getenv("GIGACHAT_AUTH_KEY") or None
    return os.getenv("AXIOM_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or None


def has_key() -> bool:
    return bool(api_key())


def _make_client():
    from openai import OpenAI

    # Адрес задаём явно: если передать None, библиотека сама читает OPENAI_BASE_URL, а пустая строка
    # (так её отдаёт compose, когда переменная не задана) для неё — «адрес есть», и все запросы уходят в никуда
    # («Connection error»).
    return OpenAI(
        api_key=api_key(),
        base_url=os.getenv("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
        timeout=float(os.getenv("AXIOM_LLM_TIMEOUT", "60")),
    )


def _resolve_api(preferred: str) -> str:
    explicit = os.getenv("AXIOM_LLM_API")
    if explicit in ("responses", "chat"):
        return explicit
    return "chat" if os.getenv("OPENAI_BASE_URL") else preferred


def resolve_model(default_model: str) -> str:
    return os.getenv("AXIOM_LLM_MODEL") or os.getenv("AXIOM_OPENAI_MODEL") or default_model


def complete(
    *,
    user: str,
    default_model: str,
    system: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    json_mode: bool = False,
    json_schema: dict[str, Any] | None = None,
    schema_name: str = "result",
    api: str = "responses",
) -> str:
    """Один запрос к модели, возвращает текст ответа.

    json_mode — просим JSON-объект; json_schema — строгая схема (где провайдер умеет).
    api — какой вызов предпочитает вызывающий; AXIOM_LLM_API его перекрывает."""
    if not has_key():
        raise LLMError("Не задан ключ LLM (AXIOM_LLM_API_KEY, OPENAI_API_KEY или GIGACHAT_AUTH_KEY).")
    if provider() == "gigachat":
        return _gigachat_complete(user=user, system=system, max_tokens=max_tokens, temperature=temperature,
                                  want_json=json_mode or bool(json_schema), json_schema=json_schema)
    client = _make_client()
    model = resolve_model(default_model)
    style = _resolve_api(api)

    if style == "responses":
        kwargs: dict[str, Any] = {
            "model": model,
            "input": user if system is None else [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "reasoning": {"effort": "low"},
            "store": False,
        }
        if max_tokens:
            kwargs["max_output_tokens"] = max_tokens
        if json_schema:
            kwargs["text"] = {"format": {"type": "json_schema", "name": schema_name,
                                         "strict": True, "schema": json_schema}}
        return client.responses.create(**kwargs).output_text

    sys_text = system
    if json_schema:
        hint = "Верни только JSON-объект строго по схеме: " + json.dumps(json_schema, ensure_ascii=False)
        sys_text = f"{system}\n\n{hint}" if system else hint
    messages = ([{"role": "system", "content": sys_text}] if sys_text else []) + [{"role": "user", "content": user}]
    kwargs = {"model": model, "messages": messages}
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode or json_schema:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        response = client.chat.completions.create(**kwargs)
    except Exception as exc:
        # Рассуждающие модели принимают только temperature по умолчанию (400 unsupported_value) — повторяем без неё,
        # а не роняем вызов: вызывающий код (навыки Валентины) задаёт её для обычных моделей.
        if "temperature" not in kwargs or "temperature" not in str(exc):
            raise
        kwargs.pop("temperature")
        response = client.chat.completions.create(**kwargs)
    return response.choices[0].message.content or ""


# --- GigaChat ---------------------------------------------------------------------------------------------------
# Токен доступа живёт 30 минут; получаем его по ключу авторизации и держим в памяти процесса.
_gigachat_token: dict[str, Any] = {"value": None, "expires": 0.0}
_gigachat_lock = threading.Lock()


def _gigachat_http():
    import httpx

    # Сертификаты GigaChat выпущены УЦ Минцифры — его нет в стандартном наборе, добавляем к системным.
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=os.getenv("GIGACHAT_CA_BUNDLE") or str(GIGACHAT_CA_DEFAULT))
    return httpx.Client(verify=context, timeout=float(os.getenv("AXIOM_LLM_TIMEOUT", "60")))


def _gigachat_access_token(http, *, force: bool = False) -> str:
    with _gigachat_lock:
        if not force and _gigachat_token["value"] and time.time() < _gigachat_token["expires"] - 60:
            return _gigachat_token["value"]
        response = http.post(
            GIGACHAT_OAUTH_URL,
            headers={"Authorization": f"Basic {api_key()}", "RqUID": str(uuid.uuid4()), "Accept": "application/json",
                     "Content-Type": "application/x-www-form-urlencoded"},
            data={"scope": os.getenv("GIGACHAT_SCOPE") or "GIGACHAT_API_PERS"},
        )
        if response.status_code != 200:
            # Тело ответа не логируем целиком: в нём бывает эхо заголовков. Код статуса достаточно для диагностики.
            raise LLMError(f"GigaChat: не удалось получить токен (HTTP {response.status_code}).")
        data = response.json()
        _gigachat_token["value"] = data["access_token"]
        # expires_at — миллисекунды эпохи
        _gigachat_token["expires"] = float(data.get("expires_at", 0)) / 1000 or time.time() + 1500
        return _gigachat_token["value"]


def extract_json_object(text: str) -> str:
    """Модель без response_format часто оборачивает JSON в ```json … ``` или добавляет фразу до/после.
    Возвращаем сам объект, если он разбирается; иначе исходный текст — решает вызывающий."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        candidate = cleaned[start:end + 1]
        try:
            json.loads(candidate)
            return candidate
        except json.JSONDecodeError:
            pass
    return text


def _gigachat_complete(*, user: str, system: str | None, max_tokens: int | None, temperature: float | None,
                       want_json: bool, json_schema: dict[str, Any] | None) -> str:
    sys_text = system
    if want_json:
        hint = ("Верни только JSON-объект строго по схеме: " + json.dumps(json_schema, ensure_ascii=False)
                if json_schema else "Верни только JSON-объект, без пояснений и без Markdown-ограждения.")
        sys_text = f"{system}\n\n{hint}" if system else hint
    body: dict[str, Any] = {
        "model": os.getenv("GIGACHAT_MODEL") or "GigaChat-2",
        "messages": ([{"role": "system", "content": sys_text}] if sys_text else []) + [{"role": "user", "content": user}],
    }
    if max_tokens:
        body["max_tokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    with _gigachat_http() as http:
        response = None
        for attempt in range(2):
            token = _gigachat_access_token(http, force=attempt > 0)
            response = http.post(f"{GIGACHAT_API_URL}/chat/completions", json=body,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
            if response.status_code != 401:   # 401 — токен отозван раньше срока: один раз берём новый
                break
        if response.status_code != 200:
            raise LLMError(f"GigaChat: HTTP {response.status_code}.")
        text = response.json()["choices"][0]["message"]["content"] or ""
    return extract_json_object(text) if want_json else text
