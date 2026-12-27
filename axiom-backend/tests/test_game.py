"""«Моя страница» через API: начисления из истории, магазин, профиль, подарки (app/api/v1/game.py)."""
import asyncio
import base64
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update

import app.db.session as db_session
from app.core import game_catalog as C
from app.models.game import Avatar, CoinEvent, GameProfile, Gift
from app.models.progress import XpEvent
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

URL = "/api/v1/game"


async def login(client, email):
    data = {"email": email, "password": "testpassword123"}
    await client.post("/api/v1/auth/register", json={**data, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json=data)
    client.cookies.clear()
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def add(email, *rows):
    async with db_session.AsyncSessionLocal() as db:
        user_id = await db.scalar(select(User.id).where(User.email == email))
        for make in rows:
            db.add(make(user_id))
        await db.commit()


def coins(amount):
    return lambda u: CoinEvent(user_id=u, ref=f"test:{uuid.uuid4()}", amount=amount, label="тест")


async def page(client, h):
    resp = await client.get(URL, headers=h)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_requires_login(client):
    assert (await client.get(URL)).status_code == 401


async def test_answer_brings_coins_once(client):
    h = await login(client, "a@x.ru")
    assert (await page(client, h))["coins"] == 0
    async with db_session.AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).where(TrainerTask.question == "2 + 2 = ?"))
    assert (await client.post("/api/v1/trainer/submit", headers=h, json={"task_id": str(task.id), "answer": "4"})).status_code == 200
    first = await page(client, h)
    assert first["coins"] == 5 + 3 + 20                       # задача с первой попытки и достижение «Первый шаг»
    assert {n["type"] for n in first["notices"]} == {"coins", "achievement"}
    assert first["streak"]["current"] == 1 and first["today_stats"]["correct"] == 1
    again = await page(client, h)
    assert again["coins"] == first["coins"] and again["notices"] == []


async def test_first_visit_credits_the_past_with_one_notice_and_parallel_requests_do_not_double(client):
    h = await login(client, "b@x.ru")
    async with db_session.AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).limit(1))
    await add("b@x.ru", lambda u: TaskAttempt(user_id=u, task_id=task.id, submitted_answer="4", is_correct=True,
                                              created_at=datetime.now(timezone.utc) - timedelta(days=5)))
    pages = await asyncio.gather(*(page(client, h) for _ in range(5)))
    assert {p["coins"] for p in pages} == {28}
    notices = [n for p in pages for n in p["notices"]]
    assert len(notices) == 1 and notices[0]["coins"] == 28


async def test_shop_checks_price_level_and_ownership(client):
    h = await login(client, "c@x.ru")
    buy = lambda i: client.post(f"{URL}/buy", headers=h, json={"item_id": i})  # noqa: E731
    assert (await buy("accent.pink")).status_code == 409                      # коинов нет
    await add("c@x.ru", coins(1000))
    assert "уровне 8" in (await buy("accent.gold")).json()["detail"]
    assert (await client.patch(f"{URL}/profile", headers=h, json={"look": {"accent": "accent.pink"}})).status_code == 409
    results = await asyncio.gather(buy("accent.pink"), buy("accent.pink"))
    assert sorted(r.status_code for r in results) == [200, 409]
    state = await page(client, h)
    assert state["coins"] == 1000 - 120 + 10 and state["spent"] == 120         # + достижение «Обновка»
    worn = await client.patch(f"{URL}/profile", headers=h, json={"look": {"accent": "accent.pink"}})
    assert worn.json()["profile"]["look"]["accent"] == "accent.pink"
    await add("c@x.ru", lambda u: XpEvent(user_id=u, amount=5000, reason="correct_answer"))
    assert (await buy("accent.gold")).status_code == 200
    assert (await buy("title.sniper")).status_code == 409 and (await buy("нет такого")).status_code == 404
    assert (await client.patch(f"{URL}/profile", headers=h, json={"look": {"frame": "accent.pink"}})).status_code == 422


async def test_look_defaults_apply_until_the_student_chooses(client):
    h = await login(client, "look@x.ru")
    wear = lambda look: client.patch(f"{URL}/profile", headers=h, json={"look": look})  # noqa: E731
    state = await page(client, h)
    assert (state["profile"]["look"]["accent"], state["profile"]["look"]["page_wallpaper"]) == ("accent.flow", "wall.none")
    assert {"accent.flow", "accent.violet"} <= set(state["owned"])                # прежний цвет остался бесплатным
    for item in ("accent.violet", "accent.flow"):
        assert (await wear({"accent": item})).json()["profile"]["look"]["accent"] == item
    # в базе цвет, которого у ученика нет: показываем вид по умолчанию, остальной выбор не теряется
    assert (await wear({"page_wallpaper": "wall.midnight"})).status_code == 200
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User.id).where(User.email == "look@x.ru"))
        await db.execute(update(GameProfile).where(GameProfile.user_id == user).values(look={"accent": "accent.gone", "page_wallpaper": "wall.midnight"}))
        await db.commit()
    look = (await page(client, h))["profile"]["look"]
    assert (look["accent"], look["page_wallpaper"]) == ("accent.flow", "wall.midnight")


