import logging
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_cookies import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    set_auth_cookies,
    verify_cookie_request,
)
from app.core.action_log import remember_user
from app.core.config import settings
from app.core.email import send_password_reset_email
from app.core.legal import CONSENT_VERSION
from app.core.experiment import assign_group
from app.core.staff import admin_emails, email_is, staff_role
from app.core.rate_limit import rate_limit_by_ip, rate_limit_by_key
from app.core.redis import get_redis
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    token_is_current,
    hash_password,
    verify_password,
)
from app.core.vk_oauth import build_authorize_url, exchange_code, new_code_verifier
from app.db.session import get_db
from app.models.analytics import AnalyticsEvent
from app.models.user import User
from app.schemas.user import (
    DELETE_CONFIRMATION,
    AccountDeleteIn,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    TokenPair,
    UserLogin,
    UserOut,
    UserRegister,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("axiom.auth")

# Лимиты по IP рассчитаны на класс за одним адресом (школьный Wi-Fi, NAT): 30 учеников регистрируются и входят
# одновременно. От перебора паролей защищает лимит по email (LOGIN_PER_EMAIL), его не ослабляем.
REGISTER_PER_IP_HOUR = 40
LOGIN_PER_IP_15MIN = 60
LOGIN_PER_EMAIL_15MIN = 5
REFRESH_PER_IP_15MIN = 300      # refresh требует действующий токен — перебирать нечего, лимит только от сбоев клиента
VK_CALLBACK_PER_IP_HOUR = 60
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

PASSWORD_RESET_TTL_SECONDS = 30 * 60
BLOCKED_DETAIL = "Вход в аккаунт заблокирован. Напишите на axiom-mvp@mail.ru"
PASSWORD_RESET_KEY_PREFIX = "pwdreset:"


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_ip("register", max_requests=REGISTER_PER_IP_HOUR, window_seconds=3600))],
)
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(email_is(payload.email)))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email уже зарегистрирован")
    parent_email = payload.parent_email.lower() if payload.parent_email else None
    if parent_email and parent_email == payload.email.lower():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Почта родителя должна отличаться от почты ребёнка (логина)")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        grade=payload.grade,
        parental_consent_given=True,
        parental_consent_at=datetime.now(timezone.utc),
        consent_version=CONSENT_VERSION,
        parent_email=parent_email,
    )
    if payload.email.lower() not in admin_emails():   # владелец в эксперименте не участвует
        await assign_group(db, user)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        # Двойной клик или два параллельных запроса: оба прошли SELECT выше, второй упёрся в UNIQUE-индекс email.
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email уже зарегистрирован")
    await db.refresh(user)
    if parent_email:
        # родитель регистрировал сам, но почту всё равно подтверждает по ссылке — опечатка не уведёт отчёты чужому
        from app.parent_report import send_confirmation
        await send_confirmation(user, parent_email)
    return user


@router.post(
    "/login",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit_by_ip("login", max_requests=LOGIN_PER_IP_15MIN, window_seconds=900))],
)
async def login(payload: UserLogin, response: Response, db: AsyncSession = Depends(get_db)):
    # Отдельный лимит по email — защищает конкретный аккаунт от перебора,
    # даже если атакующий распределяет попытки по разным IP.
    await rate_limit_by_key("login-email", payload.email, max_requests=LOGIN_PER_EMAIL_15MIN, window_seconds=900)

    user = await db.scalar(select(User).where(email_is(payload.email)))
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный email или пароль")
    if user.blocked_at:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=BLOCKED_DETAIL)

    return _issue_session(response, user)


@router.post(
    "/refresh",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit_by_ip("refresh", max_requests=REFRESH_PER_IP_15MIN, window_seconds=900))],
)
async def refresh(
    request: Request, response: Response, payload: RefreshRequest | None = None, db: AsyncSession = Depends(get_db),
):
    """Обмен refresh-токена на новый access-токен — без него сессия обрывалась бы через ACCESS_TOKEN_EXPIRE_MINUTES
    (60 мин) без возможности переавторизации (docs/architecture/technical-debt.md, C4).

    Токен берётся из тела (скрипты) или из cookie axiom_refresh (браузер). Для cookie действуют проверки CSRF.
    Если cookie-сессия недействительна, ответ 401 ещё и стирает cookie: фронтенд перестаёт пробовать обновление.
    refresh_token не ротируется и действует до истечения (REFRESH_TOKEN_EXPIRE_DAYS) либо до отзыва сессий:
    сброс пароля увеличивает User.token_version, и токены прежней версии перестают приниматься."""
    from_cookie = payload is None
    token = payload.refresh_token if payload else request.cookies.get(REFRESH_COOKIE)
    if from_cookie and token:
        verify_cookie_request(request)

    def invalid(detail: str):
        if not from_cookie:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)
        failure = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": detail})
        clear_auth_cookies(failure)
        return failure

    if not token:
        return invalid("Невалидный refresh-токен")
    try:
        token_payload = decode_token(token)
        if token_payload.get("type") != "refresh":
            raise ValueError("wrong token type")
        user_id = uuid.UUID(token_payload["sub"])
    except (JWTError, ValueError, KeyError):
        return invalid("Невалидный refresh-токен")

    user = await db.get(User, user_id)
    if not user:
        return invalid("Пользователь не найден")
    if not token_is_current(token_payload, user.token_version):
        return invalid("Сессия завершена. Войдите заново")

    access = create_access_token(user.id, user.token_version)
    set_auth_cookies(response, access=access)  # refresh-cookie остаётся прежней
    return TokenPair(access_token=access, refresh_token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request):
    """Выход: стирает cookie сессии. Работает и без действующей сессии (идемпотентен).
    Выход стирает cookie этого браузера; токены на других устройствах отзывает только сброс пароля (token_version)."""
    if request.cookies.get(ACCESS_COOKIE) or request.cookies.get(REFRESH_COOKIE):
        verify_cookie_request(request)  # иначе чужой сайт мог бы разлогинить ученика
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_auth_cookies(out)
    return out


