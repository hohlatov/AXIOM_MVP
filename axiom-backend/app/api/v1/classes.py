"""
«Кабинет учителя» (функция В): классы, вступление по коду, тепловая карта класса по номерам ОГЭ, задания классу.

Права (без отдельной роли):
  - класс видит и меняет только его владелец; для всех остальных его нет (404, а не 403 — не подтверждаем, что он есть);
  - в класс попадают только по коду, который ученик вводит сам, — это его согласие показывать учителю сводку;
  - учитель видит только сводки по ученикам класса: имя, которое ученик выбрал сам, долю верных по номерам ОГЭ
    за 30 дней, прогноз, последнюю активность, серию пятиминуток, результат заданий. Ни почты, ни отдельных ответов,
    ни ошибок, ни переписки с ассистентом;
  - ученик в любой момент выходит из класса, учитель может удалить ученика; всё каскадно удаляется с аккаунтами.

Классный челлендж (growth-features R7): общая цель — N верно решённых заданий за срок (по умолчанию неделя). Считаем
верные ответы нынешних участников класса за срок челленджа. Без рейтинга: учитель и ученики видят общий счёт,
ученик — ещё и свой вклад; списка «кто сколько» нет нигде.
"""
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.api.v1.daily import local_today, streak as daily_streak
from app.api.v1.forecast import build as build_forecast, load_results, oge_subtopics_total
from app.api.v1.oge import MODE as VARIANT_MODE, _variant_out
from app.core.rate_limit import rate_limit_by_key
from app.core.write_limit import user_write_limit
from app.db.session import get_db
from app.models.classroom import ClassAssignment, ClassChallenge, ClassMember, Classroom
from app.models.session import LearningSession
from app.models.trainer import TaskAttempt
from app.models.user import User

router = APIRouter(prefix="/classes", tags=["classes"])

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # без похожих 0/O и 1/I
CODE_LEN = 8
MAX_CLASSES = 10
MAX_MEMBERS = 60
WINDOW = timedelta(days=30)
CHALLENGE_SHOWN_AFTER = timedelta(days=7)     # закончившийся челлендж ещё неделю виден с итогом


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class JoinIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)
    display_name: str = Field(min_length=1, max_length=40)


class AssignmentIn(BaseModel):
    title: str = Field(default="Вариант ОГЭ", min_length=1, max_length=120)
    due_date: date | None = None


class ChallengeIn(BaseModel):
    goal: int = Field(ge=10, le=5000)
    days: int = Field(default=7, ge=3, le=14)


class ChallengeOut(BaseModel):
    id: uuid.UUID
    goal: int
    done: int                          # верных ответов класса за срок
    starts_at: datetime
    ends_at: datetime
    active: bool
    mine: int | None = None            # вклад этого ученика (только ему самому)


class StudentChallenge(ChallengeOut):
    class_name: str


class ClassBrief(BaseModel):
    id: uuid.UUID
    name: str
    code: str | None = None            # только владельцу
    members: int = 0


class AssignmentOut(BaseModel):
    id: uuid.UUID
    title: str
    due_date: date | None
    created_at: datetime


class StudentAssignment(AssignmentOut):
    class_name: str
    points: int | None                 # лучший результат варианта, начатого после выдачи; None — ещё не решал
    max_points: int | None


class MineOut(BaseModel):
    owned: list[ClassBrief]
    joined: list[ClassBrief]
    assignments: list[StudentAssignment]
    challenges: list[StudentChallenge] = []


class StudentRow(BaseModel):
    user_id: uuid.UUID
    name: str
    numbers: dict[str, float | None]   # номер ОГЭ → доля верных за 30 дней (None — не решал)
    forecast: int | None
    readiness: int
    last_active: datetime | None
    streak: int
    assignments: dict[str, int | None]  # id задания → баллы