async def test_freeze_saves_the_streak(client):
    h = await login(client, "d@x.ru")
    await add("d@x.ru", coins(500))
    for code in (200, 200, 200, 409):
        assert (await client.post(f"{URL}/buy", headers=h, json={"item_id": "freeze"})).status_code == code
    async with db_session.AsyncSessionLocal() as db:
        task = await db.scalar(select(TrainerTask).limit(1))
    await add("d@x.ru", lambda u: TaskAttempt(user_id=u, task_id=task.id, submitted_answer="4", is_correct=True,
                                              created_at=datetime.now(timezone.utc) - timedelta(days=3)))
    state = await page(client, h)
    assert (state["streak"]["current"], state["streak"]["freezes"], len(state["frozen_days"])) == (1, 1, 2)
    assert "freeze" in {n["type"] for n in state["notices"]}


async def test_profile_text_is_checked_and_showcase_holds_only_earned(client):
    h = await login(client, "e@x.ru")
    patch = lambda **b: client.patch(f"{URL}/profile", headers=h, json=b)  # noqa: E731
    ok = (await patch(nickname="  Кот <b> Шрёдингера ", motto="Каждый день по чуть-чуть", widgets=["goal", "x"],
                      showcase=["profile", "tasks_1000"])).json()
    assert ok["profile"]["nickname"] == "Кот b Шрёдингера" and ok["profile"]["widgets"] == ["goal"]
    assert ok["profile"]["showcase"] == []                                     # достижение открылось этим же запросом
    assert (await patch(showcase=["profile", "tasks_1000"])).json()["profile"]["showcase"] == ["profile"]
    for nick in ("иди на хуй", "заебись", "бля", "t.me/kot", "8 900 123 45 67", "я@mail.ru"):
        assert (await patch(nickname=nick)).status_code == 422, nick
    for nick in ("Хлебушек", "Себастьян", "Команда 2026", "Требуха", "Страхуй друга", "Рублик"):
        assert (await patch(nickname=nick)).status_code == 200, nick


async def _gift(client, h, item, request_id=None):
    return await client.post(f"{URL}/gifts", headers=h, json={"item_id": item, "request_id": request_id or str(uuid.uuid4())})


async def test_sticker_goes_to_a_friend_by_code(client):
    a, b, c = [await login(client, f"{n}@g.ru") for n in "abc"]
    assert (await _gift(client, a, "sticker.cat")).status_code == 409           # не на что
    async with db_session.AsyncSessionLocal() as db:
        assert (await db.scalars(select(Gift))).all() == []
    await add("a@g.ru", coins(100))
    await client.patch(f"{URL}/profile", headers=a, json={"nickname": "Аня"})
    rid = str(uuid.uuid4())
    sent = [(await _gift(client, a, "sticker.cat", rid)).json() for _ in range(2)]
    assert sent[0] == sent[1]                                                  # повтор запроса второй раз не списал
    redeem = lambda h: client.post(f"{URL}/gifts/redeem", headers=h, json={"code": sent[0]["code"].lower()})  # noqa: E731
    assert (await redeem(a)).status_code == 409
    got = (await redeem(b)).json()
    assert got["from"] == "Аня" and got["item"]["id"] == "sticker.cat"
    assert (await redeem(b)).status_code == 200 and (await redeem(c)).status_code == 409
    state = (await client.patch(f"{URL}/profile", headers=b, json={"stickers": [got["id"]]})).json()
    assert [s["id"] for s in state["stickers"]] == [got["id"]]
    assert (await client.patch(f"{URL}/profile", headers=c, json={"stickers": [got["id"]]})).json()["stickers"] == []
    assert (await client.get(f"{URL}/gifts", headers=a)).json()["sent"][0]["claimed"] is True


