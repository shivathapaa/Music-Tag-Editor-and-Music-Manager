"""Tag input widgets that know their original value(s).

Every editor shows the common value of the selected files, or a "Multiple values" placeholder
when they differ. Only fields the user actually changes are written. A mixed field can be
cleared in all files explicitly ("Clear in All Files"), and any changed field can be reverted.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, QStringListModel, Qt, Signal
from PySide6.QtGui import QAction, QContextMenuEvent
from PySide6.QtWidgets import QCheckBox, QCompleter, QLineEdit, QPlainTextEdit, QWidget

from ..core.tags import normalize_value
from ..core.track import Field, FieldKind
from . import icons

MIXED_PLACEHOLDER = "‹Multiple values›"
CLEARED_PLACEHOLDER = "‹Will be cleared in all files›"


def _common(values: Sequence[str]) -> str | None:
    """The shared value, or ``None`` when the files disagree."""
    if not values:
        return ""
    first = values[0]
    return first if all(v == first for v in values) else None


class FieldEditor(QObject):
    """Base class: state handling shared by all input kinds."""

    changed = Signal()  # dirty or validity may have changed
    submitted = Signal()  # Return pressed in a single-line field

    def __init__(self, field: Field, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.field = field
        self._original: str | None = ""  # None: the selected files disagree
        self._cleared = False
        self._loading = False

    # Subclasses implement these three.
    @property
    def widget(self) -> QWidget:
        raise NotImplementedError

    def _text(self) -> str:
        raise NotImplementedError

    def _show(self, text: str, placeholder: str) -> None:
        raise NotImplementedError

    # ------------------------------------------------------------------ state
    @property
    def mixed(self) -> bool:
        return self._original is None

    def load(self, values: Sequence[str]) -> None:
        self._original = _common(values)
        self._cleared = False
        self._loading = True
        try:
            self._show(self._original or "", MIXED_PLACEHOLDER if self.mixed else "")
        finally:
            self._loading = False
        self._refresh()

    def value(self) -> str:
        return self._text()

    def is_dirty(self) -> bool:
        text = self._text()
        if self._original is None:
            return self._cleared or bool(text.strip())
        if self.error() is not None:
            return True
        return self._normalized(text) != self._normalized(self._original)

    def error(self) -> str | None:
        text = self._text()
        if self._original is None and not text.strip():
            return None
        try:
            normalize_value(self.field, text)
        except ValueError as exc:
            return str(exc)
        return None

    def _normalized(self, text: str) -> str:
        try:
            return normalize_value(self.field, text)
        except ValueError:
            return text

    def revert(self) -> None:
        self._cleared = False
        self._loading = True
        try:
            self._show(self._original or "", MIXED_PLACEHOLDER if self.mixed else "")
        finally:
            self._loading = False
        self._refresh()

    def clear_all(self) -> None:
        """Remove this tag from every selected file."""
        self._cleared = True
        self._loading = True
        try:
            self._show("", CLEARED_PLACEHOLDER if self.mixed else "")
        finally:
            self._loading = False
        self._refresh()

    def _on_user_edit(self) -> None:
        if self._loading:
            return
        self._refresh()

    def _refresh(self) -> None:
        self.changed.emit()


class LineFieldEditor(FieldEditor):
    def __init__(self, field: Field, parent: QWidget | None = None) -> None:
        super().__init__(field, parent)
        self._edit = QLineEdit(parent)
        self._edit.setObjectName(f"field-{field.value}")
        self._edit.textChanged.connect(self._on_user_edit)
        self._edit.returnPressed.connect(self.submitted)
        self._clear_action = QAction(icons.icon("clear"), "Clear in All Files", self._edit)
        self._clear_action.setToolTip("Remove this tag from every selected file")
        self._clear_action.triggered.connect(self.clear_all)
        self._revert_action = QAction(icons.icon("revert"), "Revert", self._edit)
        self._revert_action.setToolTip("Undo the change to this field")
        self._revert_action.triggered.connect(self.revert)
        position = QLineEdit.ActionPosition.TrailingPosition
        self._edit.addAction(self._revert_action, position)
        self._edit.addAction(self._clear_action, position)
        if field.kind is FieldKind.INTEGER:
            self._edit.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._completer: QCompleter | None = None

    @property
    def widget(self) -> QLineEdit:
        return self._edit

    def _text(self) -> str:
        return self._edit.text()

    def _show(self, text: str, placeholder: str) -> None:
        self._edit.setText(text)
        self._edit.setPlaceholderText(placeholder)
        self._edit.setCursorPosition(0)

    def _refresh(self) -> None:
        dirty = self.is_dirty()
        self._revert_action.setVisible(dirty)
        self._clear_action.setVisible(self.mixed and not self._cleared and not self._text())
        error = self.error()
        self._edit.setToolTip(error or "")
        super()._refresh()

    def set_completions(self, values: list[str]) -> None:
        if self._completer is None:
            self._completer = QCompleter(QStringListModel(values, self._edit), self._edit)
            self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
            self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            self._completer.setMaxVisibleItems(12)
            self._edit.setCompleter(self._completer)
        else:
            model = self._completer.model()
            assert isinstance(model, QStringListModel)
            model.setStringList(values)


class _PlainTextEdit(QPlainTextEdit):
    def __init__(self, owner: TextFieldEditor, parent: QWidget | None) -> None:
        super().__init__(parent)
        self._owner = owner

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = self.createStandardContextMenu(event.pos())
        menu.addSeparator()
        revert = menu.addAction("Revert Field", self._owner.revert)
        revert.setEnabled(self._owner.is_dirty())
        if self._owner.mixed:
            menu.addAction("Clear in All Files", self._owner.clear_all)
        menu.exec(event.globalPos())


class TextFieldEditor(FieldEditor):
    """Multi-line text (comment, lyrics)."""

    def __init__(self, field: Field, lines: int, parent: QWidget | None = None) -> None:
        super().__init__(field, parent)
        self._edit = _PlainTextEdit(self, parent)
        self._edit.setObjectName(f"field-{field.value}")
        self._edit.setTabChangesFocus(True)
        self._edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        line_height = self._edit.fontMetrics().lineSpacing()
        self._edit.setFixedHeight(line_height * lines + 12)
        self._edit.textChanged.connect(self._on_user_edit)

    @property
    def widget(self) -> QPlainTextEdit:
        return self._edit

    def _text(self) -> str:
        return self._edit.toPlainText()

    def _show(self, text: str, placeholder: str) -> None:
        self._edit.setPlainText(text)
        self._edit.setPlaceholderText(placeholder)


class _CompilationBox(QCheckBox):
    """Tri-state only while showing a mixed selection; a click picks a definite value."""

    def nextCheckState(self) -> None:
        if self.checkState() == Qt.CheckState.PartiallyChecked:
            self.setTristate(False)
            self.setCheckState(Qt.CheckState.Checked)
        else:
            self.setTristate(False)
            super().nextCheckState()


class CheckFieldEditor(FieldEditor):
    def __init__(self, field: Field, text: str, parent: QWidget | None = None) -> None:
        super().__init__(field, parent)
        self._box = _CompilationBox(text, parent)
        self._box.setObjectName(f"field-{field.value}")
        self._box.checkStateChanged.connect(self._on_user_edit)

    @property
    def widget(self) -> QCheckBox:
        return self._box

    def _text(self) -> str:
        state = self._box.checkState()
        if state == Qt.CheckState.PartiallyChecked:
            return ""
        return "1" if state == Qt.CheckState.Checked else ""

    def _show(self, text: str, placeholder: str) -> None:
        if placeholder:  # mixed
            self._box.setTristate(True)
            self._box.setCheckState(Qt.CheckState.PartiallyChecked)
        else:
            self._box.setTristate(False)
            self._box.setChecked(text == "1")

    def is_dirty(self) -> bool:
        state = self._box.checkState()
        if self._original is None:
            return state != Qt.CheckState.PartiallyChecked
        return self._text() != (self._original or "")

    def error(self) -> str | None:
        return None

    def clear_all(self) -> None:
        self._loading = True
        try:
            self._box.setTristate(False)
            self._box.setChecked(False)
        finally:
            self._loading = False
        self._refresh()
