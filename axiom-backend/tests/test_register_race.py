"""Двойной клик по «Зарегистрироваться»: два одновременных запроса с одним email.
Проверка уникальности через SELECT до INSERT гонкой не защищает — защищает UNIQUE-индекс, а его нарушение
должно превращаться в понятный 409, а не в 500 (technical-debt.md, H6)."""
import asyncio


async def test_concurrent_duplicate_registration_gives_409_not_500(client):
    payload = {"email": "race@example.com", "password": "testpassword123", "grade": 9, "parental_consent": True}

    results = await asyncio.gather(
        client.post("/api/v1/auth/register", json=payload),
        client.post("/api/v1/auth/register", json=payload),
        client.post("/api/v1/auth/register", json=payload),
        return_exceptions=True,
    )

    assert not [r for r in results if isinstance(r, Exception)], results  # необработанная ошибка приложения = 500
    assert sorted(r.status_code for r in results) == [201, 409, 409]


async def test_sequential_duplicate_still_gives_409(client):
    payload = {"email": "dup@example.com", "password": "testpassword123", "grade": 9, "parental_consent": True}
    assert (await client.post("/api/v1/auth/register", json=payload)).status_code == 201
    second = await client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409 and "уже зарегистрирован" in second.json()["detail"]
