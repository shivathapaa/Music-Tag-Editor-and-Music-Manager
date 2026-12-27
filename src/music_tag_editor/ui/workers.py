"""Background tasks: run a function on the thread pool, report progress and results back to
the UI thread through signals, and support cooperative cancellation."""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

log = logging.getLogger(__name__)

_PROGRESS_INTERVAL = 1 / 30  # seconds between progress signals


class _Signals(QObject):
    progress = Signal(int, int)
    partial = Signal(object)
    succeeded = Signal(object)
    failed = Signal(str, str)  # message, traceback
    finished = Signal()


class TaskContext:
    """Handed to the task function: report progress, stream partial results, check cancel."""

    def __init__(self, signals: _Signals) -> None:
        self._signals = signals
        self.cancel = threading.Event()
        self._last_progress = 0.0

    @property
    def cancelled(self) -> bool:
        return self.cancel.is_set()

    def progress(self, done: int, total: int) -> None:
        now = time.monotonic()
        if done >= total or now - self._last_progress >= _PROGRESS_INTERVAL:
            self._last_progress = now
            self._signals.progress.emit(done, total)

    def partial(self, payload: object) -> None:
        self._signals.partial.emit(payload)


class Task(QRunnable):
    """One unit of background work. Keep a reference until :attr:`finished` (TaskManager does)."""

    def __init__(self, fn: Callable[[TaskContext], Any], title: str = "", *, silent: bool = False):
        super().__init__()
        self.setAutoDelete(False)
        self.signals = _Signals()
        self.context = TaskContext(self.signals)
        self.title = title
        self.silent = silent
        self.cancellable = True
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn(self.context)
        except Exception as exc:
            log.exception("Background task %r failed", self.title or self._fn)
            self.signals.failed.emit(str(exc) or type(exc).__name__, traceback.format_exc())
        else:
            self.signals.succeeded.emit(result)
        finally:
            self.signals.finished.emit()

    def cancel(self) -> None:
        self.context.cancel.set()


class TaskManager(QObject):
    """Starts tasks and keeps them alive; the status bar listens to :attr:`started`."""

    started = Signal(object)  # Task
    finished = Signal(object)  # Task

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool.globalInstance()
        self._running: list[Task] = []

    def run(
        self,
        fn: Callable[[TaskContext], Any],
        *,
        title: str = "",
        silent: bool = False,
        cancellable: bool = True,
        on_result: Callable[[Any], None] | None = None,
        on_error: Callable[[str, str], None] | None = None,
        on_partial: Callable[[Any], None] | None = None,
        on_progress: Callable[[int, int], None] | None = None,
        on_finished: Callable[[], None] | None = None,
    ) -> Task:
        task = Task(fn, title, silent=silent)
        task.cancellable = cancellable
        if on_result:
            task.signals.succeeded.connect(on_result)
        if on_error:
            task.signals.failed.connect(on_error)
        if on_partial:
            task.signals.partial.connect(on_partial)
        if on_progress:
            task.signals.progress.connect(on_progress)
        if on_finished:
            task.signals.finished.connect(on_finished)
        task.signals.finished.connect(lambda: self._done(task))
        self._running.append(task)
        self.started.emit(task)
        self._pool.start(task)
        return task

    def _done(self, task: Task) -> None:
        if task in self._running:
            self._running.remove(task)
        self.finished.emit(task)

    def running(self) -> list[Task]:
        return list(self._running)

    def cancel_all(self) -> None:
        for task in self._running:
            task.cancel()

    def wait(self, timeout_ms: int = 10_000) -> bool:
        """Block until all pool work finishes (used on quit and in tests)."""
        return self._pool.waitForDone(timeout_ms)
