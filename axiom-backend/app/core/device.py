"""С какого устройства сделано действие — для разбора жалоб «съехал экран» (docs/security/user-action-log.md).

Из заголовка браузера берём только тип, систему и название браузера, из ширины окна — округлённое число. Саму строку,
версии и модель не храним: по ним можно узнавать человека, а для разбора ошибок они не нужны. Заголовок присылает
клиент, его можно подделать — на этих данных ничего не решается.
"""
import re
from collections.abc import Mapping

from app.core.legal import DEVICE_CONSENT_VERSION

WIDTH_HEADER = "x-viewport-width"
MAX_UA = 512          # длиннее настоящих строк; хвост не разбираем

# Порядок важен: почти все браузеры называют себя ещё и Chrome, а Chrome — ещё и Safari
BROWSERS = (
    ("Яндекс Браузер", re.compile(r"YaBrowser/|YaApp_|YaSearchBrowser/")),
    ("Edge", re.compile(r"\bEdg(?:e|A|iOS)?/")),
    ("Opera", re.compile(r"\bOPR/|\bOPT/|\bOPiOS/")),
    ("Samsung Internet", re.compile(r"SamsungBrowser/")),
    ("Firefox", re.compile(r"\bFirefox/|\bFxiOS/")),
    ("Chrome", re.compile(r"\bChrome/|\bCriOS/")),
    ("Safari", re.compile(r"\bVersion/[\d.]+.*\bSafari/")),
)
SYSTEMS = (
    ("iOS", re.compile(r"\biPhone\b|\biPad\b|\biPod\b")),
    ("Android", re.compile(r"\bAndroid\b")),
    ("Windows", re.compile(r"\bWindows\b")),
    ("macOS", re.compile(r"\bMacintosh\b")),
    ("Linux", re.compile(r"\bLinux\b|\bX11\b")),
)


def _width(raw: str | None) -> int | None:
    """До 768 точно (на телефонах вёрстка зависит от каждого пикселя), шире — до сотен."""
    if not raw or not re.fullmatch(r"[0-9]{3,5}", raw):
        return None
    width = int(raw)
    if not 200 <= width <= 10_000:
        return None
    return width if width < 768 else width // 100 * 100


def parse_device(user_agent: str | None, width: str | None = None) -> dict | None:
    ua = (user_agent or "")[:MAX_UA]
    system = next((name for name, rx in SYSTEMS if rx.search(ua)), None)
    if system is None:
        return None                   # скрипт, робот или бессмыслица
    if re.search(r"\biPad\b|\bTablet\b", ua) or (system == "Android" and "Mobile" not in ua):
        kind = "планшет"
    elif system in ("iOS", "Android"):
        kind = "телефон"
    else:
        kind = "компьютер"
    device = {"type": kind, "os": system, "browser": next((name for name, rx in BROWSERS if rx.search(ua)), "другой")}
    px = _width(width)
    return {**device, "width": px} if px else device


def device_of(headers: Mapping[str, str], consent_version: str | None) -> dict | None:
    """Устройство — только у тех, кто согласился с редакцией политики, где оно названо."""
    if (consent_version or "") < DEVICE_CONSENT_VERSION:   # даты ГГГГ-ММ-ДД сравниваются как строки
        return None
    return parse_device(headers.get("user-agent"), headers.get(WIDTH_HEADER))


def device_text(device: dict | None) -> str | None:
    if not isinstance(device, dict):
        return None
    return " · ".join(str(device[k]) for k in ("type", "os", "browser", "width") if device.get(k)) or None
