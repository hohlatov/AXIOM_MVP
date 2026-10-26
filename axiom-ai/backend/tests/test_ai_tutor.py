from pathlib import Path

from app.ai_tutor import AITutorService


class FakePedagogy:
    def search(self, query, top_k=3):
        assert "объяснить" in query.lower()
        return [{
            "title": "Уравнение как модель ситуации, а не набор правил",
            "text": "Связать уравнение с условием.",
            "checking_approach": "Проверить подстановкой.",
            "teaching_methods": ["Сначала использовать числовую модель."],
            "source": {"author": "И. В. Шадрина", "page_start": 220, "page_end": 223},
        }]

    def format_cards(self, cards):
        return "Уравнение нужно связать с условием."


def test_ai_tutor_combines_subject_and_pedagogy_context():
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "kb"
    service = AITutorService(kb_dir)
    service.mock = True
    service.pedagogy = FakePedagogy()

    result = service.ask(
        message="Зачем составлять уравнение?",
        history=[],
        subtopic_id="14.3.1",
    )

    assert result["answer"]
    assert any(source["kind"] == "knowledge" for source in result["sources"])
    assert any(source["kind"] == "pedagogy" for source in result["sources"])
    assert result["ai_used"] is False


def test_ai_tutor_accepts_free_question_without_selected_topic():
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "kb"
    service = AITutorService(kb_dir)
    service.mock = True
    service.pedagogy = FakePedagogy()

    result = service.ask(message="Объясни площадь", history=[], subtopic_id=None)

    assert result["answer"]
    assert not any(source["kind"] == "knowledge" for source in result["sources"])
