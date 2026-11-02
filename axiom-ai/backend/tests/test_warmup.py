from app import main


class FakeSearch:
    def __init__(self, error=None):
        self.calls, self.error = 0, error

    def search(self, query, top_k=3):
        self.calls += 1
        if self.error:
            raise self.error
        return []


def _patch(monkeypatch, pedagogy, enabled=True):
    monkeypatch.setattr(main.ai_tutor, "pedagogy", pedagogy)
    monkeypatch.setattr(type(main.ai_tutor), "enabled", property(lambda self: enabled))


def test_warm_up_runs_one_search_at_startup(monkeypatch):
    fake = FakeSearch()
    _patch(monkeypatch, fake)
    monkeypatch.delenv("AXIOM_WARMUP", raising=False)
    main.warm_up_pedagogy_search()
    assert fake.calls == 1


def test_warm_up_can_be_disabled_and_skips_without_model(monkeypatch):
    fake = FakeSearch()
    _patch(monkeypatch, fake)
    monkeypatch.setenv("AXIOM_WARMUP", "0")
    main.warm_up_pedagogy_search()
    monkeypatch.delenv("AXIOM_WARMUP")
    _patch(monkeypatch, fake, enabled=False)
    main.warm_up_pedagogy_search()
    assert fake.calls == 0


def test_warm_up_failure_does_not_stop_the_service(monkeypatch):
    fake = FakeSearch(error=OSError("model cache missing"))
    _patch(monkeypatch, fake)
    monkeypatch.delenv("AXIOM_WARMUP", raising=False)
    main.warm_up_pedagogy_search()  # не бросает
    assert fake.calls == 1
