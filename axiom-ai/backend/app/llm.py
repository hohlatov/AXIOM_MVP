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
  AXIOM_LLM_TIMEOUT                    секунд на один вызов, по умолчанию 60, у GigaChat 35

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
import logging
import os
import re
import ssl
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Any


DEFAULT_BASE_URL = "https://api.openai.com/v1"
GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_API_URL = "https://api.giga.chat/v1"
GIGACHAT_CA_DEFAULT = Path(__file__).resolve().parents[1] / "certs" / "russian_trusted_root_ca.pem"


log = logging.getLogger("uvicorn.error")


class LLMError(RuntimeError):
    pass


class LLMBusy(LLMError):
    """Модель занята другими запросами: повторять сразу бесполезно."""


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
    json_fields: dict[str, str] | None = None,
    queue_seconds: float | None = None,
) -> str:
    """Один запрос к модели, возвращает текст ответа.

    json_mode — просим JSON-объект; json_schema — строгая схема (где провайдер умеет).
    json_fields — поля ответа при json_mode: {"answer": "text", "visual_spec": "json"} — для провайдеров без
    структурного вывода (GigaChat): поля уходят параметрами функции, "json"-поле модель отдаёт строкой, адаптер
    превращает её в объект (или null). OpenAI их не использует.
    queue_seconds — сколько ждать очереди к GigaChat (по умолчанию GIGACHAT_QUEUE_SECONDS).
    api — какой вызов предпочитает вызывающий; AXIOM_LLM_API его перекрывает."""
    if not has_key():
        raise LLMError("Не задан ключ LLM (AXIOM_LLM_API_KEY, OPENAI_API_KEY или GIGACHAT_AUTH_KEY).")
    if provider() == "gigachat":
        return _gigachat_complete(user=user, system=system, max_tokens=max_tokens, temperature=temperature,
                                  want_json=json_mode or bool(json_schema), json_schema=json_schema,
                                  json_fields=json_fields, queue_seconds=queue_seconds)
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

# Сбер ограничивает число одновременных запросов: физлицу — один, даже с платным пакетом, юрлицу и ИП — десять
# (developers.sber.ru/docs/ru/gigachat/limitations, 30.12.2026). Лишние ждут своей очереди в памяти процесса:
# сервис запущен одним процессом. Очередь короткая: пока запрос ждёт, backend держит соединение с базой, а их у него
# 15 на весь сайт. За 20 с при обычном ответе в 3–4 с больше шести человек всё равно не дождались бы.
# Очередь и один ответ вместе (20 + 35) укладываются в таймаут чата в backend (60 с). Проверку и подсказки backend
# ждёт 45 с: если модель отвечает дольше 25 с после полной очереди, он откажет раньше.
GIGACHAT_QUEUE_SECONDS = 20.0
GIGACHAT_QUEUE_SIZE = 6
GIGACHAT_COACH_QUEUE_SECONDS = 5.0   # модули практики через chat_client: у них есть готовый текст, а запросов к модели до двух подряд
GIGACHAT_TIMEOUT = "35"
GIGACHAT_SECOND_TRY_SECONDS = 15.0   # если первый способ занял больше, второй не пробуем: ждут и ученик, и очередь
GIGACHAT_RETRY_PAUSES = (1.0, 2.0)   # после ответа 429: ключ занят не нами, например старым контейнером при выкладке
_gigachat_turn = threading.Condition()
_gigachat_waiting: deque[object] = deque()
_gigachat_active = 0


def _gigachat_streams() -> int:
    return 10 if (os.getenv("GIGACHAT_SCOPE") or "").strip() in ("GIGACHAT_API_B2B", "GIGACHAT_API_CORP") else 1


