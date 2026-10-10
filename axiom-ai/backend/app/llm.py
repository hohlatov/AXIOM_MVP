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

Параметры, которых нет у других провайдеров (reasoning.effort, store, строгий
json_schema), применяются только в режиме "responses". В режиме "chat" схема
дописывается в промпт, а ответ должен проверять вызывающий.
"""
from __future__ import annotations

import json
import os
from typing import Any


DEFAULT_BASE_URL = "https://api.openai.com/v1"


class LLMError(RuntimeError):
    pass


def api_key() -> str | None:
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
        raise LLMError("Не задан ключ LLM (AXIOM_LLM_API_KEY или OPENAI_API_KEY).")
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
