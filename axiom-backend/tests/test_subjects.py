"""MVP — только математика: скрытые предметы нельзя запросить через API (решение 4,
docs/architecture/ai-integration.md). Данные по ним остаются в БД."""
from app.core.config import settings
from app.core.subjects import enabled_subjects


def test_default_is_math_only_and_unknown_values_ignored(monkeypatch):
    assert enabled_subjects() == ["math"]
    monkeypatch.setattr(settings, "enabled_subjects", " math, russian ,physics,")
    assert enabled_subjects() == ["math", "russian"]


async def test_hidden_subject_rejected_everywhere(client, auth_headers):
    headers, _ = auth_headers
    for url in ("/api/v1/trainer/next-task", "/api/v1/trainer/skill-map"):
        resp = await client.get(url, params={"subject": "russian"}, headers=headers)
        assert resp.status_code == 422, url
    assert (await client.post("/api/v1/diagnostics/start", params={"subject": "russian"}, headers=headers)).status_code == 422
    chat = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "russian", "message": "привет"})
    assert chat.status_code == 422
    unknown = await client.post("/api/v1/assistant/chat", headers=headers, json={"subject": "chemistry", "message": "привет"})
    assert unknown.status_code == 422


async def test_math_still_works_and_dashboard_lists_only_math(client, auth_headers):
    headers, _ = auth_headers
    assert (await client.get("/api/v1/trainer/next-task", params={"subject": "math"}, headers=headers)).status_code == 200
    dash = await client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert [s["subject"] for s in dash.json()["progress"]] == ["math"]