@contextmanager
def _gigachat_slot(wait_seconds: float | None = None):
    """Место для одного ответа модели, в порядке прихода."""
    import httpx

    global _gigachat_active
    limit = GIGACHAT_QUEUE_SECONDS if wait_seconds is None else wait_seconds
    ticket = object()
    with _gigachat_turn:
        if len(_gigachat_waiting) >= GIGACHAT_QUEUE_SIZE:
            log.warning("GigaChat: очередь заполнена")
            raise LLMBusy("GigaChat: очередь заполнена.")
        _gigachat_waiting.append(ticket)
        try:
            ready = _gigachat_turn.wait_for(
                lambda: _gigachat_waiting[0] is ticket and _gigachat_active < _gigachat_streams(),
                timeout=limit)
            if ready:
                _gigachat_active += 1
        finally:
            _gigachat_waiting.remove(ticket)
            _gigachat_turn.notify_all()   # первым в очереди стал следующий
        if not ready:
            log.warning("GigaChat: очередь не дошла за %.0f с", limit)
            raise LLMBusy("GigaChat: очередь не дошла вовремя.")
    try:
        yield
    except httpx.TimeoutException as exc:   # модель молчит: повтор снова занял бы место, а ученик уже не ждёт
        log.warning("GigaChat: %s", type(exc).__name__)
        raise LLMBusy("GigaChat: нет ответа вовремя.") from exc
    finally:
        with _gigachat_turn:
            _gigachat_active -= 1
            _gigachat_turn.notify_all()


def _gigachat_http():
    import httpx

    # Сертификаты GigaChat выпущены УЦ Минцифры — его нет в стандартном наборе, добавляем к системным.
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=os.getenv("GIGACHAT_CA_BUNDLE") or str(GIGACHAT_CA_DEFAULT))
    return httpx.Client(verify=context, timeout=float(os.getenv("AXIOM_LLM_TIMEOUT") or GIGACHAT_TIMEOUT))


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
            error = LLMBusy if response.status_code == 429 else LLMError
            raise error(f"GigaChat: не удалось получить токен (HTTP {response.status_code}).")
        data = response.json()
        _gigachat_token["value"] = data["access_token"]
        # expires_at — миллисекунды эпохи
        _gigachat_token["expires"] = float(data.get("expires_at", 0)) / 1000 or time.time() + 1500
        return _gigachat_token["value"]


_TYPE_NAMES = {"string": "строка", "integer": "целое число", "number": "число", "boolean": "true или false",
               "null": "null", "array": "массив", "object": "объект"}
_TYPE_EXAMPLES = {"string": "…", "integer": 0, "number": 0, "boolean": False, "null": None, "array": [], "object": {}}


def _field_type(spec: dict[str, Any]) -> tuple[str, Any]:
    types = spec.get("type", "string")
    types = types if isinstance(types, list) else [types]
    name = " или ".join(_TYPE_NAMES.get(x, x) for x in types)
    if "array" in types and isinstance(spec.get("items"), dict):
        name = f"массив, элементы — {_field_type(spec['items'])[0]}"
        if spec.get("maxItems"):
            name += f", не больше {spec['maxItems']}"
    if "minimum" in spec and "maximum" in spec:
        name += f" от {spec['minimum']} до {spec['maximum']}"
    if spec.get("enum"):
        name = "одно из: " + ", ".join(json.dumps(v, ensure_ascii=False) for v in spec["enum"])
    example = spec["enum"][0] if spec.get("enum") else _TYPE_EXAMPLES.get(types[0], "…")
    if "minimum" in spec and isinstance(example, (int, float)) and not isinstance(example, bool):
        example = spec["minimum"]
    return name, example


def schema_hint(schema: dict[str, Any]) -> str:
    """JSON Schema словами и примером. GigaChat, получив саму схему, отвечает ею же (14.10, проверено на сервере):
    просим объект с перечисленными полями и показываем образец формы."""
    props = schema.get("properties") or {}
    lines, example = [], {}
    for key, spec in props.items():
        name, sample = _field_type(spec)
        lines.append(f"- {key}: {name}")
        example[key] = sample
    return ("Ответ — только один JSON-объект с данными (не схема, без пояснений и без Markdown-ограждения) с полями:\n"
            + "\n".join(lines) + "\nФорма ответа (значения замени своими): " + json.dumps(example, ensure_ascii=False))


