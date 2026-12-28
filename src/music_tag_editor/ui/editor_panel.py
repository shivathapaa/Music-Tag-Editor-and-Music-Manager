"""The tag editor beside the library table. Always editable; works on one file or many."""

from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.edits import FileEdit
from ..core.patterns import make_filename
from ..core.tags import UNCHANGED
from ..core.track import Field, Track
from . import formatting, icons
from .artwork import ArtworkWidget
from .field_widgets import CheckFieldEditor, FieldEditor, LineFieldEditor, TextFieldEditor
from .workers import TaskManager

if sys.platform == "darwin":
    REVEAL_LABEL = "Show in Finder"
elif sys.platform == "win32":
    REVEAL_LABEL = "Show in Explorer"
else:
    REVEAL_LABEL = "Show in File Manager"

COMPLETION_FIELDS = (Field.ARTIST, Field.ALBUMARTIST, Field.ALBUM, Field.GENRE, Field.COMPOSER)


class _SectionTitle(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        font = self.font()
        font.setBold(True)
        self.setFont(font)


class EditorPanel(QWidget):
    save_requested = Signal()
    dirty_changed = Signal(bool)
    reveal_requested = Signal(str)

    def __init__(self, tasks: TaskManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tracks: list[Track] = []
        self._readable: list[Track] = []
        self._was_dirty = False
        self._busy = False

        # ----------------------------------------------------------- header
        self._title = QLabel(self)
        title_font = QFont(self._title.font())
        title_font.setPointSizeF(title_font.pointSizeF() * 1.15)
        title_font.setBold(True)
        self._title.setFont(title_font)
        self._title.setWordWrap(True)
        self._title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._subtitle = QLabel(self)
        self._subtitle.setWordWrap(True)
        self._subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self._warning = QLabel(self)
        self._warning.setWordWrap(True)
        self._warning.setVisible(False)
        self._warning.setTextFormat(Qt.TextFormat.PlainText)

        self.artwork = ArtworkWidget(tasks, self)
        self.artwork.changed.connect(self._on_changed)

        # ------------------------------------------------------------ fields
        self._editors: dict[Field, FieldEditor] = {}
        self._labels: dict[Field, QLabel] = {}
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)

        def line(field: Field) -> LineFieldEditor:
            editor = LineFieldEditor(field, self)
            self._register(editor)
            return editor

        for field in (Field.TITLE, Field.ARTIST, Field.ALBUM, Field.ALBUMARTIST, Field.GENRE):
            self._add_row(form, field, line(field).widget)

        year, bpm = line(Field.DATE), line(Field.BPM)
        year.widget.setPlaceholderText("YYYY")
        year_row = QHBoxLayout()
        year_row.addWidget(year.widget, 3)
        bpm_label = QLabel(Field.BPM.label, self)
        self._labels[Field.BPM] = bpm_label
        year_row.addWidget(bpm_label)
        year_row.addWidget(bpm.widget, 2)
        self._add_row(form, Field.DATE, year_row)

        for number, total in ((Field.TRACK, Field.TRACKTOTAL), (Field.DISC, Field.DISCTOTAL)):
            row = QHBoxLayout()
            n_editor, t_editor = line(number), line(total)
            row.addWidget(n_editor.widget, 1)
            of = QLabel("of", self)
            row.addWidget(of)
            row.addWidget(t_editor.widget, 1)
            label = self._add_row(form, number, row)
            self._labels[total] = label

        self._add_row(form, Field.COMPOSER, line(Field.COMPOSER).widget)
        compilation = CheckFieldEditor(Field.COMPILATION, "Part of a compilation", self)
        self._register(compilation)
        self._add_row(form, Field.COMPILATION, compilation.widget)

        comment = TextFieldEditor(Field.COMMENT, 2, self)
        lyrics = TextFieldEditor(Field.LYRICS, 5, self)
        for editor in (comment, lyrics):
            self._register(editor)
            label = self._add_row(form, editor.field, editor.widget)
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)

        # Filename (single selection only)
        self._filename = QLineEdit(self)
        self._filename.setObjectName("field-filename")
        self._filename.textChanged.connect(self._on_changed)
        self._filename.returnPressed.connect(self._submit)
        self._extension = QLabel(self)
        filename_row = QHBoxLayout()
        filename_row.addWidget(self._filename, 1)
        filename_row.addWidget(self._extension)
        self._filename_label = QLabel("Filename", self)
        form.addRow(self._filename_label, filename_row)
        self._filename_hint = QLabel(self)
        self._filename_hint.setWordWrap(True)
        self._filename_hint.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        form.addRow("", self._filename_hint)
        self._form = form

        self._errors = QLabel(self)
        self._errors.setWordWrap(True)
        self._errors.setVisible(False)
        error_palette = self._errors.palette()
        error_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.red)
        self._errors.setPalette(error_palette)

        # -------------------------------------------------------------- info
        self._info_title = _SectionTitle("File", self)
        self._info = QFormLayout()
        # The values ignore their own width, so that a long folder wraps instead of widening the
        # panel. They must be told to fill the row: the macOS style would otherwise keep them at
        # their preferred width, which is zero.
        self._info.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._info.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._info_labels: dict[str, QLabel] = {}
        for key in ("Format", "Bitrate", "Duration", "Size", "Modified", "Location"):
            value = QLabel(self)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setWordWrap(True)
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self._info_labels[key] = value
            self._info.addRow(key, value)
        self._reveal = QPushButton(icons.icon("reveal"), REVEAL_LABEL, self)
        self._reveal.clicked.connect(self._on_reveal)
        reveal_row = QHBoxLayout()
        reveal_row.addWidget(self._reveal)
        reveal_row.addStretch(1)
        self._info.addRow("", reveal_row)

        # ------------------------------------------------------------ layout
        content = QWidget(self)
        body = QVBoxLayout(content)
        body.setContentsMargins(12, 12, 12, 12)
        body.addWidget(self._title)
        body.addWidget(self._subtitle)
        body.addWidget(self._warning)
        body.addSpacing(6)
        body.addWidget(self.artwork)
        body.addSpacing(8)
        body.addLayout(form)
        body.addWidget(self._errors)
        body.addSpacing(10)
        line_sep = QFrame(self)
        line_sep.setFrameShape(QFrame.Shape.HLine)
        line_sep.setFrameShadow(QFrame.Shadow.Sunken)
        body.addWidget(line_sep)
        body.addWidget(self._info_title)
        body.addLayout(self._info)
        body.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._revert = QPushButton(icons.icon("revert"), "Revert", self)
        self._revert.setToolTip("Discard the changes you have not saved")
        self._revert.clicked.connect(self.revert)
        self._save = QPushButton(icons.icon("save"), "Save", self)
        self._save.setDefault(True)
        self._save.clicked.connect(self._submit)
        self._status = QLabel(self)
        self._status.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(12, 6, 12, 10)
        buttons.addWidget(self._status, 1)
        buttons.addWidget(self._revert)
        buttons.addWidget(self._save)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        outer.addLayout(buttons)
        self.setMinimumWidth(320)
        self.set_tracks([])

    # ----------------------------------------------------------------- building
    def _register(self, editor: FieldEditor) -> None:
        self._editors[editor.field] = editor
        editor.changed.connect(self._on_changed)
        editor.submitted.connect(self._submit)

    def _add_row(self, form: QFormLayout, field: Field, widget: QWidget | QHBoxLayout) -> QLabel:
        label = QLabel(field.label, self)
        self._labels[field] = label
        if isinstance(widget, QWidget):
            label.setBuddy(widget)
            form.addRow(label, widget)
        else:
            form.addRow(label, widget)
        return label

    def editor(self, field: Field) -> FieldEditor:
        return self._editors[field]

    def set_completions(self, values: dict[Field, list[str]]) -> None:
        for field, items in values.items():
            editor = self._editors.get(field)
            if isinstance(editor, LineFieldEditor):
                editor.set_completions(items)

    # -------------------------------------------------------------------- state
    def tracks(self) -> list[Track]:
        return list(self._tracks)

    def set_tracks(self, tracks: list[Track]) -> None:
        self._tracks = list(tracks)
        self._readable = [t for t in tracks if not t.error]
        readable = self._readable
        for field, editor in self._editors.items():
            editor.load([t.tags.get(field, "") for t in readable])
        single = len(tracks) == 1
        self._filename.blockSignals(True)
        self._filename.setText(tracks[0].stem if single else "")
        self._filename.blockSignals(False)
        self._extension.setText(f".{tracks[0].extension}" if single else "")
        for widget in (self._filename_label, self._filename, self._extension):
            widget.setVisible(single)
        self.artwork.set_tracks(readable)
        self._update_header()
        self._update_info()
        self._apply_enabled()
        self._on_changed()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._apply_enabled()
        self._update_buttons()

    def _apply_enabled(self) -> None:
        editable = bool(self._readable) and not self._busy
        for editor in self._editors.values():
            editor.widget.setEnabled(editable)
        self._filename.setEnabled(editable)
        self.artwork.setEnabled(editable)
        self._reveal.setEnabled(len(self._tracks) == 1)

    def is_dirty(self) -> bool:
        if not self._readable:
            return False
        if self.artwork.is_dirty() or self._filename_dirty():
            return True
        return any(e.is_dirty() for e in self._editors.values())

    def errors(self) -> list[str]:
        problems = [
            f"{editor.field.label}: {error}"
            for editor in self._editors.values()
            if (error := editor.error()) is not None and editor.is_dirty()
        ]
        if self._filename_dirty() and not self._new_filename(""):
            problems.append("Filename: enter a name.")
        return problems

    def _filename_dirty(self) -> bool:
        return len(self._tracks) == 1 and self._filename.text() != self._tracks[0].stem

    def _new_filename(self, replacement: str) -> str:
        track = self._tracks[0]
        return make_filename(self._filename.text(), track.extension, replacement)

    def revert(self) -> None:
        self.set_tracks(self._tracks)

    def build_edits(self, filename_replacement: str = "") -> list[FileEdit]:
        """The pending changes as one :class:`FileEdit` per readable selected file."""
        changes: dict[Field, str | None] = {
            field: editor.value() for field, editor in self._editors.items() if editor.is_dirty()
        }
        art = self.artwork.pending
        new_name = None
        if self._filename_dirty():
            new_name = self._new_filename(filename_replacement) or None
        if not changes and art is UNCHANGED and new_name is None:
            return []
        return [FileEdit(t.path, dict(changes), art, new_name) for t in self._readable]

    def _submit(self) -> None:
        if self.is_dirty() and not self.errors() and not self._busy:
            self.save_requested.emit()

    # ----------------------------------------------------------------------- UI
    def _on_changed(self) -> None:
        for field, label in self._labels.items():
            editor = self._editors.get(field)
            if editor is None:
                continue
            related = [editor]
            if field in (Field.TRACK, Field.DISC):
                total = Field.TRACKTOTAL if field is Field.TRACK else Field.DISCTOTAL
                related.append(self._editors[total])
            dirty = any(e.is_dirty() for e in related)
            invalid = any(e.is_dirty() and e.error() for e in related)
            self._style_label(label, dirty, invalid)
        self._style_label(self._filename_label, self._filename_dirty(), False)
        if self._filename_dirty():
            new = self._new_filename("")
            wanted = f"{self._filename.text()}.{self._tracks[0].extension}"
            hint = "" if new == wanted else f"Will be saved as “{new}”" if new else ""
            self._filename_hint.setText(hint)
            self._filename_hint.setVisible(bool(hint))
        else:
            self._filename_hint.setVisible(False)

        problems = self.errors()
        self._errors.setText("\n".join(problems))
        self._errors.setVisible(bool(problems))
        self._update_buttons()
        dirty = self.is_dirty()
        if dirty != self._was_dirty:
            self._was_dirty = dirty
            self.dirty_changed.emit(dirty)

    def _style_label(self, label: QLabel, dirty: bool, invalid: bool) -> None:
        font = label.font()
        font.setBold(dirty)
        label.setFont(font)
        palette = label.palette()
        if invalid:
            palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.red)
        elif dirty:
            palette.setColor(
                QPalette.ColorRole.WindowText, self.palette().color(QPalette.ColorRole.Accent)
            )
        else:
            palette = self.palette()
        label.setPalette(palette)
        label.setToolTip("Changed — not saved yet" if dirty and not invalid else "")

    def _update_buttons(self) -> None:
        dirty = self.is_dirty()
        problems = bool(self.errors())
        self._save.setEnabled(dirty and not problems and not self._busy)
        self._revert.setEnabled(dirty and not self._busy)
        if self._busy:
            self._status.setText("Saving…")
        elif dirty:
            n = len(self._readable)
            self._status.setText("Unsaved changes" if n == 1 else f"Changes for {n:,} files")
        else:
            self._status.setText("")

    def _update_header(self) -> None:
        tracks = self._tracks
        unreadable = len(tracks) - len(self._readable)
        if not tracks:
            self._title.setText("No selection")
            self._subtitle.setText("Select one or more tracks to edit their tags.")
        elif len(tracks) == 1:
            t = tracks[0]
            self._title.setText(t.tag(Field.TITLE) or t.filename)
            parts = [t.tag(Field.ARTIST), t.tag(Field.ALBUM)]
            self._subtitle.setText(" — ".join(p for p in parts if p))
        else:
            self._title.setText(f"{len(tracks):,} tracks selected")
            self._subtitle.setText("Changes apply to every selected file.")
        if unreadable == 1 and len(tracks) == 1:
            self._warning.setText(f"⚠ This file could not be read:\n{tracks[0].error}")
        elif unreadable:
            self._warning.setText(
                f"⚠ {unreadable:,} of the selected files could not be read and will be skipped."
            )
        self._warning.setVisible(bool(unreadable))
        self._subtitle.setVisible(bool(self._subtitle.text()))

    def _update_info(self) -> None:
        tracks = self._tracks
        info = self._info_labels
        self._info_title.setVisible(bool(tracks))
        for i in range(self._info.rowCount()):
            for role in (QFormLayout.ItemRole.LabelRole, QFormLayout.ItemRole.FieldRole):
                item = self._info.itemAt(i, role)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    widget.setVisible(bool(tracks))
        self._reveal.setVisible(len(tracks) == 1)
        if not tracks:
            return
        if len(tracks) == 1:
            t = tracks[0]
            fmt = [
                t.format,
                formatting.bit_depth(t.bit_depth),
                formatting.sample_rate(t.sample_rate),
            ]
            fmt.append(formatting.channels(t.channels))
            info["Format"].setText(" · ".join(p for p in fmt if p))
            info["Bitrate"].setText(formatting.bitrate(t.bitrate))
            info["Duration"].setText(formatting.duration(t.duration) if t.duration else "")
            info["Size"].setText(formatting.size(t.size))
            modified = datetime.fromtimestamp(t.mtime_ns / 1e9) if t.mtime_ns else None
            info["Modified"].setText(modified.strftime("%Y-%m-%d %H:%M") if modified else "")
            info["Location"].setText(t.folder)
            info["Location"].setToolTip(t.path)
        else:
            formats = Counter(t.format or t.extension.upper() for t in tracks)
            info["Format"].setText(", ".join(f"{f} ({n})" for f, n in formats.most_common()))
            rates = [t.bitrate for t in tracks if t.bitrate]
            avg = sum(rates) // len(rates) if rates else 0
            info["Bitrate"].setText(f"{formatting.bitrate(avg)} average" if avg else "")
            total = sum(t.duration for t in tracks)
            info["Duration"].setText(f"{formatting.duration(total)} total")
            info["Size"].setText(f"{formatting.size(sum(t.size for t in tracks))} total")
            info["Modified"].setText("")
            folders = {t.folder for t in tracks}
            info["Location"].setText(
                next(iter(folders)) if len(folders) == 1 else f"{len(folders):,} folders"
            )
            info["Location"].setToolTip("")
        for key in ("Bitrate", "Modified"):
            row_visible = bool(info[key].text())
            info[key].setVisible(row_visible)
            label = self._info.labelForField(info[key])
            if label is not None:
                label.setVisible(row_visible)

    def _on_reveal(self) -> None:
        if len(self._tracks) == 1:
            self.reveal_requested.emit(self._tracks[0].path)

    def focus_first_field(self) -> None:
        self._editors[Field.TITLE].widget.setFocus()
