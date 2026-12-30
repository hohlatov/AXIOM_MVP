"""Диагностика в отдельном процессе: предел по времени, перезапуск, без ключей сервиса (AXIOM)."""
import time

import pytest

from app import dx_worker
from app.dx_worker import DiagnosisWorker

TASK = [{"role": "assistant", "content": "Раскрой скобки $(a + 6)^2$."}]
ANSWER = "a^2 + 36"


def wait_ready(worker, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        worker.start()
        if worker._ready:
            return
        time.sleep(0.05)
    raise AssertionError("процесс не поднялся")


@pytest.fixture
def worker():
    w = DiagnosisWorker(timeout=10)
    yield w
    w.stop()


def test_does_not_wait_for_start_then_finds_the_mistake(worker):
    started = time.monotonic()
    assert worker.find("2.2.4", ANSWER, TASK) is None            # процесс ещё поднимается
    assert time.monotonic() - started < 1
    wait_ready(worker)
    found = worker.find("2.2.4", ANSWER, TASK)
    assert found["id"] == "M-2.2.4-01" and found["step"] == 1 and "СЕЙЧАС ХОД 1" in found["card"]
    assert worker.find("2.2.4", "a^2 + 12a + 36", TASK) is None


def test_stuck_process_is_killed_and_replaced(worker):
    wait_ready(worker)
    stuck = worker._process
    worker.timeout = 0.0                                          # любой ответ «не успел»
    assert worker.find("2.2.4", "a^2+36", TASK) is None
    assert stuck.poll() is not None
    worker.timeout = 10
    wait_ready(worker)
    assert worker._process is not stuck
    assert worker.find("2.2.4", ANSWER, TASK)["id"] == "M-2.2.4-01"


def test_slow_reply_is_not_calculated_twice(worker):
    wait_ready(worker)
    worker.timeout = 0.0
    worker.find("2.2.4", "a^2+36", TASK)
    worker.timeout = 10
    wait_ready(worker)
    process = worker._process
    assert worker.find("2.2.4", "a^2+36", TASK) is None
    later = [*TASK, {"role": "user", "content": "a^2+36"}, {"role": "assistant", "content": "Проверь на числах."}]
    assert worker.find("2.2.4", "да", later) is None              # в истории эта реплика тоже пропускается
    assert worker._process is process


def test_waiting_in_a_queue_does_not_kill_a_healthy_process(worker, monkeypatch):
    wait_ready(worker)
    process = worker._process
    monkeypatch.setattr(dx_worker, "QUEUE_TIMEOUT", 0.05)
    with worker._lock:                                            # процесс занят чужим вопросом
        assert worker.find("2.2.4", ANSWER, TASK) is None
    assert worker._process is process and worker.find("2.2.4", ANSWER, TASK) is not None


def test_broken_start_is_logged_and_not_repeated_every_time(monkeypatch, caplog):
    starts = []
    original = dx_worker.subprocess.Popen
    monkeypatch.setattr(dx_worker.subprocess, "Popen",
                        lambda args, **kw: starts.append(1) or original([args[0], "-c", "raise SystemExit(3)"], **kw))
    broken = DiagnosisWorker()
    broken.start()
    broken._process.wait()
    for _ in range(5):
        assert broken.find("2.2.4", ANSWER, TASK) is None
    broken.stop()
    assert len(starts) == 1 and "code 3 before it was ready" in caplog.text


def test_dead_process_is_replaced(worker):
    wait_ready(worker)
    worker._process.kill()
    worker._process.wait()
    assert worker.find("2.2.4", ANSWER, TASK) is None
    wait_ready(worker)
    assert worker.find("2.2.4", ANSWER, TASK) is not None


def test_service_keys_and_pupil_text_stay_out(worker, monkeypatch, caplog):
    caplog.set_level("DEBUG")
    for name in ("GIGACHAT_AUTH_KEY", "OPENAI_API_KEY", "AXIOM_LLM_API_KEY", "AXIOM_SERVICE_TOKEN", "AXIOM_PRACTICE_SIGNING_KEY"):
        monkeypatch.setenv(name, "secret-value")
    seen = {}
    original = dx_worker.subprocess.Popen
    monkeypatch.setattr(dx_worker.subprocess, "Popen", lambda *a, **kw: seen.update(kw) or original(*a, **kw))
    wait_ready(worker)
    assert "secret-value" not in seen["env"].values()
    history = [{"role": "user", "content": "личный вопрос"}, *TASK]
    assert worker.find("2.2.4", "личный ответ: $a^2 + 36$", history) is not None      # в лог не попадает и при удаче
    worker.timeout = 0.0
    worker.find("2.2.4", "личный текст ученика", history)
    assert "skipped" in caplog.text and "личный" not in caplog.text
