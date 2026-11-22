"""Входная диагностика для бэкенда AXIOM (наша надстройка над placement.py Валентины, не её код).

Выбор заданий, проверку и итог делает её PlacementDiagnostic. Бэкенд AXIOM хранит сид и ответы у себя (ученик их не
подменит) и показывает задания ОГЭ из своей копии банка — с рисунками, таблицами и починенными формулами экрана
«Варианты ОГЭ». Поэтому к заданию ОГЭ добавляется bank_key — его id в нашем банке (external_id из
axiom-backend/scripts/export_oge.py). В ключ входит ответ, поэтому считаем его здесь: сам ответ из сервиса не уходит.
"""
from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, HTTPException

from .placement import PlacementDiagnostic
from .schemas import PlacementRequest


def _fix_escapes(value: str) -> str:
    # как export_oge._fix_escapes: «\f» и «\b» в банке JSON прочитал как управляющие символы
    return value.replace(chr(12), r"\f").replace(chr(8), r"\b")


def bank_key(stored: dict[str, Any]) -> str:
    """external_id задания 6–19 в банке AXIOM (export_oge._external_id: номер, условие, номер в подтеме, подтема, ответ)."""
    n = int(stored.get("task_number") or 0)
    salt = f"{stored.get('task_number_in_subtopic', '')}|{stored.get('subtopic', '')}|{stored.get('answer', '')}"
    raw = f"{n}|{stored.get('condition', '')}|{salt}"
    return f"oge-{n}-" + hashlib.sha256(_fix_escapes(raw).encode("utf-8")).hexdigest()[:16]


def step(placement: PlacementDiagnostic, req: PlacementRequest) -> dict[str, Any]:
    data = placement.run([a.model_dump() for a in req.answers], seed=req.seed, version=req.version, finish=req.finish)
    question = data.get("question")
    if question and question["kind"] == "oge":
        question["bank_key"] = bank_key(placement.private[question["task"]["id"]])
    return data


def make_router(placement: PlacementDiagnostic) -> APIRouter:
    router = APIRouter()

    @router.post("/api/placement/step")
    def placement_step(req: PlacementRequest):
        try:
            return step(placement, req)
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    return router
