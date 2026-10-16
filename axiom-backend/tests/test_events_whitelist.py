"""Каждое событие, которое шлёт фронтенд (track("…")), есть в ALLOWED_EVENTS — иначе сервер молча отвечает 422,
и событие теряется (так в октябре 2026 потерялась воронка «прогноз за 10 минут»)."""
import re
from pathlib import Path

import pytest

from app.schemas.analytics import ALLOWED_EVENTS

FRONTEND = Path(__file__).resolve().parents[2] / "axiom-frontend"


@pytest.mark.skipif(not FRONTEND.exists(), reason="нет исходников фронтенда рядом (контейнер)")
def test_frontend_events_are_allowed():
    names = set()
    for folder in ("app", "components", "lib"):
        for path in (FRONTEND / folder).rglob("*.ts*"):
            names |= set(re.findall(r'track\("([A-Za-z0-9_]+)"', path.read_text(encoding="utf-8")))
    assert names, "не нашли ни одного track(…) — поменялся способ отправки событий?"
    assert sorted(names - ALLOWED_EVENTS) == []
