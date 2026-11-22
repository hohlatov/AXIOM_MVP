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


class FakeSubject:
    def __init__(self):
        self.calls = []

    def safe_search_topic(self, query, subtopic_id=None, top_k=2):
        self.calls.append((query, subtopic_id))
        return [{"title": "Окружность · Вписанные углы (§ 131)", "text": "Вписанный угол измеряется половиной дуги.",
                 "source": {"author": "А. П. Киселёв", "title": "Элементарная геометрия", "section": "§ 131", "page_start": 86}}]

    def format_cards(self, cards):
        return "ФРАГМЕНТ УЧЕБНИКА: вписанный угол измеряется половиной дуги."

    source_title = staticmethod(lambda card: "Киселёв. Элементарная геометрия, § 131, с. 86")


def test_ai_tutor_cites_textbook_for_the_selected_topic():
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "kb"
    service = AITutorService(kb_dir)
    service.mock = True
    service.pedagogy = FakePedagogy()
    service.subject = FakeSubject()

    result = service.ask(message="Как объяснить, почему вписанный угол равен половине дуги?", history=[], subtopic_id="10.4.2")

    assert service.subject.calls and service.subject.calls[0][1] == "10.4.2"
    assert {"kind": "textbook", "title": "Киселёв. Элементарная геометрия, § 131, с. 86"} in result["sources"]


def test_textbook_sources_pass_the_api_response_schema():
    from app.schemas import AITutorResponse

    kb_dir = Path(__file__).resolve().parents[1] / "data" / "kb"
    service = AITutorService(kb_dir)
    service.mock = True
    service.pedagogy = FakePedagogy()
    service.subject = FakeSubject()
    result = service.ask(message="Как объяснить, почему вписанный угол равен половине дуги?", history=[], subtopic_id="10.4.2")
    assert any(source.kind == "textbook" for source in AITutorResponse(**result).sources)


def test_truncated_model_json_still_returns_the_answer_text(monkeypatch):
    # AXIOM: модель вызывается через наш адаптер llm.py (у Валентины — клиент OpenAI напрямую)
    import app.llm as llm_module

    truncated = '{"answer":"Вписанный угол равен половине дуги: $\\\\angle ACB=\\\\frac{1}{2}\\\\smile AB$.","visual_spec":{"type":"figure","points":{"O":[0,0'

    monkeypatch.setattr(llm_module, "complete", lambda **kwargs: truncated)
    monkeypatch.setattr(llm_module, "has_key", lambda: True)
    kb_dir = Path(__file__).resolve().parents[1] / "data" / "kb"
    service = AITutorService(kb_dir)
    service.api_key, service.mock = "test", False
    service.pedagogy = FakePedagogy()
    service.subject = FakeSubject()
    result = service.ask(message="Как объяснить вписанный угол?", history=[], subtopic_id="10.4.2")
    assert result["answer"] == "Вписанный угол равен половине дуги: $\\angle ACB=\\frac{1}{2}\\smile AB$."
    # AXIOM: llm.extract_json_object достраивает оборванный JSON, поэтому от рисунка может остаться начало
    # (у Валентины visual_spec в этом случае None) — ученику важен текст ответа, он тот же
    assert [s["title"] for s in result["sources"] if s["kind"] == "textbook"] == ["Киселёв. Элементарная геометрия, § 131, с. 86"]
