"""Small reusable widgets: the in-window message bar and the status-bar task indicator."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QToolButton,
    QWidget,
)

from . import icons
from .workers import Task, TaskManager


class MessageBar(QFrame):
    """A dismissable strip at the top of the window (updates, warnings, results)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAutoFillBackground(True)
        self._icon = QLabel(self)
        self._text = QLabel(self)
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.PlainText)
        self._text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(6)
        close = QToolButton(self)
        close.setIcon(icons.icon("close"))
        close.setAutoRaise(True)
        close.setToolTip("Dismiss")
        close.clicked.connect(self.dismiss)
        self._on_dismiss: Callable[[], None] | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 6, 6)
        layout.addWidget(self._icon)
        layout.addWidget(self._text, 1)
        layout.addLayout(self._buttons)
        layout.addWidget(close)
        self.hide()

    def show_message(
        self,
        text: str,
        *,
        kind: str = "info",
        actions: list[tuple[str, Callable[[], None]]] | None = None,
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        """*kind* is ``info``, ``update``, ``warning`` or ``error``; *actions* become buttons."""
        self._icon.setPixmap(icons.icon(kind).pixmap(18, 18))
        self._text.setText(text)
        while self._buttons.count():
            item = self._buttons.takeAt(0)
            if item is not None and (widget := item.widget()) is not None:
                widget.deleteLater()
        for label, callback in actions or []:
            button = QPushButton(label, self)
            button.clicked.connect(callback)
            self._buttons.addWidget(button)
        self._on_dismiss = on_dismiss
        base = self.palette().color(QPalette.ColorRole.Window)
        tint = {
            "info": QColor(70, 130, 230),
            "update": QColor(70, 130, 230),
            "warning": QColor(230, 160, 30),
        }.get(kind, QColor(220, 60, 60))
        mixed = QColor(
            (base.red() * 4 + tint.red()) // 5,
            (base.green() * 4 + tint.green()) // 5,
            (base.blue() * 4 + tint.blue()) // 5,
        )
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, mixed)
        self.setPalette(palette)
        self.show()

    def dismiss(self) -> None:
        self.hide()
        callback, self._on_dismiss = self._on_dismiss, None
        if callback is not None:
            callback()


class TaskIndicator(QWidget):
    """Status-bar progress for the most recent visible task, with a Cancel button."""

    def __init__(self, tasks: TaskManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tasks = tasks
        self._current: Task | None = None
        self._label = QLabel(self)
        self._bar = QProgressBar(self)
        self._bar.setFixedWidth(160)
        self._bar.setMaximumHeight(14)
        self._bar.setTextVisible(False)
        self._cancel = QToolButton(self)
        self._cancel.setIcon(icons.icon("close"))
        self._cancel.setAutoRaise(True)
        self._cancel.setToolTip("Cancel")
        self._cancel.clicked.connect(self._on_cancel)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)
        layout.addWidget(self._cancel)
        tasks.started.connect(self._on_started)
        tasks.finished.connect(self._on_finished)
        self.hide()

    def _on_started(self, task: Task) -> None:
        if task.silent:
            return
        self._attach(task)

    def _attach(self, task: Task) -> None:
        self._current = task
        self._label.setText(task.title)
        self._bar.setRange(0, 0)  # busy until the first progress report
        self._cancel.setVisible(task.cancellable)
        self._cancel.setEnabled(True)
        task.signals.progress.connect(lambda done, total: self._on_progress(task, done, total))
        self.show()

    def _on_progress(self, task: Task, done: int, total: int) -> None:
        if task is not self._current:
            return
        if total > 0:
            self._bar.setRange(0, total)
            self._bar.setValue(done)
            self._bar.setToolTip(f"{done:,} of {total:,}")

    def _on_finished(self, task: Task) -> None:
        if task is not self._current:
            return
        self._current = None
        others = [t for t in self._tasks.running() if not t.silent]
        if others:
            self._attach(others[-1])
        else:
            self.hide()

    def _on_cancel(self) -> None:
        if self._current is not None:
            self._current.cancel()
            self._cancel.setEnabled(False)
            self._label.setText(f"{self._current.title} — cancelling…")
