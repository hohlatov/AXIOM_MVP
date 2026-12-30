"""Поиск ошибки ученика в отдельном процессе с пределом по времени.

SymPy может надолго задуматься над короткой записью, а поток внутри сервиса остановить нельзя: одно сообщение заняло бы
процессор до перезапуска. Процесс — можно: не ответил вовремя — убит, следующий поднимается сам, репетитор отвечает без
карточки. Ключей сервиса в окружении процесса нет.

Протокол: строка JSON {"subtopic_id", "message", "history"} → строка JSON {"id", "title", "step", "card"} или null.
Запуск процесса: python -m app.dx_worker
"""
from __future__ import annotations

import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

log = logging.getLogger("uvicorn.error")

TIMEOUT = 2.0                     # на расчёт
QUEUE_TIMEOUT = 1.0               # на ожидание, пока процесс занят чужим вопросом
RETRY_AFTER = 30.0                # процесс умер при старте: не поднимать его заново на каждый вопрос
MEMORY_LIMIT = 768 * 1024 * 1024
_ROOT = Path(__file__).resolve().parents[1]
_ENV = ("PATH", "SYSTEMROOT", "LD_LIBRARY_PATH", "LANG", "TEMP", "TMP", "TMPDIR")


class DiagnosisWorker:
    def __init__(self, timeout: float = TIMEOUT):
        self.timeout = timeout
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._ready = False
        self._retry_at = 0.0
        self._slow: deque[int] = deque(maxlen=200)       # отпечатки реплик, на которых расчёт не уложился: второй раз не считаем

    def start(self) -> None:
        """Поднять процесс заранее, чтобы первый ученик не остался без диагностики."""
        with self._lock:
            self._ensure()

    def find(self, subtopic_id: str, message: str, history: list[dict[str, str]]) -> dict[str, Any] | None:
        """Карточка для промпта или None: ошибки нет, процесс ещё поднимается, занят или не успел."""
        if hash(message) in self._slow or not self._lock.acquire(timeout=QUEUE_TIMEOUT):
            return None
        try:
            if not self._ensure():
                return None
            history = [{**turn, "content": ""} if hash(turn["content"]) in self._slow else turn for turn in history]
            request = {"subtopic_id": subtopic_id, "message": message, "history": history}
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()
            line = self._lines.get(timeout=self.timeout)
            if line is None:
                raise EOFError
            return json.loads(line)
        except Exception as exc:  # noqa: BLE001 — диагностика не должна ломать ответ; текст ученика в лог не пишем
            log.warning("misconception diagnosis skipped: %s", type(exc).__name__)
            self._slow.append(hash(message))
            self._kill()
            self._ensure()
            return None
        finally:
            self._lock.release()

    def stop(self) -> None:
        with self._lock:
            self._kill()

    def _ensure(self) -> bool:
        """Процесс жив и готов. Запуска не ждём: пока он поднимается, репетитор отвечает без карточки."""
        if self._process is not None and not self._ready:
            try:
                self._ready = self._lines.get_nowait() == "ready\n"
            except queue.Empty:
                pass
        if self._process is not None and self._process.poll() is not None:
            log.warning("misconception worker exited with code %s%s", self._process.returncode, "" if self._ready else " before it was ready")
            if not self._ready:
                self._retry_at = time.monotonic() + RETRY_AFTER
            self._kill()
        if self._process is None:
            if time.monotonic() < self._retry_at:
                return False
            try:
                self._process = subprocess.Popen(
                    [sys.executable, "-m", "app.dx_worker"], cwd=_ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                    env={**{k: os.environ[k] for k in _ENV if k in os.environ}, "PYTHONUTF8": "1"})
            except OSError as exc:
                log.warning("misconception worker did not start: %s", type(exc).__name__)
                self._retry_at = time.monotonic() + RETRY_AFTER
                return False
            self._ready, self._lines = False, queue.Queue()
            threading.Thread(target=self._read, args=(self._process, self._lines), daemon=True).start()
        return self._ready

    @staticmethod
    def _read(process: subprocess.Popen, lines: queue.Queue) -> None:
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    def _kill(self) -> None:
        process, self._process, self._ready = self._process, None, False
        if process is None:
            return
        process.kill()
        process.wait()
        try:
            process.stdin.close()
        except OSError:
            pass


def _limit_memory() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    except ImportError:            # Windows: только разработка
        pass


def main() -> None:
    _limit_memory()
    from . import tutor_dx
    tutor_dx.find("2.2.4", "$a^2 + 36$", [{"role": "assistant", "content": "Раскрой скобки $(a + 6)^2$."}])   # прогреть каталог
    print("ready", flush=True)
    for line in sys.stdin:
        request = json.loads(line)
        try:
            found = tutor_dx.find(request["subtopic_id"], request["message"], request["history"])
        except Exception:  # noqa: BLE001 — не разобрали: диагноза нет
            found = None
        print(json.dumps(found and {"id": found["id"], "title": found["title"], "step": found["step"],
                                    "card": tutor_dx.render(found)}), flush=True)


if __name__ == "__main__":
    main()