def _issue_session(response: Response, user: User) -> TokenPair:
    """Пара токенов: в cookie (для браузера) и в теле ответа (для скриптов и тестов; фронтенд тело игнорирует)."""
    tokens = TokenPair(
        access_token=create_access_token(user.id, user.token_version),
        refresh_token=create_refresh_token(user.id, user.token_version),
    )
    set_auth_cookies(response, access=tokens.access_token, refresh=tokens.refresh_token)
    return tokens


def _request_token(request: Request, bearer: str | None) -> tuple[str | None, bool]:
    """Откуда токен: заголовок Authorization (приоритет) или cookie. Второй элемент — пришёл ли он из cookie."""
    if bearer:
        return bearer, False
    cookie = request.cookies.get(ACCESS_COOKIE)
    return (cookie, True) if cookie else (None, False)


async def get_current_user(
    request: Request, bearer: str | None = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db),
) -> User:
    token, from_cookie = _request_token(request, bearer)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"},
        )
    if from_cookie:
        verify_cookie_request(request)  # до разбора токена: не раскрываем, валиден ли он
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise ValueError("wrong token type")
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Невалидный токен")

    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Пользователь не найден")
    if not token_is_current(payload, user.token_version):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия завершена. Войдите заново")
    if user.blocked_at:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=BLOCKED_DETAIL)
    remember_user(request, user)   # журнал действий и группа эксперимента (app/core/action_log.py)
    return user


async def get_current_user_optional(
    request: Request, bearer: str | None = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)
) -> User | None:
    """Как get_current_user, но не требует авторизации — для эндпоинтов вроде
    /events, которые обязаны принимать события и до логина (signup_failed,
    login_failed), но должны безопасно проставлять user_id, когда токен есть,
    а не доверять user_id, присланному клиентом в теле запроса. Cookie-сессия без заголовка защиты от CSRF здесь
    не ошибка 403, а анонимный запрос: аналитика не должна падать."""
    token, from_cookie = _request_token(request, bearer)
    if not token:
        return None
    if from_cookie:
        try:
            verify_cookie_request(request)
        except HTTPException:
            return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, ValueError, KeyError):
        return None
    user = await db.get(User, user_id)
    return user if user and token_is_current(payload, user.token_version) and not user.blocked_at else None