def extract_json_object(text: str) -> str:
    """Модель без response_format часто оборачивает JSON в ```json … ``` или добавляет фразу до/после.
    Возвращаем сам объект, если он разбирается; иначе исходный текст — решает вызывающий."""
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0:
        return text
    body = cleaned[start:end + 1] if end > start else None
    dequoted = re.sub(r'(?<=[^:\s\[,{\\])""(?=\s*[,}\]])', '"', body) if body else None
    for candidate in (body, dequoted, _balance_brackets(cleaned[start:]),
                      repair_latex_escapes(body) if body else None,
                      _balance_brackets(repair_latex_escapes(cleaned[start:]))):
        if not candidate:
            continue
        try:
            json.loads(candidate)
            return candidate
        except json.JSONDecodeError:
            pass
    return text


# Команды LaTeX, которые модель пишет в JSON с одной косой. Часть из них начинается с допустимого JSON-экранирования
# (\frac — «\f», \text — «\t», \neq — «\n», \right — «\r», \beta — «\b») и без починки молча портится.
_LATEX_COMMANDS = frozenset((
    "frac dfrac tfrac sqrt cdot cdots ldots dots times div pm mp le leq ge geq ne neq approx equiv left right text "
    "mathrm mathbf infty pi alpha beta gamma delta Delta theta varphi phi lambda mu angle circ overline underline vec "
    "hat bar sin cos tg ctg tan cot arcsin arccos log ln lg in notin cup cap subset varnothing emptyset Rightarrow "
    "Leftrightarrow Leftarrow rightarrow to quad qquad begin end cases boxed parallel perp triangle cdotp"
).split())


def repair_latex_escapes(text: str) -> str:
    r"""Обратные косые LaTeX внутри JSON-строк: GigaChat пишет «\cdot» вместо «\\cdot», и из-за одного «\c» весь
    ответ не разбирается — ученик видел сырой JSON с «\n\n» (02.11). Одиночную косую перед командой LaTeX и перед
    символом, который в JSON не экранируется, удваиваем; «\\», «\"», «\n» перед обычным текстом и «\uXXXX» не трогаем."""
    def fix(m: re.Match) -> str:
        tail = m.group(1)
        if tail == "\\" or tail in '"/':
            return m.group(0)
        if tail[0].isascii() and tail[0].isalpha():
            if tail in _LATEX_COMMANDS or tail[0] not in "bfnrtu":
                return "\\\\" + tail
            return m.group(0)
        return "\\\\" + tail
    return re.sub(r"\\(\\|[A-Za-z]+|.)", fix, text, flags=re.DOTALL)


_CONTROL_LETTER = {"\b": "b", "\f": "f", "\t": "t", "\r": "r"}


def restore_mangled_latex(text: str) -> str:
    r"""Обратная сторона той же ошибки: если остальной JSON корректен, «\frac» разбирается как перевод страницы
    + «rac». Управляющий символ перед буквами, которые вместе с ним дают команду LaTeX, возвращаем в «\frac»."""
    def fix(m: re.Match) -> str:
        word = _CONTROL_LETTER[m.group(1)] + m.group(2)
        return "\\" + word if word in _LATEX_COMMANDS else m.group(0)
    return re.sub(r"([\b\f\t\r])([A-Za-z]+)", fix, text)


def _balance_brackets(text: str) -> str:
    """Чинит скобки вне строк: лишнюю закрывающую выбрасывает, недостающие дописывает в конце.
    GigaChat-2 иногда ставит лишнюю «]» перед «}» (14.10, проверка части 2), а при обрыве по max_tokens не закрывает объект."""
    out, stack, in_string, escaped = [], [], False, False
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not stack or stack[-1] != ch:
                continue   # лишняя или не та закрывающая скобка
            stack.pop()
            if not stack:
                out.append(ch)
                break      # объект закрыт — хвост после него не нужен
        out.append(ch)
    if in_string:
        out.append('"')
    return "".join(out) + "".join(reversed(stack))


# Структурный ответ GigaChat — через вызов функции: описанием в промпте модель к JSON не приводится
# (14.10 на сервере: «**answer**|…», «answer::…», «answer:$$…» — ассистент показывал это ученику как есть).
# Схему параметрами функции не передаём: GigaChat-2-Pro путает массивы (в issues попадали куски JSON-текста),
# поэтому модель кладёт весь JSON одной строкой, а схема описана словами в промпте (schema_hint).
# Исключение — json_fields ассистента: поля «текст» и «рисунок строкой» обе модели заполняют надёжнее,
# а если текст пустой (Pro порой рисует график и оставляет answer = «,»), повторяем общим способом.
_GIGACHAT_JSON_FUNCTION = {
    "name": "result",
    "description": "Передать ответ",
    "parameters": {"type": "object", "required": ["json"],
                   "properties": {"json": {"type": "string", "description": "весь ответ — JSON-объект строкой"}}},
}


