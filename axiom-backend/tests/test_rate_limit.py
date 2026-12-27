"""
Тесты на срабатывание rate limiting. Используют пороги из auth.py напрямую
(не задают свои — если пороги в коде поменяются, тест должен продолжать
проверять «превысили лимит → 429», а не конкретное число N)."""
from app.api.v1 import auth as auth_module
from app.api.v1 import quiz as quiz_module


async def test_login_email_rate_limit_returns_429(client):
    email = "bruteforce_target@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correctpassword123", "grade": 9, "parental_consent": True},
    )

    limit = auth_module.LOGIN_PER_EMAIL_15MIN
    assert limit <= 5  # защиту от перебора пароля не ослабляем ради школьного пилота
    last_status = None
    for _ in range(limit + 2):
        resp = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrongpassword"}
        )
        last_status = resp.status_code

    assert last_status == 429
    assert "Retry-After" in resp.headers


async def test_register_ip_rate_limit_returns_429(client):
    limit = auth_module.REGISTER_PER_IP_HOUR
    last_status = None
    for i in range(limit + 2):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": f"spam{i}@example.com", "password": "testpassword123", "grade": 9, "parental_consent": True},
        )
        last_status = resp.status_code

    assert last_status == 429


async def test_quiz_ip_rate_limit_fits_a_class(client):
    """Прогноз без регистрации открывают классом с одного школьного адреса: 30 человек проходят, сбой скрипта – нет."""
    limit = quiz_module.QUIZ_START_PER_IP_HOUR
    assert limit >= 30
    # банк заданий здесь не нужен: без него ответ 503, а лимит считается раньше
    statuses = [(await client.post("/api/v1/quiz")).status_code for _ in range(limit + 1)]
    assert 429 not in statuses[:limit]
    assert statuses[limit] == 429


async def test_password_reset_request_email_rate_limit(client):
    email = "reset_target@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "testpassword123", "grade": 9, "parental_consent": True},
    )

    limit = 3  # rate_limit_by_key("pwreset-request-email", ..., max_requests=3, ...)
    last_status = None
    for _ in range(limit + 2):
        resp = await client.post("/api/v1/auth/password-reset/request", json={"email": email})
        last_status = resp.status_code

    assert last_status == 429


async def test_rate_limit_does_not_leak_across_different_emails(client):
    """Лимит по email не должен блокировать других пользователей."""
    for i in range(3):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "victim@example.com", "password": "wrong"},
        )

    resp = await client.post(
        "/api/v1/auth/login", json={"email": "unrelated@example.com", "password": "wrong"}
    )
    assert resp.status_code == 401  # не 429 — это другой email, свой лимит


# --- Класс за одним IP (школьный Wi-Fi): лимиты по IP не должны мешать уроку ------------------------------------

CLASS_SIZE = 30


async def test_whole_class_behind_one_ip_can_register_and_log_in(client):
    for i in range(CLASS_SIZE):
        reg = await client.post("/api/v1/auth/register", json={
            "email": f"pupil{i}@school.example.com", "password": "testpassword123", "grade": 9, "parental_consent": True})
        assert reg.status_code == 201, (i, reg.status_code)
    for i in range(CLASS_SIZE):
        login = await client.post("/api/v1/auth/login", json={"email": f"pupil{i}@school.example.com", "password": "testpassword123"})
        assert login.status_code == 200, (i, login.status_code)


async def test_login_ip_limit_still_stops_mass_guessing(client):
    statuses = []
    for i in range(auth_module.LOGIN_PER_IP_15MIN + 2):
        resp = await client.post("/api/v1/auth/login", json={"email": f"nobody{i}@example.com", "password": "wrongpassword"})
        statuses.append(resp.status_code)
    assert statuses[-1] == 429 and set(statuses[: auth_module.LOGIN_PER_IP_15MIN]) == {401}
