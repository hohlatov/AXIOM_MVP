from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Protocol

import numpy as np


DEFAULT_MODEL = "intfloat/multilingual-e5-base"
# Одна модель на процесс: индексы методики и учебника и все сервисы делят её, чтобы не загружать дважды.
_SHARED_MODELS: dict[str, Any] = {}


class Embedder(Protocol):
    def encode(self, sentences: list[str], **kwargs: Any) -> np.ndarray: ...


def _retrieval_text(card: dict[str, Any]) -> str:
    tags = ", ".join(card.get("pedagogy_tags") or [])
    return f"passage: {card['title']}\n{card['text']}\nТемы: {tags}".strip()


def _source_hash(path: Path, model_name: str) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    digest.update(model_name.encode("utf-8"))
    return digest.hexdigest()


class PedagogyRAG:
    name = "pedagogy"

    def __init__(
        self,
        data_dir: Path,
        *,
        model_name: str | None = None,
        embedder: Embedder | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.cards_path = data_dir / f"{self.name}.jsonl"
        self.embeddings_path = data_dir / f"{self.name}_embeddings.npy"
        self.manifest_path = data_dir / f"{self.name}_index.json"
        self.model_name = model_name or os.getenv("AXIOM_EMBEDDING_MODEL", DEFAULT_MODEL)
        self._embedder = embedder
        self._cards: list[dict[str, Any]] | None = None
        self._embeddings: np.ndarray | None = None

    @property
    def available(self) -> bool:
        return self.cards_path.exists()

    def _model(self) -> Embedder:
        if self._embedder is None:
            if self.model_name not in _SHARED_MODELS:
                from sentence_transformers import SentenceTransformer

                _SHARED_MODELS[self.model_name] = SentenceTransformer(self.model_name)
            self._embedder = _SHARED_MODELS[self.model_name]
        return self._embedder

    def passage(self, card: dict[str, Any]) -> str:
        return _retrieval_text(card)

    def _load_cards(self) -> list[dict[str, Any]]:
        if self._cards is None:
            self._cards = [
                json.loads(line)
                for line in self.cards_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self._cards = [card for card in self._cards if card.get("review_status") == "approved"]
        return self._cards

    def _is_current(self) -> bool:
        if not self.embeddings_path.exists() or not self.manifest_path.exists():
            return False
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        return manifest.get("source_hash") == _source_hash(self.cards_path, self.model_name)

    def build_index(self, *, force: bool = False) -> dict[str, Any]:
        if not self.available:
            raise FileNotFoundError(f"Pedagogy cards not found: {self.cards_path}")
        if not force and self._is_current():
            return json.loads(self.manifest_path.read_text(encoding="utf-8"))

        cards = self._load_cards()
        if not cards:
            raise ValueError("No approved pedagogy cards found")
        embeddings = np.asarray(
            self._model().encode(
                [self.passage(card) for card in cards],
                normalize_embeddings=True,
                show_progress_bar=False,
            ),
            dtype=np.float32,
        )
        if embeddings.ndim != 2 or embeddings.shape[0] != len(cards):
            raise ValueError("Embedding model returned an unexpected matrix shape")

        self.data_dir.mkdir(parents=True, exist_ok=True)
        np.save(self.embeddings_path, embeddings)
        manifest = {
            "model": self.model_name,
            "dimensions": int(embeddings.shape[1]),
            "card_count": len(cards),
            "source_hash": _source_hash(self.cards_path, self.model_name),
            "metric": "cosine",
        }
        self.manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self._embeddings = embeddings
        return manifest

    def _load_index(self) -> tuple[list[dict[str, Any]], np.ndarray]:
        cards = self._load_cards()
        if not self._is_current():
            self.build_index(force=True)
        if self._embeddings is None:
            self._embeddings = np.load(self.embeddings_path).astype(np.float32, copy=False)
        if self._embeddings.shape[0] != len(cards):
            raise ValueError("Pedagogy index and metadata have different sizes")
        return cards, self._embeddings

    def search(self, query: str, *, top_k: int = 3) -> list[dict[str, Any]]:
        query = query.strip()
        if not query or not self.available or top_k < 1:
            return []
        cards, embeddings = self._load_index()
        vector = np.asarray(
            self._model().encode(
                [f"query: {query}"],
                normalize_embeddings=True,
                show_progress_bar=False,
            ),
            dtype=np.float32,
        )[0]
        scores = embeddings @ vector
        indices = np.argsort(-scores)[: min(top_k, len(cards))]
        return [{**cards[int(i)], "similarity": float(scores[int(i)])} for i in indices]

    @staticmethod
    def format_cards(cards: list[dict[str, Any]]) -> str:
        blocks = []
        for card in cards:
            methods = "\n".join(f"- {item}" for item in card.get("teaching_methods") or [])
            source = card.get("source") or {}
            blocks.append(
                f"МЕТОДИЧЕСКАЯ КАРТОЧКА: {card['title']}\n"
                f"Принцип: {card['text']}\n"
                f"Как проверять: {card.get('checking_approach', '')}\n"
                f"Приёмы объяснения:\n{methods}\n"
                f"Источник: {source.get('author', '')}, с. {source.get('page_start')}–{source.get('page_end')}"
            )
        return "\n\n".join(blocks)

    def format_context(self, query: str, *, top_k: int = 3) -> str:
        return self.format_cards(self.search(query, top_k=top_k))

    def safe_format_context(self, query: str, *, top_k: int = 3) -> str:
        try:
            return self.format_context(query, top_k=top_k)
        except Exception:
            # Pedagogy retrieval must never make the core tutoring flow unavailable.
            return ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "rag")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    rag = PedagogyRAG(args.data_dir)
    print(json.dumps(rag.build_index(force=args.force), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