def _gigachat_fields_function(json_fields: dict[str, str]) -> dict[str, Any]:
    return {"name": "result", "description": "Передать ответ", "parameters": {
        "type": "object", "required": list(json_fields),
        "properties": {name: {"type": "string", "description": "JSON-объект строкой; пустая строка, если не нужен"}
                       if kind == "json" else {"type": "string"} for name, kind in json_fields.items()}}}


def _gigachat_complete(*, user: str, system: str | None, max_tokens: int | None, temperature: float | None,
                       want_json: bool, json_schema: dict[str, Any] | None,
                       json_fields: dict[str, str] | None = None, queue_seconds: float | None = None) -> str:
    sys_text = system
    if json_schema:
        sys_text = f"{system}\n\n{schema_hint(json_schema)}" if system else schema_hint(json_schema)
    body: dict[str, Any] = {
        "model": os.getenv("GIGACHAT_MODEL") or "GigaChat-2",
        "messages": ([{"role": "system", "content": sys_text}] if sys_text else []) + [{"role": "user", "content": user}],
    }
    if max_tokens:
        body["max_tokens"] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    if not want_json:
        attempts: list[dict[str, Any] | None] = [None]
    elif json_fields and not json_schema:
        attempts = [_gigachat_fields_function(json_fields), _GIGACHAT_JSON_FUNCTION]
    else:
        attempts = [_GIGACHAT_JSON_FUNCTION]
    result = ""
    # Одно место на весь ответ: повтор другим способом не встаёт в очередь второй раз
    with _gigachat_slot(queue_seconds), _gigachat_http() as http:
        started = time.monotonic()
        for i, function in enumerate(attempts):
            if i and time.monotonic() - started > GIGACHAT_SECOND_TRY_SECONDS:
                log.warning("GigaChat: ответ не подошёл, на повтор нет времени")
                raise LLMBusy("GigaChat: нет годного ответа вовремя.")
            last = i == len(attempts) - 1
            if function:
                body.update(functions=[function], function_call={"name": function["name"]})
            if i and max_tokens:
                # повтор общим способом Pro расписывает подробнее и упирался в лимит (finish_reason=length, 14.10)
                body["max_tokens"] = max_tokens * 2
            response = _gigachat_post(http, body)
            if response.status_code == 422 and not last:
                continue
            if response.status_code != 200:
                log.warning("GigaChat: HTTP %s", response.status_code)
                error = LLMBusy if response.status_code == 429 else LLMError
                raise error(f"GigaChat: HTTP {response.status_code}.")
            message = response.json()["choices"][0]["message"]
            if not want_json:
                return message.get("content") or ""
            result, ok = _gigachat_json_result(message, json_fields)
            if ok:
                break
    return result


def _gigachat_json_result(message: dict[str, Any], json_fields: dict[str, str] | None) -> tuple[str, bool]:
    """JSON-строка ответа и признак, что он годится (иначе — пробуем следующий способ)."""
    args = (message.get("function_call") or {}).get("arguments")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = None
    if isinstance(args, dict) and set(args) == {"json"}:
        inner = args["json"]
        args = inner if isinstance(inner, dict) else _loads_object(extract_json_object(str(inner or "")))
    elif not isinstance(args, dict):
        args = _loads_object(extract_json_object(message.get("content") or ""))   # ответил текстом, а не вызовом
    if args is None:
        return extract_json_object(message.get("content") or ""), False
    if not json_fields:
        return json.dumps(args, ensure_ascii=False), True
    # поле, которое модель не вернула (бывает при рисунке), — пустое, а не повод терять весь ответ
    result = {name: _json_field(args.get(name)) if kind == "json" else _text_field(args.get(name), json_fields)
              for name, kind in json_fields.items()}
    has_text = any(re.search(r"\w\w", result[name]) for name, kind in json_fields.items() if kind != "json")
    return json.dumps(result, ensure_ascii=False), has_text


