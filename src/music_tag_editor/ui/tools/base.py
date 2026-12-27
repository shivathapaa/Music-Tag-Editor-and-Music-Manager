"""Shared pieces of the tool dialogs: the host interface and a preview table."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPalette, QShowEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QRadioButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ...core.edits import FileEdit
from ...core.fileops import PlannedOp, Status
from ...core.track import Track
from ...settings import Settings
from ..workers import TaskManager

AnyIndex = QModelIndex | QPersistentModelIndex


class ToolHost(Protocol):
    """What the tools need from the main window."""

    settings: Settings
    tasks: TaskManager

    def library_roots(self) -> list[str]: ...

    def all_tracks(self) -> list[Track]: ...

    def selected_tracks(self) -> list[Track]: ...

    def run_tag_edits(self, edits: list[FileEdit], title: str) -> None: ...

    def run_file_operation(
        self,
        ops: list[PlannedOp],
        title: str,
        *,
        keep_in_library: bool,
        remove_empty_dirs: bool = False,
    ) -> None: ...

    def move_to_trash(self, tracks: list[Track]) -> None: ...


@dataclass(slots=True)
class PreviewRow:
    before: str
    after: str
    status: str = ""  # "", "unchanged", "conflict", "error", "skipped"
    note: str = ""


_STATUS_TEXT = {
    "": "",
    "unchanged": "Unchanged",
    "conflict": "Conflict",
    "error": "Error",
    "skipped": "Skipped",
}


def row_from_op(op: PlannedOp, before: str, after: str) -> PreviewRow:
    status = {
        Status.READY: "",
        Status.UNCHANGED: "unchanged",
        Status.CONFLICT: "conflict",
        Status.SKIPPED: "skipped",
        Status.ERROR: "error",
        Status.DONE: "",
    }[op.status]
    return PreviewRow(before, after, status, op.note)


class PreviewModel(QAbstractTableModel):
    def __init__(self, headers: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._headers = list(headers)
        self._rows: list[PreviewRow] = []

    def set_rows(self, rows: list[PreviewRow]) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()

    def rows(self) -> list[PreviewRow]:
        return self._rows

    def rowCount(self, parent: AnyIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: AnyIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else 3

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return [*self._headers, "Status"][section]
        return None

    def data(self, index: AnyIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        col = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return row.before
            if col == 1:
                return row.after
            return row.note or _STATUS_TEXT[row.status]
        if role == Qt.ItemDataRole.ToolTipRole:
            return row.note or (row.after if col == 1 else row.before if col == 0 else None)
        if role == Qt.ItemDataRole.ForegroundRole:
            palette = QApplication.palette()
            if row.status in ("conflict", "error"):
                return QColor(Qt.GlobalColor.red) if col == 2 else None
            if row.status in ("unchanged", "skipped"):
                return palette.color(QPalette.ColorRole.PlaceholderText)
        return None


class PreviewTable(QTableView):
    def __init__(self, model: PreviewModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModel(model)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 8)
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.setMinimumHeight(220)


def summarize(rows: Sequence[PreviewRow], verb: str) -> str:
    """``"12 files will be renamed · 3 unchanged · 1 conflict"``."""
    ready = sum(1 for r in rows if r.status == "")
    parts = [f"{ready:,} {'file' if ready == 1 else 'files'} will be {verb}"]
    for status, label in (
        ("unchanged", "unchanged"),
        ("skipped", "skipped"),
        ("conflict", "conflict"),
        ("error", "error"),
    ):
        n = sum(1 for r in rows if r.status == status)
        if n:
            parts.append(f"{n:,} {label}{'s' if n > 1 and label in ('conflict', 'error') else ''}")
    return " · ".join(parts)


# ------------------------------------------------------------------------- shared widgets
class PatternField(QWidget):
    """A template input with a presets menu and an insert-field menu."""

    changed = Signal(str)

    def __init__(
        self,
        presets: Sequence[tuple[str, str]],
        fields: Sequence[str],
        history: Sequence[str] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.edit = QLineEdit(self)
        self.edit.setClearButtonEnabled(True)
        self.edit.textChanged.connect(self.changed)
        presets_button = QPushButton("Presets", self)
        presets_button.setAutoDefault(False)
        menu = QMenu(presets_button)
        for label, template in presets:
            action = menu.addAction(f"{label}\t{template or '(none)'}")
            action.triggered.connect(lambda _=False, t=template: self.set_text(t))
        recent = [h for h in history if h not in {t for _, t in presets}]
        if recent:
            menu.addSection("Recent")
            for template in recent:
                action = menu.addAction(template)
                action.triggered.connect(lambda _=False, t=template: self.set_text(t))
        presets_button.setMenu(menu)
        insert_button = QPushButton("Insert Field", self)
        insert_button.setAutoDefault(False)
        insert_menu = QMenu(insert_button)
        for name in fields:
            action = insert_menu.addAction(f"{{{name}}}")
            action.triggered.connect(lambda _=False, n=name: self.edit.insert(f"{{{n}}}"))
        insert_button.setMenu(insert_menu)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.edit, 1)
        layout.addWidget(presets_button)
        layout.addWidget(insert_button)

    def text(self) -> str:
        return self.edit.text()

    def set_text(self, text: str) -> None:
        self.edit.setText(text)


class ScopeChooser(QWidget):
    """ "Selected tracks" vs "all tracks in the library"."""

    changed = Signal()

    def __init__(
        self,
        selected: int,
        total: int,
        prefer_selection: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.selected = QRadioButton(f"Selected tracks ({selected:,})", self)
        self.everything = QRadioButton(f"All tracks in the library ({total:,})", self)
        self.selected.setEnabled(selected > 0)
        (self.selected if selected and prefer_selection else self.everything).setChecked(True)
        for button in (self.selected, self.everything):
            button.toggled.connect(self._on_toggled)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.selected)
        layout.addWidget(self.everything)
        layout.addStretch(1)

    def _on_toggled(self, on: bool) -> None:
        if on:
            self.changed.emit()

    def use_selection(self) -> bool:
        return self.selected.isChecked()


class ToolDialog(QDialog):
    """Options on top, a live preview below, Apply at the bottom.

    Subclasses fill :attr:`options` and implement :meth:`plan` (runs in a worker thread with
    a snapshot of the options) and :meth:`apply`.
    """

    apply_label = "Apply"
    preview_headers: tuple[str, str] = ("Current", "New")
    verb = "changed"

    def __init__(self, host: ToolHost, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.host = host
        self.setWindowTitle(title)
        self.resize(820, 600)
        self.options = QFormLayout()
        self.options.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.preview_model = PreviewModel(self.preview_headers, self)
        self.preview = PreviewTable(self.preview_model, self)
        self.summary = QLabel(self)
        self.summary.setWordWrap(True)
        self.error = QLabel(self)
        self.error.setWordWrap(True)
        palette = self.error.palette()
        palette.setColor(QPalette.ColorRole.WindowText, QColor(Qt.GlobalColor.red))
        self.error.setPalette(palette)
        self.error.hide()
        self.buttons = QDialogButtonBox(self)
        self.apply_button = self.buttons.addButton(
            self.apply_label, QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self._on_apply)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(self.options)
        layout.addWidget(self.error)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.summary)
        layout.addWidget(self.buttons)
        self._payload: Any = None
        self._token = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)
        self.apply_button.setEnabled(False)

    # ---------------------------------------------------------------- subclass API
    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        """Return a function computing ``(rows, payload)`` from the current options."""
        raise NotImplementedError

    def apply(self, payload: Any) -> None:
        raise NotImplementedError

    def ready_count(self, payload: Any) -> int:
        return sum(1 for r in self.preview_model.rows() if r.status == "")

    # ------------------------------------------------------------------ machinery
    def schedule_refresh(self) -> None:
        self.apply_button.setEnabled(False)
        self._timer.start()

    def refresh(self) -> None:
        self._token += 1
        token = self._token
        try:
            job = self.plan()
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.summary.setText("Updating preview…")
        self.apply_button.setEnabled(False)
        self.host.tasks.run(
            lambda ctx: job(),
            title="Preview",
            silent=True,
            on_result=lambda result: self._on_planned(token, result),
            on_error=lambda message, _details: self._on_plan_failed(token, message),
        )

    def _on_plan_failed(self, token: int, message: str) -> None:
        if token == self._token:
            self._show_error(message)

    def _on_planned(self, token: int, result: tuple[list[PreviewRow], Any]) -> None:
        if token != self._token:
            return
        rows, payload = result
        self.error.hide()
        self._payload = payload
        self.preview_model.set_rows(rows)
        self.summary.setText(summarize(rows, self.verb) if rows else "Nothing to do.")
        self.apply_button.setEnabled(self.ready_count(payload) > 0)

    def _show_error(self, message: str) -> None:
        self.error.setText(message)
        self.error.show()
        self.preview_model.set_rows([])
        self.summary.setText("")
        self.apply_button.setEnabled(False)

    def _on_apply(self) -> None:
        if self._payload is None or self._timer.isActive():
            return
        self.apply(self._payload)
        self.accept()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._token == 0:
            self.refresh()
