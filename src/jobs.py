"""Background processing.

Screenings run on a single background worker thread so the HTTP request that
starts a screening returns immediately and the browser polls for progress.
One worker is deliberate: the embedding model is large and a single GPU/CPU
is shared, so screenings are queued and run one after another.

For multi-server deployments this class is the one place to swap in a real
task queue (Celery/RQ); the routes only call ``submit`` and read progress from
the database.
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)


class JobManager:
    def __init__(self, max_workers: int = 1):
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="screening")
        self._active: set[str] = set()
        self._lock = threading.Lock()

    def submit(self, key: str, fn, *args) -> bool:
        with self._lock:
            if key in self._active:
                return False
            self._active.add(key)

        def wrapper():
            try:
                fn(*args)
            except Exception:
                log.exception("Background job %s crashed", key)
            finally:
                with self._lock:
                    self._active.discard(key)

        self._pool.submit(wrapper)
        return True

    def is_active(self, key: str) -> bool:
        with self._lock:
            return key in self._active

    def warm_up(self, fn) -> None:
        self.submit("__warmup__", fn)
