"""Exclusive local worker. Restartable stages own temporary file cleanup."""
from collections.abc import Callable
import os
import threading
from typing import BinaryIO

from backend.jobs.store import Store


class _Stopped(Exception):
    pass


class Worker:
    def __init__(self, store: Store, run: Callable[[dict, Callable[[str, int, int], None]], dict]):
        self.store = store
        self.run = run
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        lock = self.store.path.with_name(self.store.path.name + ".lock").open("ab")
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise BlockingIOError from exc
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.store.recover()
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, args=(lock,), daemon=True)
            self._thread.start()
        except BlockingIOError as exc:
            lock.close()
            raise ValueError("Worker already running") from exc
        except Exception:
            lock.close()
            raise

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()

    def _loop(self, lock: BinaryIO) -> None:
        with lock:
            while not self._stop.is_set():
                job = self.store.claim()
                if job is None:
                    self._stop.wait(.1)
                else:
                    self._execute(job)

    def _execute(self, job: str) -> None:
        def progress(stage: str, done: int, total: int) -> None:
            if not self.store.checkpoint(job, stage, done, total):
                raise _Stopped()
            if self._stop.is_set():
                self.store.recover()
                raise _Stopped()

        try:
            result = self.run(self.store.get(job)["payload"], progress)
            self.store.finish(job, result)
        except _Stopped:
            pass
        except Exception as exc:
            self.store.finish(job, error=str(exc) or type(exc).__name__)