async def test_prank_needs_permission_and_ends(client):
    a, b = [await login(client, f"{n}@p.ru") for n in "ab"]
    await add("a@p.ru", coins(1000))
    codes = [(await _gift(client, a, "prank.mystery")).json()["code"] for _ in range(2)]
    redeem = lambda i: client.post(f"{URL}/gifts/redeem", headers=b, json={"code": codes[i]})  # noqa: E731
    assert "Разрешаю" in (await redeem(0)).json()["detail"]
    await client.patch(f"{URL}/profile", headers=b, json={"allow_pranks": True})
    got = (await redeem(0)).json()
    assert got["active"] and got["effect_id"] in C.MYSTERY_POOL
    assert (await page(client, b))["prank"]["id"] == got["id"] and (await page(client, a))["prank"] is None
    assert (await redeem(1)).status_code == 409                                # одна уже действует
    assert (await client.post(f"{URL}/gifts/{got['id']}/dismiss", headers=a)).status_code == 404
    assert (await client.post(f"{URL}/gifts/{got['id']}/dismiss", headers=b)).status_code == 204
    assert (await page(client, b))["prank"] is None
    assert (await redeem(1)).status_code == 429                                # от одного человека — раз в сутки
    async with db_session.AsyncSessionLocal() as db:                           # через сутки можно; запрет снимает сразу
        (await db.get(Gift, uuid.UUID(got["id"]))).claimed_at = datetime.now(timezone.utc) - timedelta(days=2)
        await db.commit()
    assert (await redeem(1)).json()["active"]
    off = (await client.patch(f"{URL}/profile", headers=b, json={"allow_pranks": False})).json()
    assert off["prank"] is None and off["profile"]["allow_pranks"] is False


async def test_deleting_the_account_removes_everything(client):
    h = await login(client, "z@x.ru")
    await add("z@x.ru", coins(100))
    await _gift(client, h, "sticker.cat")
    resp = await client.post("/api/v1/auth/delete-account", headers=h, json={"confirm": "УДАЛИТЬ", "password": "testpassword123"})
    assert resp.status_code in (200, 204)
    async with db_session.AsyncSessionLocal() as db:
        for model in (GameProfile, CoinEvent, Gift):
            assert (await db.scalars(select(model))).all() == []


async def test_control_group_sees_the_same_page(client):
    """Эксперимент: геймификация у групп одинаковая — ни одно поле не должно попасть под вычистку помощи."""
    from app.core.experiment import strip_help
    state = await page(client, await login(client, "k@x.ru"))
    cat = (await client.get(f"{URL}/catalogue", headers=await login(client, "k@x.ru"))).json()
    assert strip_help(state) == state and strip_help(cat) == cat


# --- Картинка аватара ------------------------------------------------------------------------------------------------


def picture(body=b"one", head=b"\xff\xd8\xff\xe0", mime="image/jpeg"):
    return f"data:{mime};base64," + base64.b64encode(head + body + b"\xff\xd9").decode()


async def test_avatar_is_kept_on_server_and_private(client):
    a, b = await login(client, "a@x.ru"), await login(client, "b@x.ru")
    url = f"{URL}/avatar"
    assert (await client.get(url)).status_code == 401
    assert (await client.put(url, json={"image": picture()})).status_code == 401
    assert (await client.get(url, headers=a)).status_code == 404
    assert (await page(client, a))["profile"]["avatar_version"] is None

    first = (await client.put(url, headers=a, json={"image": picture()})).json()["profile"]
    assert first["avatar"] == "photo" and first["avatar_version"]
    assert (await client.get(url, headers=a)).json()["image"] == picture()
    assert (await client.get(url, headers=b)).status_code == 404           # чужую не видно

    second = (await client.put(url, headers=a, json={"image": picture(b"two")})).json()["profile"]
    assert second["avatar_version"] != first["avatar_version"]
    assert (await client.get(url, headers=a)).json()["image"] == picture(b"two")

    gone = (await client.delete(url, headers=a)).json()["profile"]
    assert gone["avatar"] == "initials" and gone["avatar_version"] is None
    assert (await client.get(url, headers=a)).status_code == 404


async def test_avatar_accepts_only_small_jpeg(client):
    h = await login(client, "a@x.ru")
    for image in ("", "https://x.ru/a.jpg", picture(mime="image/svg+xml"), picture(head=b"<svg onload=1>"),
                  "data:image/jpeg;base64,не-base64", picture(b"0" * 100_001)):
        assert (await client.put(f"{URL}/avatar", headers=h, json={"image": image})).status_code == 422, image[:40]
    assert (await page(client, h))["profile"]["avatar_version"] is None


async def test_avatar_is_deleted_with_account(client):
    h = await login(client, "a@x.ru")
    await client.put(f"{URL}/avatar", headers=h, json={"image": picture()})
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.email == "a@x.ru"))
        await db.commit()
        assert (await db.scalars(select(Avatar))).all() == []


def test_avatar_goes_into_user_export():
    from app.api.v1.users_admin import USER_TABLES, _plain
    assert USER_TABLES["avatars"] is Avatar
    assert _plain(Avatar(user_id=uuid.uuid4(), image=b"abc"))["image"] == "YWJj"      # байты иначе сломали бы JSON
