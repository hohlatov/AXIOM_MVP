"""Шаги урока для занятия AXIOM (наша надстройка над adaptive_lesson, не код Валентины).

Ход занятия, состояние и историю ведёт бэкенд AXIOM (axiom-backend, app/api/v1/lessons.py). Отсюда он берёт:
- target  — цель урока по истории ученика (её choose_target) и предпосылку из графа номера;
- card    — следующую карточку нужного навыка и уровня (её choose_card): без повторов карточек и формы условия;
- explain — теорию навыка и разобранный пример (как в её prepare).

К цели прикладывается урок её каталога (data/lessons/catalog.json, app/lessons.py), в который входит навык цели:
вступление «зачем это нужно», вводная теория, типичная ошибка и итог урока. Тексты готовые и проверенные —
занятие показывает их как есть.

Ничего не хранится: история приходит её подписанными квитанциями, выданные карточки — списком seen. Карточка
выдаётся с её context_token, поэтому ответ проверяет обычный /api/practice/bank/check и квитанция годится для
choose_target в следующих уроках.
"""
from secrets import token_hex

from . import adaptive_lesson as A
from .bank_practice import practice_lesson

MAX_SEEN = 200


def _route(bank, number):
    branch, pool, path = A.route(bank, number)
    if not path:
        raise ValueError('Для этого номера уроков пока нет.')
    return branch, pool, path


def _titles(pool):
    return {card['skill_id']: card['skill'] for card in pool}


def _prerequisite(bank, number, sid, pool):
    available = {c['skill_id'] for c in pool if A.usable(bank, c)}
    return next((p for p in bank.policy.prerequisites_for(number, sid) if p in available and p != sid), None)


LESSON_FIELDS = ('id', 'title', 'goal', 'opening', 'intro', 'mistake', 'summary')


def topic_lesson(catalog, number, sid):
    """Урок каталога номера, в который входит навык (каждый этап маршрута — ровно в одном уроке), или None."""
    if catalog is None:
        return None
    lesson = next((catalog.lessons[i] for i in catalog.by_number.get(number, ())
                   if sid in catalog.lessons[i]['stages']), None)
    if lesson is None:
        return None
    return {**{k: lesson.get(k) for k in LESSON_FIELDS},
            'stages': [dict(skill_id=s, title=t) for s, t in zip(lesson['stages'], lesson['stage_titles'])]}


def target(bank, number, receipts, catalog=None):
    branch, pool, path = _route(bank, number)
    sid, repeated = A.choose_target(bank, number, path, receipts)
    titles = _titles(pool)
    prerequisite = _prerequisite(bank, number, sid, pool)
    return dict(number=number, branch=branch, skill_id=sid, skill=titles.get(sid, ''), repeated=repeated,
                prerequisite=dict(skill_id=prerequisite, skill=titles.get(prerequisite, '')) if prerequisite else None,
                lesson_id=token_hex(10), topic_lesson=topic_lesson(catalog, number, sid))


def card(bank, number, skill_id, level, seen, related='none', lesson_id=''):
    branch, pool, path = _route(bank, number)
    if skill_id not in path and skill_id not in {c['skill_id'] for c in pool}:
        raise ValueError('Этот навык недоступен для выбранного номера.')
    seen = [ident for ident in seen if ident in bank.cards][-MAX_SEEN:]
    forms = {A.condition_form(bank.cards[ident]) for ident in seen}
    policy = bank.policy
    others = ()
    if related == 'base':
        others = tuple(policy.prerequisites_for(number, skill_id))
    elif related == 'transfer':
        # прямо зависящий навык — перенос того же способа (как в её prepare)
        others = tuple(other for other in path if skill_id in policy.prerequisites_for(number, other))
    # сначала новая форма условия; если таких нет — любая невиденная карточка навыка (и связанных навыков)
    chosen = (A.choose_card(bank, number, branch, skill_id, level, seen, forms, others)
              or A.choose_card(bank, number, branch, skill_id, level, seen, (), others))
    if not chosen:
        return {'task': None}
    return {'task': A.public_task(bank, chosen, number, branch, lesson_id or token_hex(10))}


def explain(bank, number, skill_id, seen):
    branch, pool, path = _route(bank, number)
    seen = set(seen)
    cards = [c for c in pool if c['skill_id'] == skill_id and A.usable(bank, c)]
    if not cards:
        raise ValueError('Для этого навыка пока нет разбора.')
    theory = next((t for c in sorted(cards, key=lambda c: c['difficulty']) if (t := practice_lesson(c))), None)
    worked = next((c for c in sorted(cards, key=lambda c: (c['id'] in seen, c['difficulty']))
                   if c.get('solution')), None)
    if not theory and not worked:
        raise ValueError('Для этого навыка пока нет разбора.')
    return dict(
        skill_id=skill_id, skill=cards[0]['skill'], theory=theory,
        worked=dict(id=worked['id'], statement=worked['statement'], solution=worked['solution'],
                    answer=str(worked.get('answer') or '')) if worked else None,
    )


# --- Маршруты: /api/practice/lesson/{target,card,explain}, за сервисным токеном, как весь сервис ---------------------
from typing import Annotated, Literal  # noqa: E402

from fastapi import APIRouter, HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

Receipt = Annotated[str, Field(max_length=6000)]
CardId = Annotated[str, Field(max_length=150)]
SkillId = Annotated[str, Field(min_length=1, max_length=100)]
Number = Annotated[int, Field(ge=6, le=25)]


class TargetRequest(BaseModel):
    number: Number
    receipts: list[Receipt] = Field(default_factory=list, max_length=100)


class CardRequest(BaseModel):
    number: Number
    skill_id: SkillId
    level: Annotated[int, Field(ge=1, le=3)] = 1
    seen: list[CardId] = Field(default_factory=list, max_length=MAX_SEEN)
    related: Literal['none', 'base', 'transfer'] = 'none'
    lesson_id: Annotated[str, Field(max_length=40)] = ''


class ExplainRequest(BaseModel):
    number: Number
    skill_id: SkillId
    seen: list[CardId] = Field(default_factory=list, max_length=MAX_SEEN)


def make_router(bank, catalog=None):
    router = APIRouter(prefix='/api/practice/lesson')

    def run(fn, *args):
        try:
            return fn(bank, *args)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post('/target')
    def lesson_target(req: TargetRequest):
        return run(target, req.number, req.receipts, catalog)

    @router.post('/card')
    def lesson_card(req: CardRequest):
        return run(card, req.number, req.skill_id, req.level, req.seen, req.related, req.lesson_id)

    @router.post('/explain')
    def lesson_explain(req: ExplainRequest):
        return run(explain, req.number, req.skill_id, req.seen)

    return router
