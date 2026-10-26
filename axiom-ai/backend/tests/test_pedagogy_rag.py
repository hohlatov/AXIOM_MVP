import json
from pathlib import Path

import numpy as np

from app.pedagogy_rag import PedagogyRAG


class FakeEmbedder:
    def __init__(self):
        self.inputs = []

    def encode(self, sentences, **kwargs):
        self.inputs.extend(sentences)
        rows = []
        for text in sentences:
            lowered = text.lower()
            if "периметр" in lowered or "площад" in lowered:
                rows.append([1.0, 0.0, 0.0])
            elif "уравнен" in lowered:
                rows.append([0.0, 1.0, 0.0])
            else:
                rows.append([0.0, 0.0, 1.0])
        return np.asarray(rows, dtype=np.float32)


def _card(chunk_id: str, title: str, text: str):
    return {
        "chunk_id": chunk_id,
        "role": "pedagogy",
        "title": title,
        "text": text,
        "checking_approach": "Попросить обосновать решение.",
        "teaching_methods": ["Использовать наглядную модель."],
        "pedagogy_tags": [],
        "source": {"author": "Автор", "page_start": 1, "page_end": 2},
        "review_status": "approved",
    }


def test_build_search_and_format_context(tmp_path: Path):
    cards = [
        _card("geometry", "Периметр и площадь", "Различать границу и внутреннюю область."),
        _card("equation", "Уравнение", "Связать неизвестное с условием."),
    ]
    (tmp_path / "pedagogy.jsonl").write_text(
        "\n".join(json.dumps(card, ensure_ascii=False) for card in cards) + "\n",
        encoding="utf-8",
    )
    embedder = FakeEmbedder()
    rag = PedagogyRAG(tmp_path, model_name="fake", embedder=embedder)

    manifest = rag.build_index()
    result = rag.search("Как объяснить отличие площади от периметра?", top_k=1)
    context = rag.format_context("Как объяснить отличие площади от периметра?", top_k=1)

    assert manifest["card_count"] == 2
    assert manifest["dimensions"] == 3
    assert result[0]["chunk_id"] == "geometry"
    assert "Как проверять" in context
    assert "Приёмы объяснения" in context
    assert any(text.startswith("passage: ") for text in embedder.inputs)
    assert any(text.startswith("query: ") for text in embedder.inputs)


def test_deployed_corpus_contains_only_approved_cards():
    path = Path(__file__).resolve().parents[1] / "data" / "rag" / "pedagogy.jsonl"
    cards = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(cards) == 18
    assert all(card["review_status"] == "approved" for card in cards)
    assert all(card.get("checking_approach") for card in cards)
    assert all(card.get("teaching_methods") for card in cards)