def _loads_object(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _text_field(value: Any, fields: dict[str, str]) -> str:
    r"""Текст для ученика без хвоста с полями: GigaChat порой дописывает в answer «$$ \text{visual\_spec}= {…}»
    (14.10, вопрос с графиком). Обрезаем с первого упоминания любого служебного поля."""
    text = str(value or "")
    names = "|".join(re.escape(name).replace("_", r"\\?_") for name in fields)
    match = re.search(rf"(?:\$\$\s*)?(?:\\text\{{)?\**`?(?:{names})\b", text)
    if match and match.start() > 0:
        text = text[:match.start()].rstrip(" \t\n$:=*`'\",{[")
    # «$» срезаем только вместе со служебным хвостом: иначе ответ «…: $-5$» терял закрывающий знак формулы
    return trim_answer_tail(text).rstrip(" \t\n:=*`")


def trim_answer_tail(text: str) -> str:
    r"""Строки из одних кавычек, запятых и скобок в конце ответа — обломок JSON, а не текст: GigaChat заканчивал
    ответ на «…точки C?\n    ',» (02.11, ассистент). Срезаем их и пробелы; обычный текст и формулы не трогаем."""
    return re.sub(r"(?:\n[ \t]*[\"',\]}]+[ \t]*|\s)+$", "", text)


def _json_field(value: Any) -> Any:
    if not isinstance(value, str):
        return value if isinstance(value, dict) else None
    try:
        parsed = json.loads(extract_json_object(value))
    except json.JSONDecodeError:
        return None   # «», «null», «$[]$» и прочее — рисунка нет
    return parsed if isinstance(parsed, dict) else None


def _gigachat_post(http, body: dict[str, Any]):
    response = _gigachat_send(http, body)
    for pause in GIGACHAT_RETRY_PAUSES:
        if response.status_code != 429:
            break
        time.sleep(pause)
        response = _gigachat_send(http, body)
    return response


def _gigachat_send(http, body: dict[str, Any]):
    response = None
    for attempt in range(2):
        token = _gigachat_access_token(http, force=attempt > 0)
        response = http.post(f"{GIGACHAT_API_URL}/chat/completions", json=body,
                             headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        if response.status_code != 401:   # 401 — токен отозван раньше срока: один раз берём новый
            break
    return response


# --- Совместимость с модулями практики и диагностики Валентины (октябрь 2026) ----------------------------------------
# Её код создаёт клиент OpenAI и вызывает client.chat.completions.create(...). С нашего сервера OpenAI недоступен,
# поэтому вместо клиента подставляется этот объект с тем же интерфейсом: запрос уходит в complete() — то есть в
# провайдера из AXIOM_LLM_PROVIDER (на проде GigaChat). Аргументы конструктора (api_key, base_url, timeout) не нужны.

class _Completions:
    def create(self, *, messages: list[dict[str, Any]], model: str | None = None, temperature: float | None = None,
               max_tokens: int | None = None, response_format: dict[str, Any] | None = None, **_ignored: Any):
        system = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system") or None
        user = "\n\n".join(str(m.get("content") or "") for m in messages if m.get("role") != "system")
        kind = (response_format or {}).get("type")
        schema = ((response_format or {}).get("json_schema") or {}).get("schema") if kind == "json_schema" else None
        text = complete(user=user, system=system, default_model=model or "gpt-4o-mini", temperature=temperature,
                        max_tokens=max_tokens, json_mode=kind in ("json_object", "json_schema"), json_schema=schema,
                        api="chat", queue_seconds=GIGACHAT_COACH_QUEUE_SECONDS)
        message = type("Message", (), {"content": text})()
        return type("Completion", (), {"choices": [type("Choice", (), {"message": message})()]})()


class _Chat:
    completions = _Completions()


class ChatClient:
    chat = _Chat()


def chat_client(*_args: Any, **_kwargs: Any) -> ChatClient:
    """Замена OpenAI(...) в её модулях: `from .llm import chat_client as OpenAI`."""
    if not has_key():
        raise LLMError("Не задан ключ LLM (AXIOM_LLM_API_KEY, OPENAI_API_KEY или GIGACHAT_AUTH_KEY).")
    return ChatClient()
