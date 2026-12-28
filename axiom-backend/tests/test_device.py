"""Устройство в журнале действий (app/core/device.py): что узнаём из заголовка браузера и что не храним."""
import json

import pytest
from sqlalchemy import update

import app.db.session as db_session
from app.core.device import device_of, device_text, parse_device
from app.core.legal import CONSENT_VERSION
from app.models.user import User
from tests.test_user_actions import _owner_and_pupil, actions, login

IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 "
          "Mobile/15E148 Safari/604.1")
KIT = "AppleWebKit/537.36 (KHTML, like Gecko)"
WIN = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {KIT}"


@pytest.mark.parametrize("ua, expected", [
    (IPHONE, ("телефон", "iOS", "Safari")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 "
     "Mobile/15E148 Safari/604.1", ("телефон", "iOS", "Chrome")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
     "YaBrowser/24.10.2.533.10 SA/3 Mobile/15E148 Safari/604.1", ("телефон", "iOS", "Яндекс Браузер")),
    ("Mozilla/5.0 (iPad; CPU OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 "
     "Safari/604.1", ("планшет", "iOS", "Safari")),
    (f"Mozilla/5.0 (Linux; Android 10; K) {KIT} Chrome/131.0.0.0 Mobile Safari/537.36", ("телефон", "Android", "Chrome")),
    (f"Mozilla/5.0 (Linux; Android 10; K) {KIT} Chrome/131.0.0.0 Safari/537.36", ("планшет", "Android", "Chrome")),
    (f"Mozilla/5.0 (Linux; Android 14; SAMSUNG SM-S918B) {KIT} SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36",
     ("телефон", "Android", "Samsung Internet")),
    ("Mozilla/5.0 (Android 14; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0", ("телефон", "Android", "Firefox")),
    (f"{WIN} Chrome/131.0.0.0 Safari/537.36", ("компьютер", "Windows", "Chrome")),
    (f"{WIN} Chrome/128.0.0.0 YaBrowser/24.10.0.0 Safari/537.36", ("компьютер", "Windows", "Яндекс Браузер")),
    (f"{WIN} Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0", ("компьютер", "Windows", "Edge")),
    (f"{WIN} Chrome/130.0.0.0 Safari/537.36 OPR/115.0.0.0", ("компьютер", "Windows", "Opera")),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
     ("компьютер", "macOS", "Safari")),
    ("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0", ("компьютер", "Linux", "Firefox")),
    ("Something (Windows NT 10.0)", ("компьютер", "Windows", "другой")),
    (f"Mozilla/5.0 (Linux; Android 10; K) {KIT} Chrome/131.0.0.0 Mobile Safari/537.36 EdgA/131.0.0.0", ("телефон", "Android", "Edge")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
     "EdgiOS/131.0.2903.68 Mobile/15E148 Safari/604.1", ("телефон", "iOS", "Edge")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/133.0 "
     "Mobile/15E148 Safari/605.1.15", ("телефон", "iOS", "Firefox")),
    ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
     "Mobile/15E148 Safari/604.1 OPT/5.0.0", ("телефон", "iOS", "Opera")),
    (f"Mozilla/5.0 (Linux; Android 14; K) {KIT} Version/4.0 Chrome/130.0.0.0 Mobile Safari/537.36 YaApp_Android/24.110 "
     "YaSearchBrowser/24.110", ("телефон", "Android", "Яндекс Браузер")),
])
def test_known_browsers(ua, expected):
    assert parse_device(ua) == dict(zip(("type", "os", "browser"), expected))


@pytest.mark.parametrize("ua", [None, "", "python-httpx/0.27", "curl/8.0", "\x00<script>", "x" * 5000 + " Windows"])
def test_unknown_is_not_recorded(ua):
    assert parse_device(ua, "375") is None


@pytest.mark.parametrize("raw, expected", [
    ("375", 375), ("767", 767), ("768", 700), ("1440", 1400), ("1536", 1500),
    (None, None), ("", None), ("0", None), ("199", None), ("99999", None), ("-375", None), ("37.5", None), ("٣٧٥", None),
    ("375; drop", None),
])
def test_width_is_rounded_and_checked(raw, expected):
    assert parse_device(IPHONE, raw).get("width") == expected


def test_only_after_the_new_consent():
    headers = {"user-agent": IPHONE, "x-viewport-width": "375"}
    assert device_text(device_of(headers, CONSENT_VERSION)) == "телефон · iOS · Safari · 375"
    for old in (None, "", "2026-10-01", "2026-12-19.2"):
        assert device_of(headers, old) is None
    assert device_text(None) is None and device_text({}) is None and device_text("x") is None


async def test_log_feed_and_exports_show_the_device_but_not_the_raw_header(client, monkeypatch):
    owner, pupil, uid = await _owner_and_pupil(client, monkeypatch)
    phone = {**pupil, "User-Agent": IPHONE, "X-Viewport-Width": "375"}
    await client.post("/api/v1/feedback", headers=phone, json={"category": "unclear", "message": "съехал экран"})
    row = (await actions())[-1]
    assert row.params == {"device": {"type": "телефон", "os": "iOS", "browser": "Safari", "width": 375}}

    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}", headers=owner)).json()
    entry = next(e for e in feed if e["kind"] == "action")
    assert entry["device"] == "телефон · iOS · Safari · 375" and "device" not in entry["details"]
    table = (await client.get(f"/api/v1/admin/actions/export.csv?user_id={uid}", headers=owner)).text
    assert "Устройство" in table.splitlines()[0] and "телефон · iOS · Safari · 375" in table
    everything = json.dumps((await client.get(f"/api/v1/admin/users/{uid}/export", headers=owner)).json())
    for text in (json.dumps(row.params), json.dumps(feed), table, everything):
        assert "Mozilla" not in text and "18_1" not in text


async def test_pupil_with_the_old_consent_has_no_device(client):
    pupil = await login(client, "old@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == "old@school.ru").values(consent_version="2026-12-19.2"))
        await db.commit()
    await client.post("/api/v1/feedback", headers={**pupil, "User-Agent": IPHONE, "X-Viewport-Width": "375"},
                      json={"category": "unclear", "message": "текст"})
    assert (await actions())[-1].params == {}


async def test_failed_action_keeps_both_the_reason_and_the_device(client, monkeypatch):
    """Ради таких записей устройство и пишем: что не получилось и на каком экране. У записей без устройства — пусто."""
    owner, pupil, uid = await _owner_and_pupil(client, monkeypatch)
    url = "/api/v1/progress/rhythm/pauses/11111111-1111-1111-1111-111111111111"
    assert (await client.delete(url, headers={**pupil, "User-Agent": IPHONE, "X-Viewport-Width": "375"})).status_code == 404
    await client.delete(url, headers=pupil)                                                # как запись до обновления
    params = (await actions())[-2].params
    assert params["error"] == "Пауза не найдена" and params["device"]["width"] == 375
    feed = (await client.get(f"/api/v1/admin/actions?user_id={uid}&kind=action", headers=owner)).json()
    assert [e["device"] for e in feed] == [None, "телефон · iOS · Safari · 375"]
    assert all("Пауза не найдена" in e["details"] for e in feed)