@router.get("/me", response_model=UserOut)
async def read_current_user(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return UserOut.model_validate(user).model_copy(update={"has_password": bool(user.password_hash),
                                                           "staff_role": await staff_role(db, user)})


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(payload: AccountDeleteIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Удаление аккаунта по запросу ученика или родителя (152-ФЗ: отзыв согласия, удаление ПД).

    Удаляется всё: пользователь и каскадом попытки, занятия, карта навыков, ошибки, XP, диалоги, обратная связь;
    события аналитики с его id стираются явно (у них ON DELETE SET NULL, иначе они остались бы в базе).
    Защита от случайного и чужого удаления: защитное слово + пароль (если он есть), CSRF-проверки cookie-сессии
    (через get_current_user), не больше 5 попыток за 15 минут на аккаунт — пароль здесь нельзя перебирать."""
    await rate_limit_by_key("delete-account", str(user.id), max_requests=5, window_seconds=900)
    if payload.confirm.strip().upper() != DELETE_CONFIRMATION:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Введите слово {DELETE_CONFIRMATION}")
    if user.password_hash and not (payload.password and verify_password(payload.password, user.password_hash)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Неверный пароль")

    await db.execute(delete(AnalyticsEvent).where(AnalyticsEvent.user_id == user.id))
    await db.delete(user)
    await db.commit()
    logger.info("account deleted")  # без id и email: после удаления в логах не должно оставаться следа ученика

    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_auth_cookies(out)
    return out


# ---------- VK ID ----------

VK_STATE_TTL_SECONDS = 10 * 60
VK_STATE_KEY_PREFIX = "vkstate:"


@router.get("/vk/login")
async def vk_login():
    """Отдаёт фронтенду URL для редиректа на VK OAuth.

    state — одноразовый nonce против login CSRF: сохраняем его в Redis,
    чтобы на /vk/callback убедиться, что запрос — продолжение именно этого
    инициированного нами флоу, а не подделанный сторонним сайтом редирект
    с чужим code (см. docs/security/security-audit.md, находка 7).
    Под тем же ключом — code_verifier (PKCE, VK ID): он не покидает сервер, VK получает только его хеш."""
    state = secrets.token_urlsafe(32)   # VK ID: не короче 32 символов из a-z, A-Z, 0-9, «_», «-»
    verifier = new_code_verifier()
    redis = get_redis()
    await redis.setex(f"{VK_STATE_KEY_PREFIX}{state}", VK_STATE_TTL_SECONDS, verifier)
    return {"authorize_url": build_authorize_url(state, verifier), "state": state}


@router.get(
    "/vk/callback",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit_by_ip("vk-callback", max_requests=VK_CALLBACK_PER_IP_HOUR, window_seconds=3600))],
)
async def vk_callback(
    code: str, state: str, device_id: str, parental_consent: bool, response: Response,
    db: AsyncSession = Depends(get_db),
):
    redis = get_redis()
    state_key = f"{VK_STATE_KEY_PREFIX}{state}"
    verifier = await redis.get(state_key)
    if not verifier:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сессия авторизации через VK истекла или недействительна. Попробуйте войти ещё раз.",
        )
    await redis.delete(state_key)  # одноразовый — использован независимо от исхода exchange_code ниже

    try:
        vk_data = await exchange_code(code, verifier, device_id, state)
    except Exception:
        logger.warning("VK ID: обмен кода не удался", exc_info=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Не удалось авторизоваться через VK")

    vk_id = str(vk_data["user_id"])
    email = vk_data.get("email")

    user = await db.scalar(select(User).where(User.vk_id == vk_id))
    if not user:
        # По почте к чужому аккаунту не привязываем: при регистрации она не подтверждается, и заранее заведённый
        # посторонним аккаунт с этим адресом достался бы владельцу вместе с чужим паролем.
        if email and await db.scalar(select(User.id).where(email_is(email))):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Аккаунт с этой почтой уже есть. Войдите по почте и паролю, а если пароль забыт "
                       "или вы его не задавали — восстановите его",
            )
        if not parental_consent:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Для регистрации требуется согласие родителя/законного представителя "
                       "на обработку персональных данных",
            )
        user = User(
            vk_id=vk_id, email=email.lower() if email else None,
            parental_consent_given=True, parental_consent_at=datetime.now(timezone.utc),
            consent_version=CONSENT_VERSION,
        )
        await assign_group(db, user)
        db.add(user)
        await db.commit()
        await db.refresh(user)

    if user.blocked_at:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=BLOCKED_DETAIL)
    return _issue_session(response, user)


# ---------- Восстановление пароля ----------

@router.post(
    "/password-reset/request",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_by_ip("pwreset-request", max_requests=5, window_seconds=3600))],
)
async def request_password_reset(payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    await rate_limit_by_key("pwreset-request-email", payload.email, max_requests=3, window_seconds=3600)

    user = await db.scalar(select(User).where(email_is(payload.email)))
    # Намеренно не сообщаем, найден email или нет — иначе можно перебором узнать,
    # кто зарегистрирован. Ответ 202 одинаковый в обоих случаях.
    if user:
        token = secrets.token_urlsafe(32)
        redis = get_redis()
        await redis.setex(f"{PASSWORD_RESET_KEY_PREFIX}{token}", PASSWORD_RESET_TTL_SECONDS, str(user.id))
        reset_link = f"{settings.frontend_url}/reset-password?token={token}"
        await send_password_reset_email(user.email, reset_link)
    return {"detail": "Если email зарегистрирован, письмо с инструкцией отправлено"}


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit_by_ip("pwreset-confirm", max_requests=15, window_seconds=3600))],
)
async def confirm_password_reset(payload: PasswordResetConfirm, db: AsyncSession = Depends(get_db)):
    redis = get_redis()
    key = f"{PASSWORD_RESET_KEY_PREFIX}{payload.token}"
    user_id = await redis.get(key)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ссылка недействительна или истекла")

    user = await db.get(User, uuid.UUID(user_id))
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Пользователь не найден")

    if not user.password_hash:
        # Пароля не было — аккаунт создан через VK. Ссылка из письма — первое доказательство, чья это почта:
        # привязку VK снимаем, иначе занявший чужой адрес через VK сохранил бы вход.
        user.vk_id = None
    user.password_hash = hash_password(payload.new_password)
    user.token_version = (user.token_version or 0) + 1  # отзывает все выданные сессии, в том числе украденные
    await db.commit()
    await redis.delete(key)  # токен одноразовый
    return {"detail": "Пароль обновлён"}
