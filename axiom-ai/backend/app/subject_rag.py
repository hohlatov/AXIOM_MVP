"""Предметный RAG: фрагменты учебников (Киселёв, Шень, OpenStax), на которые репетитор опирается при объяснении тем.

Индекс (`subject.jsonl`, `subject_embeddings.npy`, `subject_index.json`) собирается офлайн скриптами из `rag/scripts`
той же моделью, что кодирует запросы здесь. Поиск ограничивается темой ученика: близость векторов у e5 сжата
(посторонние фрагменты набирают 0,8+), поэтому тема надёжнее порога.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

from .pedagogy_rag import PedagogyRAG

# Разделы базы знаний, для которых подходят фрагменты другого раздела: геометрия второй части ОГЭ и «мост к ЕГЭ» → планиметрия.
SECTION_ALIASES = {"14": "10", "20": "10"}
FREE_QUESTION_MIN_SCORE = 0.87


def _section(subtopic_id: str) -> str:
    section = subtopic_id.split(".")[0]
    return SECTION_ALIASES.get(section, section)


class SubjectRAG(PedagogyRAG):
    name = "subject"

    def passage(self, card: dict[str, Any]) -> str:
        return f"passage: {card['title']}\n{card['text']}"

    def search_topic(self, query: str, subtopic_id: str | None = None, *, top_k: int = 2) -> list[dict[str, Any]]:
        """Фрагменты по теме ученика: сначала его тема (10.4), иначе весь раздел (10.); без темы — только очень близкие."""
        query = query.strip()
        if not query or not self.available or top_k < 1:
            return []
        cards, embeddings = self._load_index()
        vector = np.asarray(self._model().encode([f"query: {query}"], normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)[0]
        scores = embeddings @ vector
        if subtopic_id:
            topic = ".".join(subtopic_id.split(".")[:2]) + "."
            section = _section(subtopic_id)
            aliased = section != subtopic_id.split(".")[0]
            in_topic = [] if aliased else [i for i, c in enumerate(cards) if any((s + ".").startswith(topic) for s in c.get("skill_ids") or [])]
            pool = in_topic or [i for i, c in enumerate(cards) if any(s.split(".")[0] == section for s in c.get("skill_ids") or [])]
            # Точное совпадение подтемы чуть поднимаем, чтобы при равной близости выбирался параграф именно по ней.
            ranked = sorted(pool, key=lambda i: -(scores[i] + (0.02 if subtopic_id in (cards[i].get("skill_ids") or []) else 0)))
        else:
            ranked = [int(i) for i in np.argsort(-scores) if scores[int(i)] >= FREE_QUESTION_MIN_SCORE]
        return [{**cards[i], "similarity": float(scores[i])} for i in ranked[:top_k]]

    @staticmethod
    def source_title(card: dict[str, Any]) -> str:
        source = card.get("source") or {}
        # «А. П. Киселёв» → «Киселёв»; у источника может быть своё короткое имя для ссылки («OpenStax»).
        author = source.get("short_author") or re.sub(r"^(?:[A-ZА-ЯЁ]\.\s*)+", "", str(source.get("author", "")))
        page = source.get("page_start")
        return f"{author}. {source.get('title', '')}, {source.get('section', '')}" + (f", с. {page}" if page else "")

    @staticmethod
    def format_cards(cards: list[dict[str, Any]]) -> str:
        blocks = []
        for card in cards:
            blocks.append(f"ФРАГМЕНТ УЧЕБНИКА ({SubjectRAG.source_title(card)}; {card['title']}):\n{card['text']}")
        return "\n\n".join(blocks)

    def safe_search_topic(self, query: str, subtopic_id: str | None = None, *, top_k: int = 2) -> list[dict[str, Any]]:
        try:
            return self.search_topic(query, subtopic_id, top_k=top_k)
        except Exception:
            # Учебник дополняет объяснение и не должен ломать основной сценарий репетитора.
            return []