class ClassDetail(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    students: list[StudentRow]
    average: dict[str, float | None]   # по классу
    assignments: list[AssignmentOut]
    challenge: ChallengeOut | None = None


async def _owned(db: AsyncSession, user: User, class_id: uuid.UUID) -> Classroom:
    c = await db.get(Classroom, class_id)
    if not c or c.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Класс не найден")
    return c


async def _variant_points(db: AsyncSession, user_id: uuid.UUID, since: datetime) -> tuple[int, int] | None:
    """Лучший вариант ОГЭ ученика, начатый после выдачи задания: (баллы, максимум)."""
    sessions = (await db.scalars(select(LearningSession).where(
        LearningSession.user_id == user_id, LearningSession.mode == VARIANT_MODE, LearningSession.started_at >= since))).all()
    best = None
    for s in sessions:
        v = await _variant_out(db, s)
        if best is None or v.points > best[0]:
            best = (v.points, v.max_points)
    return best


async def current_challenge(db: AsyncSession, class_id: uuid.UUID, now: datetime) -> ClassChallenge | None:
    """Последний челлендж класса — пока идёт и ещё неделю после (с итогом)."""
    ch = await db.scalar(select(ClassChallenge).where(ClassChallenge.class_id == class_id)
                         .order_by(ClassChallenge.created_at.desc()).limit(1))
    return ch if ch and ch.ends_at + CHALLENGE_SHOWN_AFTER > now else None


async def challenge_out(db: AsyncSession, ch: ClassChallenge, now: datetime, me: uuid.UUID | None = None) -> ChallengeOut:
    until = min(ch.ends_at, now)
    rows = dict((await db.execute(
        select(TaskAttempt.user_id, func.count())
        .join(ClassMember, (ClassMember.user_id == TaskAttempt.user_id) & (ClassMember.class_id == ch.class_id))
        .where(TaskAttempt.is_correct.is_(True), TaskAttempt.created_at >= ch.starts_at, TaskAttempt.created_at < until)
        .group_by(TaskAttempt.user_id))).all())
    return ChallengeOut(id=ch.id, goal=ch.goal, done=sum(rows.values()), starts_at=ch.starts_at, ends_at=ch.ends_at,
                        active=ch.ends_at > now, mine=rows.get(me, 0) if me else None)


@router.post("", response_model=ClassBrief, dependencies=[Depends(user_write_limit)])
async def create_class(payload: ClassIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    count = await db.scalar(select(func.count()).select_from(Classroom).where(Classroom.owner_id == user.id))
    if count >= MAX_CLASSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Не больше {MAX_CLASSES} классов")
    c = Classroom(owner_id=user.id, name=payload.name.strip(), code=new_code())
    db.add(c)
    await db.commit()
    return ClassBrief(id=c.id, name=c.name, code=c.code, members=0)


@router.get("", response_model=MineOut)
async def my_classes(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    counts = dict((await db.execute(select(ClassMember.class_id, func.count()).group_by(ClassMember.class_id))).all())
    owned = (await db.scalars(select(Classroom).where(Classroom.owner_id == user.id).order_by(Classroom.created_at))).all()
    joined = (await db.execute(select(Classroom).join(ClassMember, ClassMember.class_id == Classroom.id)
                               .where(ClassMember.user_id == user.id))).scalars().all()
    assignments: list[StudentAssignment] = []
    for c in joined:
        for a in (await db.scalars(select(ClassAssignment).where(ClassAssignment.class_id == c.id)
                                   .order_by(ClassAssignment.created_at.desc()))).all():
            best = await _variant_points(db, user.id, a.created_at)
            assignments.append(StudentAssignment(id=a.id, title=a.title, due_date=a.due_date, created_at=a.created_at,
                                                 class_name=c.name, points=best[0] if best else None,
                                                 max_points=best[1] if best else None))
    now = datetime.now(timezone.utc)
    challenges: list[StudentChallenge] = []
    for c in joined:
        if ch := await current_challenge(db, c.id, now):
            challenges.append(StudentChallenge(class_name=c.name, **(await challenge_out(db, ch, now, user.id)).model_dump()))
    return MineOut(
        owned=[ClassBrief(id=c.id, name=c.name, code=c.code, members=counts.get(c.id, 0)) for c in owned],
        joined=[ClassBrief(id=c.id, name=c.name) for c in joined],
        assignments=assignments, challenges=challenges,
    )


@router.post("/join", response_model=ClassBrief, dependencies=[Depends(user_write_limit)])
async def join(payload: JoinIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    # Код класса не подбирается перебором: 32^8 вариантов и не больше 20 попыток в час на ученика
    await rate_limit_by_key("class-join", str(user.id), max_requests=20, window_seconds=3600)
    c = await db.scalar(select(Classroom).where(Classroom.code == payload.code.strip().upper()))
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Класса с таким кодом нет — проверь код у учителя")
    if c.owner_id == user.id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Это твой класс")
    members = await db.scalar(select(func.count()).select_from(ClassMember).where(ClassMember.class_id == c.id))
    if members >= MAX_MEMBERS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="В классе уже максимум учеников")
    db.add(ClassMember(class_id=c.id, user_id=user.id, display_name=payload.display_name.strip()))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ты уже в этом классе")
    return ClassBrief(id=c.id, name=c.name)


@router.delete("/{class_id}/membership", status_code=204, dependencies=[Depends(user_write_limit)])
async def leave(class_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    m = await db.get(ClassMember, (class_id, user.id))
    if not m:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ты не в этом классе")
    await db.delete(m)
    await db.commit()
    return Response(status_code=204)


@router.get("/{class_id}", response_model=ClassDetail)
async def class_detail(class_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await build_detail(db, await _owned(db, user, class_id))


async def build_detail(db: AsyncSession, c: Classroom) -> ClassDetail:
    """Сводка класса — для кабинета учителя и его еженедельного письма (app/teacher_report.py)."""
    members = (await db.execute(select(ClassMember, User).join(User, User.id == ClassMember.user_id)
                                .where(ClassMember.class_id == c.id).order_by(ClassMember.display_name))).all()
    assignments = (await db.scalars(select(ClassAssignment).where(ClassAssignment.class_id == c.id)
                                    .order_by(ClassAssignment.created_at.desc()))).all()
    now = datetime.now(timezone.utc)
    total_subs = oge_subtopics_total()
    rows: list[StudentRow] = []
    for m, student in members:
        results = await load_results(db, student.id)
        recent = [r for r in results if r.at >= now - WINDOW]
        numbers: dict[str, float | None] = {}
        for n in range(1, 26):
            rs = [r for r in recent if r.number == n]
            numbers[str(n)] = round(sum(r.score for r in rs) / sum(r.max_score for r in rs), 2) if rs else None
        fc = build_forecast(results, total_subs, now)
        last = await db.scalar(select(func.max(TaskAttempt.created_at)).where(TaskAttempt.user_id == student.id))
        done = {}
        for a in assignments:
            best = await _variant_points(db, student.id, a.created_at)
            done[str(a.id)] = best[0] if best else None
        rows.append(StudentRow(user_id=student.id, name=m.display_name, numbers=numbers, forecast=fc.forecast,
                               readiness=fc.readiness, last_active=last,
                               streak=await daily_streak(db, student, local_today(student)), assignments=done))
    average = {}
    for n in range(1, 26):
        vals = [r.numbers[str(n)] for r in rows if r.numbers[str(n)] is not None]
        average[str(n)] = round(sum(vals) / len(vals), 2) if vals else None
    ch = await current_challenge(db, c.id, now)
    return ClassDetail(id=c.id, name=c.name, code=c.code, students=rows, average=average,
                       assignments=[AssignmentOut(id=a.id, title=a.title, due_date=a.due_date, created_at=a.created_at)
                                    for a in assignments],
                       challenge=await challenge_out(db, ch, now) if ch else None)


@router.post("/{class_id}/challenge", response_model=ChallengeOut, dependencies=[Depends(user_write_limit)])
async def start_challenge(class_id: uuid.UUID, payload: ChallengeIn, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    c = await _owned(db, user, class_id)
    now = datetime.now(timezone.utc)
    ch = await current_challenge(db, c.id, now)
    if ch and ch.ends_at > now:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Челлендж уже идёт — дождитесь конца или остановите его")
    ch = ClassChallenge(class_id=c.id, goal=payload.goal, starts_at=now, ends_at=now + timedelta(days=payload.days))
    db.add(ch)
    await db.commit()
    return await challenge_out(db, ch, now)


@router.delete("/{class_id}/challenge", status_code=204, dependencies=[Depends(user_write_limit)])
async def stop_challenge(class_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(db, user, class_id)
    ch = await current_challenge(db, c.id, datetime.now(timezone.utc))
    if not ch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Челленджа нет")
    await db.delete(ch)
    await db.commit()
    return Response(status_code=204)


@router.post("/{class_id}/code", response_model=ClassBrief, dependencies=[Depends(user_write_limit)])
async def regenerate_code(class_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Новый код — старый перестаёт работать (например, если его переслали за пределы класса)."""
    c = await _owned(db, user, class_id)
    c.code = new_code()
    await db.commit()
    return ClassBrief(id=c.id, name=c.name, code=c.code)


@router.delete("/{class_id}/members/{member_id}", status_code=204, dependencies=[Depends(user_write_limit)])
async def remove_member(class_id: uuid.UUID, member_id: uuid.UUID, user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
    await _owned(db, user, class_id)
    m = await db.get(ClassMember, (class_id, member_id))
    if not m:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ученика нет в классе")
    await db.delete(m)
    await db.commit()
    return Response(status_code=204)


@router.delete("/{class_id}", status_code=204, dependencies=[Depends(user_write_limit)])
async def delete_class(class_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    c = await _owned(db, user, class_id)
    await db.delete(c)
    await db.commit()
    return Response(status_code=204)


@router.post("/{class_id}/assignments", response_model=AssignmentOut, dependencies=[Depends(user_write_limit)])
async def create_assignment(class_id: uuid.UUID, payload: AssignmentIn, user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)):
    c = await _owned(db, user, class_id)
    a = ClassAssignment(class_id=c.id, title=payload.title.strip(), due_date=payload.due_date)
    db.add(a)
    await db.commit()
    await db.refresh(a)
    return AssignmentOut(id=a.id, title=a.title, due_date=a.due_date, created_at=a.created_at)
