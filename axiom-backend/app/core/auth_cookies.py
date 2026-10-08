"""
Сессия ученика в httpOnly-cookie вместо токенов в localStorage (technical-debt.md, H4).

Зачем: токен в localStorage читается любым JS на странице, то есть любой XSS уносит сессию насовсем. httpOnly-cookie
недоступна скриптам: XSS по-прежнему может действовать от имени ученика, пока открыта вкладка, но не может украсть
сессию и использовать её где-то ещё.

Три cookie:
  axiom_access   — access-токен, HttpOnly, Path=/, живёт ACCESS_TOKEN_EXPIRE_MINUTES;
  axiom_refresh  — refresh-токен, HttpOnly, Path=/api/v1/auth (уходит только на auth-эндпоинты), живёт REFRESH_TOKEN_EXPIRE_DAYS;
  axiom_session  — маркер «сессия есть» (значение «1», не секрет, НЕ HttpOnly): фронтенд по нему решает, стоит ли
                   пробовать /auth/refresh. Без маркера анонимные посетители дёргали бы refresh и съедали его лимит по IP
                   (за одним NAT в школе это общий лимит).

Защита от CSRF (cookie уходит браузером сама, в отличие от заголовка Authorization):
  1. SameSite=Lax: чужой сайт не может отправить cookie в POST;
  2. изменяющий запрос (не GET/HEAD/OPTIONS) с cookie-сессией обязан нести заголовок X-Requested-With: axiom — чужой
     сайт не может добавить свой заголовок без разрешения CORS (preflight);
  3. если пришёл заголовок Origin, он должен совпадать с FRONTEND_URL.
Запросы с заголовком Authorization: Bearer (скрипты, тесты, не-браузерные клиенты) от CSRF не страдают и этих проверок не проходят.

Требование к размещению: фронтенд и backend должны быть «одного сайта» (same-site): один домен или поддомены одного
домена, либо localhost с разными портами. На разных зарегистрированных доменах браузер не отправит SameSite-cookie.
"""
from fastapi import HTTPException, Request, Response, status

from app.core.config import settings

ACCESS_COOKIE = "axiom_access"
REFRESH_COOKIE = "axiom_refresh"
SESSION_MARKER_COOKIE = "axiom_session"
REFRESH_COOKIE_PATH = "/api/v1/auth"

CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "axiom"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def cookie_secure() -> bool:
    """Secure-флаг: явно из COOKIE_SECURE, иначе по схеме FRONTEND_URL (https → Secure)."""
    if settings.cookie_secure is not None:
        return settings.cookie_secure
    return settings.frontend_url.lower().startswith("https://")


def set_auth_cookies(response: Response, *, access: str, refresh: str | None = None) -> None:
    """Ставит cookie сессии. refresh=None — только access (обновление токена: refresh-cookie остаётся прежней)."""
    secure = cookie_secure()
    response.set_cookie(
        ACCESS_COOKIE, access, max_age=settings.access_token_expire_minutes * 60,
        httponly=True, secure=secure, samesite="lax", path="/",
    )
    if refresh is not None:
        refresh_age = settings.refresh_token_expire_days * 86400
        response.set_cookie(
            REFRESH_COOKIE, refresh, max_age=refresh_age,
            httponly=True, secure=secure, samesite="lax", path=REFRESH_COOKIE_PATH,
        )
        response.set_cookie(
            SESSION_MARKER_COOKIE, "1", max_age=refresh_age,
            httponly=False, secure=secure, samesite="lax", path="/",
        )


def clear_auth_cookies(response: Response) -> None:
    secure = cookie_secure()
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=secure, httponly=True, samesite="lax")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, secure=secure, httponly=True, samesite="lax")
    response.delete_cookie(SESSION_MARKER_COOKIE, path="/", secure=secure, httponly=False, samesite="lax")


def verify_cookie_request(request: Request) -> None:
    """403, если изменяющий запрос с cookie-сессией не прошёл проверки CSRF (см. описание модуля)."""
    if request.method in SAFE_METHODS:
        return
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Запрос отклонён: нет заголовка защиты от CSRF")
    origin = request.headers.get("origin")
    if origin is not None and origin.rstrip("/") != settings.frontend_url.rstrip("/"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Запрос отклонён: чужой источник (Origin)")
