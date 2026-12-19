"""«Моя страница»: коины, серия с заморозками, задания дня, достижения, магазин оформления, стикеры и пакости.

Перенос интерфейса Валентины (docs/product/my-page.md). У неё всё жило в браузере, у нас — на сервере: страница одна на
телефоне и компьютере, а коины нельзя нарисовать себе в консоли. Роуты ответов ничего о коинах не знают: sync()
пересчитывает награды из истории, а уникальный ключ награды не даёт начислить её дважды.
"""
import base64
import binascii
import re
import secrets
import uuid
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.progress import xp_total
from app.core import game as rules
from app.core import game_catalog as C
from app.core.progress import level_for_xp, resolve_timezone
from app.core.rate_limit import rate_limit_by_key
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.game import Avatar, CoinEvent, GameProfile, Gift
from app.models.practice import PracticeAttempt
from app.models.session import LearningSession
from app.models.trainer import OgeSubmission, TaskAttempt, TrainerTask
from app.models.user import User

router = APIRouter(prefix="/game", tags=["game"])
CALENDAR_DAYS = 84
LOG_SIZE = 40
PRANK_TIME = timedelta(hours=1)
GIFTS_PER_DAY = 30
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"     # без похожих O/0, I/1/L: код диктуют и переписывают
AVATAR_MAX_BYTES = 100_000          # браузер присылает квадрат 320×320: 15–40 КБ
AVATAR_PREFIX = "data:image/jpeg;base64,"
FINISHED_OUTCOMES = ("passed", "review_ok")


def bad(code: int, text: str) -> HTTPException:
    return HTTPException(status_code=code, detail=text)


# --- Пересчёт ------------------------------------------------------------------------------------------------------


async def load_history(db: AsyncSession, user: User) -> rules.History:
    answers: list[rules.Answer] = []
    rows = await db.execute(
        select(TaskAttempt.created_at, TaskAttempt.task_id, TaskAttempt.is_correct, TrainerTask.source,
               TrainerTask.difficulty, TrainerTask.oge_number)
        .join(TrainerTask, TrainerTask.id == TaskAttempt.task_id)
        .where(TaskAttempt.user_id == user.id, TaskAttempt.session_block.is_distinct_from("placement")))
    for at, task_id, ok, source, difficulty, number in rows:
        if number and number >= 20 and source == "oge":
            continue                  # вторая часть — по баллам проверки, ниже
        answers.append(rules.Answer(at=at, key=str(task_id), correct=ok, difficulty=difficulty, number=number,
                                    kind="oge" if source == "oge" else "skill" if source == "skills" else "other"))
    for a in await db.scalars(select(PracticeAttempt).where(
            PracticeAttempt.user_id == user.id, PracticeAttempt.assessment != "skipped")):
        answers.append(rules.Answer(at=a.created_at, key=f"practice:{a.task_id}", kind="skill", number=a.number,
                                    correct=a.assessment == "correct", partial=a.assessment == "partial",
                                    assisted=a.assisted, difficulty=a.difficulty))
    rows = await db.execute(
        select(OgeSubmission.created_at, OgeSubmission.task_id, OgeSubmission.score, TrainerTask.oge_number)
        .join(TrainerTask, TrainerTask.id == OgeSubmission.task_id)
        .where(OgeSubmission.user_id == user.id, OgeSubmission.score.is_not(None)))
    answers += [rules.Answer(at=at, key=f"part2:{task_id}", kind="oge", correct=score > 0, number=number, score=score)
                for at, task_id, score, number in rows]

    finished = []
    rows = await db.execute(
        select(LearningSession.id, LearningSession.mode, LearningSession.finished_at, LearningSession.plan["topic"].astext,
               LearningSession.plan["outcome"].astext)
        .where(LearningSession.user_id == user.id, LearningSession.status == "completed",
               LearningSession.finished_at.is_not(None),
               LearningSession.mode.in_(("lesson", "review", "daily", "placement", "topic_lesson"))))
    for id_, mode, at, topic, outcome in rows:
        if mode in ("daily", "placement") or outcome in FINISHED_OUTCOMES:
            finished.append(rules.Finished(at=at, id=str(id_), mode=mode, topic=topic or ""))
    return rules.replay(answers, finished, resolve_timezone(user.timezone))


