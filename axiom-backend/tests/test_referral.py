"""«Позови друга» (app/api/v1/referral.py, app/referral_rewards.py, growth-features A4)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

import app.db.session as db_session
from app import referral_rewards
from app.core import ai_budget
from app.models.trainer import TaskAttempt, TrainerTask
from app.models.user import User

PASSWORD = "testpassword123"


async def login(client, email):
    await client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "grade": 9, "parental_consent": True})
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def answers(email, n):
    async with db_session.AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        task = await db.scalar(select(TrainerTask).limit(1))
        for _ in range(n):
            db.add(TaskAttempt(user_id=user.id, task_id=task.id, submitted_answer="1", is_correct=True))
        await db.commit()
        return user.id


async def test_invite_reward_after_ten_answers(client):
    alice = await login(client, "alice@school.ru")
    me = (await client.get("/api/v1/referral", headers=alice)).json()
    assert len(me["code"]) == 8 and me["invited"] == 0 and me["bonus_active"] == {"oge_grade": 0, "hint": 0}
    assert (await client.get("/api/v1/referral", headers=alice)).json()["code"] == me["code"]   # код постоянный

    assert (await client.post("/api/v1/referral/claim", headers=alice, json={"code": me["code"]})).json() == {"linked": False}  # себя нельзя
    bob = await login(client, "bob@school.ru")
    assert (await client.post("/api/v1/referral/claim", headers=bob, json={"code": "NOPE1234"})).status_code == 404
    assert (await client.post("/api/v1/referral/claim", headers=bob, json={"code": me["code"].lower()})).json() == {"linked": True}
    assert (await client.post("/api/v1/referral/claim", headers=bob, json={"code": me["code"]})).json() == {"linked": False}  # один раз

    bob_id = await answers("bob@school.ru", 9)
    assert await referral_rewards.run_referral_rewards() == 0          # 9 ответов — рано
    await answers("bob@school.ru", 1)
    assert await referral_rewards.run_referral_rewards() == 1
    assert await referral_rewards.run_referral_rewards() == 0          # награда один раз

    me = (await client.get("/api/v1/referral", headers=alice)).json()
    assert me["invited"] == 1 and me["rewarded"] == 1 and me["bonus_active"] == {"oge_grade": 5, "hint": 10}
    assert await ai_budget.limit_for("hint", bob_id) == ai_budget.user_limit("hint") + 10


async def test_old_accounts_cannot_be_claimed(client):
    alice = await login(client, "alice@school.ru")
    code = (await client.get("/api/v1/referral", headers=alice)).json()["code"]
    carol = await login(client, "carol@school.ru")
    async with db_session.AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == "carol@school.ru").values(
            created_at=datetime.now(timezone.utc) - timedelta(days=30)))
        await db.commit()
    assert (await client.post("/api/v1/referral/claim", headers=carol, json={"code": code})).json() == {"linked": False}
