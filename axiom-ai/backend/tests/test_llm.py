import json
import time
from types import SimpleNamespace

import pytest

from app import llm


class FakeClient:
    """Записывает, как именно адаптер вызвал провайдера."""

    def __init__(self, text='{"answer": "ok", "visual_spec": null}'):
        self.calls = []
        self.text = text
        self.responses = SimpleNamespace(create=self._responses)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))

    def _responses(self, **kw):
        self.calls.append(("responses", kw))
        return SimpleNamespace(output_text=self.text)

    def _chat(self, **kw):
        self.calls.append(("chat", kw))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


@pytest.fixture
def fake(monkeypatch):
    for name in ("AXIOM_LLM_API", "AXIOM_LLM_MODEL", "AXIOM_OPENAI_MODEL", "OPENAI_BASE_URL",
                 "AXIOM_LLM_API_KEY", "AXIOM_MOCK_LLM"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    client = FakeClient()
    monkeypatch.setattr(llm, "_make_client", lambda: client)
    return client


def test_no_key_raises(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("AXIOM_LLM_API_KEY", raising=False)
    assert not llm.has_key()
    with pytest.raises(llm.LLMError):
        llm.complete(user="x", default_model="m")


def test_responses_style_keeps_openai_only_params(fake):
    schema = {"type": "object"}
    llm.complete(user="u", default_model="m1", max_tokens=700, json_schema=schema, schema_name="g")
    style, kw = fake.calls[0]
    assert style == "responses"
    assert kw["model"] == "m1" and kw["store"] is False
    assert kw["reasoning"] == {"effort": "low"} and kw["max_output_tokens"] == 700
    assert kw["text"]["format"]["strict"] is True and kw["text"]["format"]["name"] == "g"


def test_base_url_switches_to_chat_without_openai_only_params(fake, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://llm.example/v1")
    schema = {"type": "object", "properties": {"score": {"type": "integer"}}}
    llm.complete(system="sys", user="u", default_model="m", max_tokens=300, json_schema=schema)
    style, kw = fake.calls[0]
    assert style == "chat"
    assert not {"reasoning", "store", "text"} & kw.keys()
    assert kw["response_format"] == {"type": "json_object"}
    assert "score" in kw["messages"][0]["content"]  # схема дописана в промпт
    assert kw["max_tokens"] == 300


def test_explicit_api_overrides_caller_preference(fake, monkeypatch):
    llm.complete(user="u", default_model="m", api="chat")
    assert fake.calls[0][0] == "chat"
    monkeypatch.setenv("AXIOM_LLM_API", "responses")
    llm.complete(user="u", default_model="m", api="chat")
    assert fake.calls[1][0] == "responses"


def test_model_resolution_order(fake, monkeypatch):
    assert llm.resolve_model("dflt") == "dflt"
    monkeypatch.setenv("AXIOM_OPENAI_MODEL", "legacy")
    assert llm.resolve_model("dflt") == "legacy"
    monkeypatch.setenv("AXIOM_LLM_MODEL", "new")
    assert llm.resolve_model("dflt") == "new"


def test_services_go_through_adapter(fake, monkeypatch):
    from pathlib import Path

    from app.ai_tutor import AITutorService
    from app.tutor import ShortTaskTutor

    root = Path(__file__).resolve().parents[1]
    service = AITutorService(root / "data" / "kb")
    # RAG-индекс тянет модель эмбеддингов — в этом тесте проверяем только вызов LLM
    service.pedagogy = SimpleNamespace(search=lambda *a, **k: [], format_cards=lambda cards: "")
    assert service.enabled
    out = service.ask(message="как решать линейные уравнения?", history=[], subtopic_id="3.1.1")
    assert out["ai_used"] and out["answer"] == "ok"

    fake.text = "Подсказка"
    tutor = ShortTaskTutor()
    tutor.pedagogy = SimpleNamespace(safe_format_context=lambda *a, **k: "", format_cards=lambda c: "",
                                     search=lambda *a, **k: [])
    hint = tutor.help(task={"topic": "Уравнения", "condition": "x+1=2", "answer": "1"},
                      attempts=[{"answer": "3", "correct": False}], questions=[], question=None)
    assert hint.ai_used and hint.hint == "Подсказка"
    assert [c[0] for c in fake.calls] == ["responses", "responses"]


def test_skills_json_mode_retries_on_garbage(fake):
    from pathlib import Path

    from app.skills import SkillsService

    skills = SkillsService(Path(__file__).resolve().parents[1] / "data" / "kb")
    fake.text = "не json"
    with pytest.raises(RuntimeError):
        skills._chat_json("sys", {"a": 1}, 0.2)
    assert len(fake.calls) == 3 and all(c[0] == "chat" for c in fake.calls)
    fake.text = json.dumps({"ok": True})
    assert skills._chat_json("sys", {"a": 1}, 0.2) == {"ok": True}


def test_student_context_reaches_prompt_and_is_optional(fake):
    from pathlib import Path

    from app.ai_tutor import AITutorService

    service = AITutorService(Path(__file__).resolve().parents[1] / "data" / "kb")
    service.pedagogy = SimpleNamespace(search=lambda *a, **k: [], format_cards=lambda cards: "")
    service.ask(message="помоги", history=[], subtopic_id=None,
                student_context={"current_topic": "Уравнения", "weak_topics": ["Проценты"],
                                 "recent_mistakes": ["x+2=5: ответил 7"]})
    prompt = fake.calls[-1][1]["input"]
    assert "КОНТЕКСТ УЧЕНИКА" in prompt and "Проценты" in prompt and "ответил 7" in prompt
    service.ask(message="помоги", history=[], subtopic_id=None)
    assert "Контекст ученика не передан" in fake.calls[-1][1]["input"]


def test_chat_endpoint_accepts_student_context_and_rejects_oversize(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("AXIOM_MOCK_LLM", "1")
    from app import main

    main.ai_tutor.mock = True
    main.ai_tutor.pedagogy = SimpleNamespace(search=lambda *a, **k: [], format_cards=lambda cards: "")
    c = TestClient(app)
    ok = c.post("/api/ai-tutor/chat", json={"message": "привет", "history": [],
                                            "student_context": {"weak_topics": ["Проценты"]}})
    assert ok.status_code == 200
    bad = c.post("/api/ai-tutor/chat", json={"message": "привет", "history": [],
                                             "student_context": {"recent_mistakes": ["x" * 301]}})
    assert bad.status_code == 422


def test_empty_base_url_env_means_openai_default(monkeypatch):
    """Регрессия: compose отдаёт неустановленный OPENAI_BASE_URL пустой строкой, и клиент слал запросы на адрес ''."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "")
    assert str(llm._make_client().base_url).startswith("https://api.openai.com/v1")
    monkeypatch.delenv("OPENAI_BASE_URL")
    assert str(llm._make_client().base_url).startswith("https://api.openai.com/v1")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://llm.example/v1")
    assert str(llm._make_client().base_url).startswith("https://llm.example/v1")


def test_chat_retries_without_temperature_when_model_rejects_it(fake):
    """Рассуждающие модели отвечают 400 на temperature≠1 — адаптер повторяет запрос без неё (навыки, 10.10)."""
    real_chat = fake._chat

    def picky(**kw):
        if "temperature" in kw:
            fake.calls.append(("chat-rejected", kw))
            raise RuntimeError("Error code: 400 - Unsupported value: 'temperature' does not support 0.2 with this model.")
        return real_chat(**kw)

    fake.chat.completions.create = picky
    assert llm.complete(user="u", default_model="m", temperature=0.2, json_mode=True, api="chat")
    assert [c[0] for c in fake.calls] == ["chat-rejected", "chat"] and "temperature" not in fake.calls[1][1]


def test_chat_other_errors_are_not_retried(fake):
    def boom(**kw):
        fake.calls.append(("chat", kw))
        raise RuntimeError("Error code: 401 - invalid key")

    fake.chat.completions.create = boom
    with pytest.raises(RuntimeError):
        llm.complete(user="u", default_model="m", temperature=0.2, api="chat")
    assert len(fake.calls) == 1


class FakeGigaHTTP:
    """Подменяет httpx.Client для GigaChat: токен по OAuth, затем chat/completions."""

    def __init__(self, text="Ответ", chat_statuses=(200,)):
        self.calls = []
        self.text = text
        self.chat_statuses = list(chat_statuses)
        self.arguments = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if "oauth" in url:
            n = sum("oauth" in c[0] for c in self.calls)
            payload = {"access_token": f"tok{n}", "expires_at": (time.time() + 1800) * 1000}
            return SimpleNamespace(status_code=200, json=lambda: payload)
        status = self.chat_statuses.pop(0) if self.chat_statuses else 200
        functions = kw["json"].get("functions")
        if functions and self.arguments is not None:   # ответ вызовом функции
            message = {"content": "", "function_call": {"name": functions[0]["name"], "arguments": self.arguments}}
        else:
            message = {"content": self.text}
        payload = {"choices": [{"message": message}]}
        return SimpleNamespace(status_code=status, json=lambda: payload)


@pytest.fixture
def giga(monkeypatch):
    for name in ("AXIOM_LLM_API_KEY", "OPENAI_API_KEY", "GIGACHAT_MODEL", "GIGACHAT_SCOPE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AXIOM_LLM_PROVIDER", "gigachat")
    monkeypatch.setenv("GIGACHAT_AUTH_KEY", "base64-auth-key")
    monkeypatch.setattr(llm, "_gigachat_token", {"value": None, "expires": 0.0})
    http = FakeGigaHTTP()
    monkeypatch.setattr(llm, "_gigachat_http", lambda: http)
    return http


def test_gigachat_key_is_separate_from_openai(monkeypatch):
    monkeypatch.setenv("AXIOM_LLM_PROVIDER", "gigachat")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("GIGACHAT_AUTH_KEY", raising=False)
    assert not llm.has_key()   # ключ OpenAI не подходит GigaChat
    monkeypatch.setenv("GIGACHAT_AUTH_KEY", "k")
    assert llm.has_key()


def test_gigachat_token_then_chat_and_token_is_cached(giga):
    assert llm.complete(system="sys", user="u", default_model="gpt-x", max_tokens=300, temperature=0.2) == "Ответ"
    oauth_url, oauth = giga.calls[0]
    assert "oauth" in oauth_url and oauth["headers"]["Authorization"] == "Basic base64-auth-key"
    assert oauth["data"] == {"scope": "GIGACHAT_API_PERS"} and oauth["headers"]["RqUID"]
    chat_url, chat = giga.calls[1]
    assert chat_url == "https://api.giga.chat/v1/chat/completions"   # старый gigachat.devices отключён с 25.12.2026
    assert chat["headers"]["Authorization"] == "Bearer tok1"
    body = chat["json"]
    assert body["model"] == "GigaChat-2"   # модель OpenAI вызывающего не уходит в GigaChat
    assert body["messages"][0] == {"role": "system", "content": "sys"} and body["max_tokens"] == 300
    llm.complete(user="u2", default_model="m")
    assert sum("oauth" in c[0] for c in giga.calls) == 1   # второй вызов — с тем же токеном


def test_gigachat_json_schema_goes_as_json_string_with_hint(giga):
    """Схема — словами в промпте, ответ — одной строкой: параметрами функции Pro путал массивы (14.10)."""
    giga.arguments = {"json": '```json\n{"reply": "Что дальше?", "step_ok": null, "done": false}\n```'}
    schema = {"type": "object", "properties": {"reply": {"type": "string"}}}
    out = llm.complete(system="sys", user="u", default_model="m", json_schema=schema)
    assert json.loads(out) == {"reply": "Что дальше?", "step_ok": None, "done": False}
    body = giga.calls[-1][1]["json"]
    assert body["functions"][0]["parameters"]["required"] == ["json"] and body["function_call"] == {"name": "result"}
    assert "- reply: строка" in body["messages"][0]["content"] and "response_format" not in body


def test_gigachat_json_fields_retry_when_answer_text_is_empty(giga):
    """GigaChat-2-Pro нарисовал график и оставил answer = «,» — повторяем общим способом."""
    replies = iter([{"answer": ",\n    ", "visual_spec": '{"type": "cartesian", "elements": []}'},
                    {"json": '{"answer": "Парабола, ветви вверх.", "visual_spec": {"type": "cartesian"}}'}])
    real_post, used = giga.post, []

    def post(url, **kw):
        if "completions" in url:
            giga.arguments = next(replies)
            used.append((kw["json"]["functions"][0]["parameters"]["required"], kw["json"]["max_tokens"]))
        return real_post(url, **kw)

    giga.post = post
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True, max_tokens=700,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out == {"answer": "Парабола, ветви вверх.", "visual_spec": {"type": "cartesian"}}
    assert used == [(["answer", "visual_spec"], 700), (["json"], 1400)]   # повтору — вдвое больше токенов


def test_extract_json_drops_doubled_closing_quote():
    # GigaChat-2-Pro, проверка части 2 (14.10): «…корня.""}»
    raw = '{"next_step": "Рассмотреть оба корня."", "score": 1, "empty": ""}'
    assert json.loads(llm.extract_json_object(raw)) == {"next_step": "Рассмотреть оба корня.", "score": 1, "empty": ""}


def test_gigachat_json_mode_uses_function_not_raw_text(giga):
    """Регрессия 14.10: ассистент показывал ученику «answer: … visual_spec:null» — текст модели без JSON."""
    giga.text = "answer: Натуральные числа…\n\nvisual_spec: null"
    giga.arguments = {"json": '{"answer": "Натуральные числа…", "visual_spec": null}'}
    out = llm.complete(user="u", default_model="m", json_mode=True)
    assert json.loads(out) == {"answer": "Натуральные числа…", "visual_spec": None}
    assert len(giga.calls[-1][1]["json"]["functions"]) == 1


def test_gigachat_plain_text_has_no_functions(giga):
    llm.complete(user="u", default_model="m")
    assert "functions" not in giga.calls[-1][1]["json"]


def test_schema_hint_describes_fields_of_real_schemas():
    from app.grader import GRADE_SCHEMA
    from app.together import SCHEMA

    grade = llm.schema_hint(GRADE_SCHEMA)
    assert "- score: целое число от 0 до 2" in grade
    assert "- strengths: массив, элементы — строка, не больше 4" in grade
    assert '"score": 0' in grade
    together = llm.schema_hint(SCHEMA)
    assert "- step_ok: true или false или null" in together and '"done": false' in together


def test_gigachat_refreshes_revoked_token_once(giga):
    giga.chat_statuses = [401, 200]
    assert llm.complete(user="u", default_model="m") == "Ответ"
    assert [c[0].rsplit("/", 1)[-1] for c in giga.calls] == ["oauth", "completions", "oauth", "completions"]
    assert giga.calls[-1][1]["headers"]["Authorization"] == "Bearer tok2"


def test_gigachat_errors_raise_llm_error_without_body(giga):
    giga.chat_statuses = [429]
    with pytest.raises(llm.LLMError, match="429"):
        llm.complete(user="u", default_model="m")


def test_extract_json_object_keeps_text_when_no_json():
    assert llm.extract_json_object("просто текст") == "просто текст"
    assert llm.extract_json_object('{"a": 1}') == '{"a": 1}'


def test_gigachat_ca_bundle_is_shipped():
    assert llm.GIGACHAT_CA_DEFAULT.is_file()
    llm._gigachat_http().close()   # контекст TLS собирается с нашим корневым сертификатом


def test_extract_json_repairs_gigachat_brackets():
    # реальный ответ GigaChat-2 на проверку части 2 (14.10): лишняя «]» перед «}»
    stray = '{"score": 1, "issues": ["пропущено второе решение"], "next_step": "проверить знак"]}'
    assert json.loads(llm.extract_json_object(stray))["next_step"] == "проверить знак"
    cut = 'Ответ: {"reply": "Что перенести в правую часть [слагаемое'
    assert json.loads(llm.extract_json_object(cut)) == {"reply": "Что перенести в правую часть [слагаемое"}
    assert json.loads(llm.extract_json_object('{"a": "}{]"} хвост {"b": 2}')) == {"a": "}{]"}


def test_gigachat_json_fields_become_function_params(giga):
    """Ассистент: поля answer/visual_spec — параметрами функции, рисунок строкой (14.10, живая проверка)."""
    giga.arguments = {"answer": "Натуральные числа — числа для счёта.", "visual_spec": "$[]$"}
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out == {"answer": "Натуральные числа — числа для счёта.", "visual_spec": None}
    params = giga.calls[-1][1]["json"]["functions"][0]["parameters"]
    assert params["required"] == ["answer", "visual_spec"] and params["properties"]["visual_spec"]["type"] == "string"
    giga.arguments = {"answer": "Парабола", "visual_spec": '{"type": "cartesian", "elements": []}'}
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out["visual_spec"] == {"type": "cartesian", "elements": []}


def test_openai_ignores_json_fields(fake):
    llm.complete(user="u", default_model="m", json_mode=True, api="chat", json_fields={"answer": "text"})
    assert "functions" not in fake.calls[-1][1] and fake.calls[-1][1]["response_format"] == {"type": "json_object"}


def test_gigachat_json_fields_missing_field_is_empty(giga):
    giga.arguments = {"answer": "Парабола с вершиной $(0;-4)$."}
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out == {"answer": "Парабола с вершиной $(0;-4)$.", "visual_spec": None}


def test_gigachat_text_field_drops_inlined_service_fields(giga):
    """14.10: модель вписала описание рисунка прямо в answer — ученик увидел бы «visual_spec = {…}»."""
    giga.arguments = {"answer": "Парабола, ветви вверх.\n\n    $$\n    \\text{visual\\_spec}=\n    {\"type\": \"cartesian\"",
                      "visual_spec": ""}
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out["answer"] == "Парабола, ветви вверх."
    giga.arguments = {"answer": "Число $a$ — натуральное.\n\n**visual_spec**: null", "visual_spec": ""}
    out = json.loads(llm.complete(user="u", default_model="m", json_mode=True,
                                  json_fields={"answer": "text", "visual_spec": "json"}))
    assert out["answer"] == "Число $a$ — натуральное."