async def lock_profile(db: AsyncSession, user: User) -> GameProfile:
    """Строка профиля под блокировкой: пересчёт, покупки и подарки одного ученика идут по очереди."""
    await db.execute(insert(GameProfile).values(user_id=user.id, look={}, settings={}, showcase=[], stickers=[],
                                                frozen_days=[]).on_conflict_do_nothing())
    return (await db.scalars(select(GameProfile).where(GameProfile.user_id == user.id).with_for_update()
                             .execution_options(populate_existing=True))).one()


async def balance(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(await db.scalar(select(func.coalesce(func.sum(CoinEvent.amount), 0)).where(CoinEvent.user_id == user_id)))


async def state(db: AsyncSession, user: User) -> dict:
    """Пересчитать награды и собрать всё, что показывает «Моя страница». Вызывающий делает commit."""
    now = datetime.now(timezone.utc)
    tz = resolve_timezone(user.timezone)
    today = now.astimezone(tz).date()
    p = await lock_profile(db, user)
    first_time = p.last_level == 0
    h = await load_history(db, user)
    events = {e.ref: e for e in await db.scalars(select(CoinEvent).where(CoinEvent.user_id == user.id))}
    notices: list[dict] = []

    def grant(awards: list[rules.Award]) -> None:
        for a in awards:
            if a.ref not in events:
                events[a.ref] = e = CoinEvent(id=uuid.uuid4(), user_id=user.id, ref=a.ref, amount=a.amount,
                                              label=a.label[:160], created_at=a.at)
                db.add(e)
                notices.append({"type": a.kind, "coins": a.amount, "label": a.label})

    grant(h.awards)
    day = h.days.get(today, rules.Day())
    grant(rules.quest_awards(today, day, now))

    active = h.active_days()
    frozen = {date.fromisoformat(d) for d in p.frozen_days}
    closed = rules.spend_freezes(active, frozen, p.freezes, today)
    if closed:
        p.freezes -= len(closed)
        frozen |= set(closed)
        p.frozen_days = sorted(d.isoformat() for d in frozen)
        notices.append({"type": "freeze", "coins": 0, "label": "Заморозка сохранила серию" if len(closed) == 1
                        else f"Заморозки сохранили серию: пропущено дней — {len(closed)}"})

    xp = level_for_xp(await xp_total(db, user.id))
    best = rules.best_streak(active, frozen)

    def metric(name: str) -> int:
        return {
            "best_streak": best, "level": xp.level, "profile": int(bool(p.nickname and p.motto)),
            "numbers_part1": sum(n <= 19 for n in h.numbers), "numbers_total": len(h.numbers),
            "quest_days": sum(r.startswith("quest:") and r.endswith(":all") for r in events),
            "purchases": sum(r.startswith(("buy:", "gift:")) for r in events),
        }[name] if name not in ("correct", "hard", "part2", "lessons", "reviews", "placement", "best_clean") else getattr(h, name)

    grant([rules.Award(f"ach:{a.id}", a.coins, f"Достижение «{a.title}»", now, "achievement")
           for a in C.ACHIEVEMENTS if metric(a.metric) >= a.target])
    if first_time:                    # первый заход: одна строка вместо сотни уведомлений о прошлых задачах
        total = sum(e.amount for e in events.values())
        notices = [{"type": "info", "coins": total, "label": "Начислили коины за всё, что уже решено"}] if total else []
    elif xp.level > p.last_level:
        notices.append({"type": "level", "coins": 0, "label": f"Новый уровень {xp.level} — {C.level_title(xp.level)}"})
    p.last_level = xp.level

    unlocked = {r[4:]: e.created_at for r, e in events.items() if r.startswith("ach:")}
    owned = [i.id for i in C.ITEMS.values() if is_owned(i, events)]
    coins_by_day: dict[str, int] = {}
    for e in events.values():
        if e.amount > 0:
            key = e.created_at.astimezone(tz).date().isoformat()
            coins_by_day[key] = coins_by_day.get(key, 0) + e.amount
    since = today - timedelta(days=CALENDAR_DAYS + 7)
    earned = sum(e.amount for e in events.values() if e.amount > 0)
    total = sum(e.amount for e in events.values())
    quests = rules.quests_for(today)
    await db.flush()
    avatar_at = await db.scalar(select(Avatar.updated_at).where(Avatar.user_id == user.id))
    return {
        "today": today.isoformat(),
        "profile": {**profile_out(p, owned, unlocked, C.level_title(xp.level)),
                    "avatar_version": avatar_at.isoformat() if avatar_at else None},
        "goal": user.target_grade,
        "coins": total, "earned": earned, "spent": earned - total,
        "level": {"level": xp.level, "title": C.level_title(xp.level), "into": xp.xp_into_level, "next": xp.xp_for_next_level},
        "streak": {"current": rules.current_streak(active, frozen, today), "best": best, "today_active": today in active,
                   "freezes": p.freezes, "freeze_limit": C.FREEZE_LIMIT, "freeze_price": C.FREEZE_PRICE},
        "today_stats": {"correct": day.correct, "lessons": day.lessons, "minutes": day.minutes,
                        "coins": coins_by_day.get(today.isoformat(), 0)},
        "quests": [{"id": q, "title": d.title, "text": d.text, "coins": d.coins, "target": d.target, "href": d.href,
                    "value": min(d.target, getattr(day, d.metric)), "done": f"quest:{today}:{q}" in events}
                   for q, d in ((q, C.QUESTS[q]) for q in quests)],
        "quests_bonus": {"coins": C.QUESTS_BONUS, "done": f"quest:{today}:all" in events},
        "totals": {"correct": h.correct, "lessons": h.lessons, "numbers": sorted(h.numbers)},
        "achievements": [{"id": a.id, "title": a.title, "text": a.text, "icon": a.icon, "coins": a.coins, "target": a.target,
                          "value": min(a.target, metric(a.metric)),
                          "unlocked_at": unlocked[a.id].isoformat() if a.id in unlocked else None} for a in C.ACHIEVEMENTS],
        "owned": owned,
        "days": {d: c for d, c in sorted(coins_by_day.items()) if d >= since.isoformat()},
        "active_days": sorted(d.isoformat() for d in active if d >= since),
        "frozen_days": sorted(d.isoformat() for d in frozen if d >= since),
        "log": [{"label": e.label, "coins": e.amount, "at": e.created_at.isoformat()}
                for e in sorted(events.values(), key=lambda e: e.created_at, reverse=True) if e.amount][:LOG_SIZE],
        **await gifts_on_page(db, user, p, now),
        "notices": notices,
    }


def is_owned(item: C.Item, refs) -> bool:
    if item.achievement:
        return f"ach:{item.achievement}" in refs
    return item.price == 0 or f"buy:{item.id}" in refs


def profile_out(p: GameProfile, owned: list[str], unlocked: dict, level_title: str) -> dict:
    s = p.settings or {}
    look = {slot: p.look.get(slot) if p.look.get(slot) in owned else default for slot, default in C.DEFAULT_LOOK.items()}
    return {"nickname": p.nickname, "motto": p.motto, "look": look,
            "title_text": level_title if look["title"] == "title.level" else C.ITEMS[look["title"]].title,
            "avatar": s.get("avatar", "initials"),
            "wall_dim": s.get("wall_dim", 0), "wall_blur": s.get("wall_blur", 0),
            "widgets": s.get("widgets", C.DEFAULT_WIDGETS), "showcase": [a for a in p.showcase if a in unlocked],
            "allow_pranks": p.allow_pranks}


# --- Роуты: страница, оформление, магазин ---------------------------------------------------------------------------


@router.get("")
async def my_page(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    out = await state(db, user)
    await db.commit()
    return out


@router.get("/catalogue")
async def catalogue(_: User = Depends(get_current_user)):
    return {"slots": [{"id": slot, "title": title, "items": [asdict(i) for i in items]} for slot, (title, items) in C.SLOTS.items()],
            "gifts": [asdict(g) for g in C.GIFTS.values()],
            "rules": [{"what": what, "coins": coins} for what, coins in C.RULES]}


# Ник виден друзьям, которым ученик дарит стикеры: без мата, ссылок и телефонов. Не модерация, а защита от очевидного.
_BAD_WORDS = re.compile(r"\b(?:на|по|о)?ху[йяеёию]|пизд|\b(?:за|на|вы|по|до|у|от|разъ|подъ|съ)?[её]б[аеиуол]|\bбля(?:[дт]|\b)"
                        r"|муда[кч]|пид[оа]р|гандон|шлюх|fuck|bitch|nigg", re.I)
_CONTACTS = re.compile(r"https?:|www\.|@|t\.me|\.(ru|com|net|org)\b|(?:\d[\s()+-]*){7,}", re.I)


def clean_text(text: str, name: str) -> str:
    text = " ".join(re.sub(r"[\x00-\x1f\x7f<>\u200b-\u200f\u202a-\u202e]", " ", text).split())
    if _BAD_WORDS.search(text):
        raise bad(422, f"{name}: давай без грубых слов")
    if _CONTACTS.search(text):
        raise bad(422, f"{name}: не указывай ссылки, почту и телефон — это личные данные")
    return text


class ProfileIn(BaseModel):
    nickname: str | None = Field(default=None, max_length=24)
    motto: str | None = Field(default=None, max_length=80)
    look: dict[str, str] | None = None
    avatar: str | None = Field(default=None, pattern="^(initials|photo)$")
    wall_dim: int | None = Field(default=None, ge=0, le=85)
    wall_blur: int | None = Field(default=None, ge=0, le=24)
    widgets: list[str] | None = Field(default=None, max_length=12)
    showcase: list[str] | None = Field(default=None, max_length=3)
    stickers: list[uuid.UUID] | None = Field(default=None, max_length=3)
    allow_pranks: bool | None = None


@router.patch("/profile", dependencies=[Depends(user_write_limit)])
async def update_profile(payload: ProfileIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await lock_profile(db, user)
    refs = set(await db.scalars(select(CoinEvent.ref).where(CoinEvent.user_id == user.id)))
    if payload.nickname is not None:
        p.nickname = clean_text(payload.nickname, "Ник")
    if payload.motto is not None:
        p.motto = clean_text(payload.motto, "Девиз")
    if payload.look:
        for slot, item_id in payload.look.items():
            item = next((i for i in C.SLOTS[slot][1] if i.id == item_id), None) if slot in C.SLOTS else None
            if item is None:
                raise bad(422, "Такого оформления нет")
            if not is_owned(item, refs):
                raise bad(409, "Сначала открой это оформление")
        p.look = {**p.look, **payload.look}
    changed = {k: getattr(payload, k) for k in ("avatar", "wall_dim", "wall_blur") if getattr(payload, k) is not None}
    if payload.widgets is not None:
        changed["widgets"] = [w for w in C.WIDGETS if w in payload.widgets]
    if changed:
        p.settings = {**p.settings, **changed}
    if payload.showcase is not None:
        p.showcase = [a for a in dict.fromkeys(payload.showcase) if f"ach:{a}" in refs]
    if payload.stickers is not None:
        mine = set(await db.scalars(select(Gift.id).where(Gift.recipient_id == user.id, Gift.effect_id.is_(None))))
        p.stickers = [str(g) for g in dict.fromkeys(payload.stickers) if g in mine]
    if payload.allow_pranks is not None:
        p.allow_pranks = payload.allow_pranks
        if not p.allow_pranks:        # запретил — активная снимается сразу
            for g in await db.scalars(select(Gift).where(Gift.recipient_id == user.id, Gift.effect_id.is_not(None),
                                                         Gift.dismissed.is_(False))):
                g.dismissed = True
    await db.flush()
    out = await state(db, user)
    await db.commit()
    return out


class AvatarIn(BaseModel):
    image: str = Field(max_length=len(AVATAR_PREFIX) + AVATAR_MAX_BYTES * 4 // 3 + 4)


def read_jpeg(data_url: str) -> bytes:
    """Принимаем только то, что делает наш редактор: JPEG небольшого размера. SVG и HTML под видом картинки не пройдут."""
    try:
        raw = base64.b64decode(data_url.removeprefix(AVATAR_PREFIX), validate=True) if data_url.startswith(AVATAR_PREFIX) else b""
    except (binascii.Error, ValueError):
        raw = b""
    if not (raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9")):
        raise bad(422, "Не получилось прочитать картинку. Попробуй JPG или PNG.")
    return raw


# Картинку видит только сам ученик: адреса с чужим id нет. Понадобится показывать другим — сначала решить, кто её проверяет.
@router.get("/avatar")
async def get_avatar(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    image = await db.scalar(select(Avatar.image).where(Avatar.user_id == user.id))
    if image is None:
        raise bad(404, "Картинки нет")
    return {"image": AVATAR_PREFIX + base64.b64encode(image).decode()}


@router.put("/avatar")
async def put_avatar(payload: AvatarIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await rate_limit_by_key("avatar", str(user.id), max_requests=30, window_seconds=3600)
    image = read_jpeg(payload.image)
    p = await lock_profile(db, user)
    now = datetime.now(timezone.utc)
    await db.execute(insert(Avatar).values(user_id=user.id, image=image, updated_at=now)
                     .on_conflict_do_update(index_elements=[Avatar.user_id], set_={"image": image, "updated_at": now}))
    p.settings = {**p.settings, "avatar": "photo"}
    await db.flush()
    out = await state(db, user)
    await db.commit()
    return out


@router.delete("/avatar", dependencies=[Depends(user_write_limit)])
async def delete_avatar(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await lock_profile(db, user)
    await db.execute(delete(Avatar).where(Avatar.user_id == user.id))
    p.settings = {**p.settings, "avatar": "initials"}
    await db.flush()
    out = await state(db, user)
    await db.commit()
    return out


class BuyIn(BaseModel):
    item_id: str = Field(max_length=40)


async def spend(db: AsyncSession, user: User, price: int, ref: str, label: str) -> None:
    """Списать коины. Профиль уже под блокировкой — две покупки одновременно баланс не превысят."""
    left = await balance(db, user.id) - price
    if left < 0:
        raise bad(409, f"Не хватает коинов: нужно ещё {-left}")
    db.add(CoinEvent(id=uuid.uuid4(), user_id=user.id, ref=ref, amount=-price, label=label, created_at=datetime.now(timezone.utc)))


@router.post("/buy", dependencies=[Depends(user_write_limit)])
async def buy(payload: BuyIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await lock_profile(db, user)
    if payload.item_id == C.FREEZE_ID:
        if p.freezes >= C.FREEZE_LIMIT:
            raise bad(409, f"Можно хранить не больше {C.FREEZE_LIMIT} заморозок")
        await spend(db, user, C.FREEZE_PRICE, f"buy:freeze:{uuid.uuid4()}", "Куплено: заморозка серии")
        p.freezes += 1
    else:
        item = C.ITEMS.get(payload.item_id)
        if item is None:
            raise bad(404, "Такого предмета нет")
        if is_owned(item, set(await db.scalars(select(CoinEvent.ref).where(CoinEvent.user_id == user.id)))):
            raise bad(409, "Это у тебя уже есть")
        if item.achievement:
            title = next(a.title for a in C.ACHIEVEMENTS if a.id == item.achievement)
            raise bad(409, f"Откроется за достижение «{title}»")
        if level_for_xp(await xp_total(db, user.id)).level < item.level:
            raise bad(409, f"Откроется на уровне {item.level}")
        await spend(db, user, item.price, f"buy:{item.id}", f"Куплено: {item.title}")
    await db.flush()
    out = await state(db, user)
    await db.commit()
    return out


# --- Стикеры и пакости ----------------------------------------------------------------------------------------------


def _active(g: Gift, now: datetime) -> bool:
    return g.effect_id is not None and not g.dismissed and now < g.claimed_at + PRANK_TIME


async def _names(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    rows = await db.execute(select(GameProfile.user_id, GameProfile.nickname).where(GameProfile.user_id.in_(ids)))
    return {i: n for i, n in rows if n}


def received_out(g: Gift, names: dict, now: datetime) -> dict:
    return {"id": str(g.id), "item": asdict(C.GIFTS[g.item_id]), "from": names.get(g.user_id, "Друг"),
            "claimed_at": g.claimed_at.isoformat(), "effect_id": g.effect_id, "active": _active(g, now),
            "expires_at": (g.claimed_at + PRANK_TIME).isoformat() if g.effect_id else None}


async def gifts_on_page(db: AsyncSession, user: User, p: GameProfile, now: datetime) -> dict:
    """То, что видно на самой странице: закреплённые стикеры и пакость, которая сейчас действует."""
    pinned = [uuid.UUID(s) for s in p.stickers]
    rows = list(await db.scalars(select(Gift).where(Gift.recipient_id == user.id, Gift.id.in_(pinned)
                                                    | (Gift.effect_id.is_not(None) & (Gift.claimed_at > now - PRANK_TIME)))))
    names = await _names(db, {g.user_id for g in rows})
    by_id = {g.id: g for g in rows}
    prank = next((g for g in rows if _active(g, now)), None)
    return {"stickers": [received_out(by_id[i], names, now) for i in pinned if i in by_id],
            "prank": received_out(prank, names, now) if prank else None}


@router.get("/gifts")
async def my_gifts(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    received = list(await db.scalars(select(Gift).where(Gift.recipient_id == user.id).order_by(Gift.claimed_at.desc()).limit(200)))
    sent = list(await db.scalars(select(Gift).where(Gift.user_id == user.id).order_by(Gift.created_at.desc()).limit(200)))
    names = await _names(db, {g.user_id for g in received})
    return {"received": [received_out(g, names, now) for g in received], "sent": [sent_out(g) for g in sent]}


def sent_out(g: Gift) -> dict:
    return {"id": str(g.id), "item": asdict(C.GIFTS[g.item_id]), "code": f"{g.code[:4]}-{g.code[4:]}",
            "claimed": g.recipient_id is not None, "created_at": g.created_at.isoformat()}


class GiftIn(BuyIn):
    request_id: uuid.UUID


@router.post("/gifts", dependencies=[Depends(user_write_limit)])
async def buy_gift(payload: GiftIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    item = C.GIFTS.get(payload.item_id)
    if item is None:
        raise bad(404, "Такого подарка нет")
    await lock_profile(db, user)
    gift = await db.scalar(select(Gift).where(Gift.user_id == user.id, Gift.request_id == payload.request_id))
    if gift is None:
        now = datetime.now(timezone.utc)
        if await db.scalar(select(func.count()).select_from(Gift).where(
                Gift.user_id == user.id, Gift.created_at > now - timedelta(days=1))) >= GIFTS_PER_DAY:
            raise bad(429, f"На сегодня достаточно: не больше {GIFTS_PER_DAY} подарков в день")
        gift = Gift(id=uuid.uuid4(), user_id=user.id, request_id=payload.request_id, item_id=item.id, created_at=now,
                    code="".join(secrets.choice(CODE_ALPHABET) for _ in range(8)), dismissed=False)
        db.add(gift)
        await spend(db, user, item.price, f"gift:{gift.id}", f"Подарок: {item.title}")
        await db.commit()
    elif gift.item_id != item.id:
        raise bad(409, "Этот запрос уже использован")
    return sent_out(gift)


class RedeemIn(BaseModel):
    code: str = Field(min_length=8, max_length=20)


@router.post("/gifts/redeem", dependencies=[Depends(user_write_limit)])
async def redeem(payload: RedeemIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await rate_limit_by_key("gift-redeem", str(user.id), max_requests=20, window_seconds=600)   # перебор кодов
    p = await lock_profile(db, user)
    now = datetime.now(timezone.utc)
    code = re.sub(r"[\s-]", "", payload.code).upper()
    gift = await db.scalar(select(Gift).where(Gift.code == code).with_for_update())
    if gift is None:
        raise bad(404, "Код не найден. Проверь, что он введён целиком")
    if gift.user_id == user.id:
        raise bad(409, "Этот подарок для друга: свой код принять нельзя")
    if gift.recipient_id not in (None, user.id):
        raise bad(409, "Этот код уже использован")
    if gift.recipient_id is None:
        if C.GIFTS[gift.item_id].kind == "prank":
            if not p.allow_pranks:
                raise bad(409, "Это пакость. Чтобы принять её, включи «Разрешаю пакости»")
            recent = list(await db.scalars(select(Gift).where(Gift.recipient_id == user.id, Gift.effect_id.is_not(None),
                                                              Gift.claimed_at > now - timedelta(days=1))))
            if any(_active(g, now) for g in recent):
                raise bad(409, "У тебя уже действует пакость. Сними её или дождись окончания")
            if any(g.user_id == gift.user_id for g in recent):
                raise bad(429, "От одного человека — не больше одной пакости в сутки")
            gift.effect_id = secrets.choice(C.MYSTERY_POOL) if gift.item_id == C.MYSTERY else gift.item_id
        gift.recipient_id, gift.claimed_at = user.id, now
        await db.commit()
    return received_out(gift, await _names(db, {gift.user_id}), now)


@router.post("/gifts/{gift_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(user_write_limit)])
async def dismiss(gift_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    gift = await db.scalar(select(Gift).where(Gift.id == gift_id, Gift.recipient_id == user.id))
    if gift is None:
        raise bad(404, "Подарок не найден")
    gift.dismissed = True
    await db.commit()
