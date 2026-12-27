"""Tools ▸ Rename Files… and Tools ▸ Organize into Folders…"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QWidget,
)

from ...core.fileops import ConflictPolicy, OpKind, PlannedOp, plan
from ...core.patterns import (
    FILENAME_PRESETS,
    FOLDER_PRESETS,
    TEMPLATE_FIELDS,
    make_filename,
    parse_template,
    render,
    render_folders,
    track_values,
)
from ...core.scanner import is_under
from ...core.track import Track
from .base import PatternField, PreviewRow, ScopeChooser, ToolDialog, ToolHost, row_from_op

PATTERN_HELP = (
    "Fields in {braces} are replaced by tags. Text in [brackets] is left out when a field "
    "inside it is empty. {track:02} pads numbers with zeros; {albumartist|artist} falls back "
    "to the artist when there is no album artist."
)


def _policy_combo(parent: QWidget) -> QComboBox:
    combo = QComboBox(parent)
    combo.addItem("Add a number, e.g. “Name (1)”", ConflictPolicy.NUMBER)
    combo.addItem("Skip the file", ConflictPolicy.SKIP)
    return combo


def _help_label(parent: QWidget) -> QLabel:
    label = QLabel(PATTERN_HELP, parent)
    label.setWordWrap(True)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * 0.92)
    label.setFont(font)
    return label


def _ordered_rows(
    tracks: list[Track], ops: list[PlannedOp], skipped: dict[str, PreviewRow], show: Any
) -> list[PreviewRow]:
    by_src = {op.src: op for op in ops}
    rows: list[PreviewRow] = []
    for t in tracks:
        if t.path in skipped:
            rows.append(skipped[t.path])
        elif (op := by_src.get(t.path)) is not None:
            rows.append(row_from_op(op, *show(op)))
    return rows


class RenameDialog(ToolDialog):
    verb = "renamed"
    apply_label = "Rename"
    preview_headers = ("Current name", "New name")

    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(host, "Rename Files", parent)
        self._selected = host.selected_tracks()
        self._all = host.all_tracks()
        self.scope = ScopeChooser(len(self._selected), len(self._all), parent=self)
        history = host.settings.history("rename")
        self.pattern = PatternField(FILENAME_PRESETS, list(TEMPLATE_FIELDS), history, self)
        self.pattern.set_text(history[0] if history else "[{track:02} ]{title}")
        self.policy = _policy_combo(self)
        self.options.addRow("Rename", self.scope)
        self.options.addRow("Pattern", self.pattern)
        self.options.addRow("", _help_label(self))
        self.options.addRow("If the name is taken", self.policy)
        self.scope.changed.connect(self.schedule_refresh)
        self.pattern.changed.connect(self.schedule_refresh)
        self.policy.currentIndexChanged.connect(self.schedule_refresh)

    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        template = self.pattern.text().strip()
        if not template:
            raise ValueError("Enter a pattern for the new file names.")
        parse_template(template)  # raises TemplateError (a ValueError) for typos
        tracks = list(self._selected if self.scope.use_selection() else self._all)
        replacement = self.host.settings.filename_replacement
        policy = ConflictPolicy(self.policy.currentData())

        def job() -> tuple[list[PreviewRow], Any]:
            pairs: list[tuple[str, str]] = []
            skipped: dict[str, PreviewRow] = {}
            for t in tracks:
                if t.error:
                    skipped[t.path] = PreviewRow(t.filename, "", "skipped", "Unreadable file")
                    continue
                result = render(template, track_values(t))
                if not result.ok:
                    note = "Missing " + ", ".join(result.missing) if result.missing else "Empty"
                    skipped[t.path] = PreviewRow(t.filename, "", "skipped", note)
                    continue
                name = make_filename(result.text, t.extension, replacement)
                if not name:
                    skipped[t.path] = PreviewRow(t.filename, "", "skipped", "Empty name")
                    continue
                pairs.append((t.path, os.path.join(t.folder, name)))
            ops = plan(pairs, OpKind.MOVE, policy)
            rows = _ordered_rows(
                tracks,
                ops,
                skipped,
                lambda op: (os.path.basename(op.src), os.path.basename(op.dst)),
            )
            return rows, ops

        return job

    def apply(self, payload: Any) -> None:
        self.host.settings.remember("rename", self.pattern.text().strip())
        self.host.run_file_operation(payload, "Rename files", keep_in_library=True)


class OrganizeDialog(ToolDialog):
    verb = "moved"
    apply_label = "Organize"
    preview_headers = ("Current location", "New location")

    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(host, "Organize into Folders", parent)
        self._selected = host.selected_tracks()
        self._all = host.all_tracks()
        self._roots = host.library_roots()
        settings = host.settings
        self.scope = ScopeChooser(len(self._selected), len(self._all), parent=self)

        self.destination = QLineEdit(self)
        folder_roots = [r for r in self._roots if os.path.isdir(r)]
        self.destination.setText(
            settings.history("organize-destination")[0]
            if settings.history("organize-destination")
            else (folder_roots[0] if folder_roots else "")
        )
        browse = QPushButton("Choose…", self)
        browse.clicked.connect(self._browse)
        dest_row = QHBoxLayout()
        dest_row.addWidget(self.destination, 1)
        dest_row.addWidget(browse)

        folder_history = settings.history("organize-folders")
        self.folders = PatternField(FOLDER_PRESETS, list(TEMPLATE_FIELDS), folder_history, self)
        self.folders.set_text(folder_history[0] if folder_history else FOLDER_PRESETS[3][1])
        name_history = settings.history("organize-names")
        self.names = PatternField(FILENAME_PRESETS, list(TEMPLATE_FIELDS), name_history, self)
        self.names.set_text(name_history[0] if name_history else "[{track:02} ]{title}")
        self.keep_names = QCheckBox("Keep the current file names", self)
        self.keep_names.toggled.connect(self.names.setDisabled)

        self.move_mode = QRadioButton("Move", self)
        self.copy_mode = QRadioButton("Copy", self)
        self.move_mode.setChecked(True)
        # Without a group, Qt makes these exclusive with every radio button in the dialog,
        # including the scope chooser's, and "Copy" could not switch "Move" off.
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.move_mode)
        self._mode_group.addButton(self.copy_mode)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.move_mode)
        mode_row.addWidget(self.copy_mode)
        mode_row.addStretch(1)
        self.cleanup = QCheckBox("Delete folders that are left empty", self)
        self.cleanup.setChecked(True)
        self.copy_mode.toggled.connect(lambda on: self.cleanup.setEnabled(not on))
        self.policy = _policy_combo(self)

        self.options.addRow("Organize", self.scope)
        self.options.addRow("Into folder", dest_row)
        self.options.addRow("Sub-folders", self.folders)
        self.options.addRow("File names", self.names)
        self.options.addRow("", self.keep_names)
        self.options.addRow("", _help_label(self))
        self.options.addRow("Files", mode_row)
        self.options.addRow("", self.cleanup)
        self.options.addRow("If the name is taken", self.policy)
        for signal in (
            self.scope.changed,
            self.folders.changed,
            self.names.changed,
            self.destination.textChanged,
            self.keep_names.toggled,
            self.move_mode.toggled,
            self.policy.currentIndexChanged,
        ):
            signal.connect(self.schedule_refresh)

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Organize Into", self.destination.text())
        if folder:
            self.destination.setText(folder)

    @property
    def verb_for_mode(self) -> str:
        return "moved" if self.move_mode.isChecked() else "copied"

    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        destination = self.destination.text().strip()
        if not destination:
            raise ValueError("Choose the folder to organize the files into.")
        destination = os.path.abspath(os.path.expanduser(destination))
        folder_template = self.folders.text().strip()
        name_template = "" if self.keep_names.isChecked() else self.names.text().strip()
        if not self.keep_names.isChecked() and not name_template:
            raise ValueError("Enter a pattern for the file names (or keep the current names).")
        parse_template(folder_template)
        if name_template:
            parse_template(name_template)
        tracks = list(self._selected if self.scope.use_selection() else self._all)
        replacement = self.host.settings.filename_replacement
        kind = OpKind.MOVE if self.move_mode.isChecked() else OpKind.COPY
        policy = ConflictPolicy(self.policy.currentData())
        roots = self._roots
        self.verb = self.verb_for_mode

        def relative(path: str) -> str:
            for root in sorted(roots, key=len, reverse=True):
                if is_under(path, [root]) and os.path.isdir(root):
                    return os.path.relpath(path, root)
            return path

        def job() -> tuple[list[PreviewRow], Any]:
            pairs: list[tuple[str, str]] = []
            skipped: dict[str, PreviewRow] = {}
            for t in tracks:
                shown = relative(t.path)
                if t.error:
                    skipped[t.path] = PreviewRow(shown, "", "skipped", "Unreadable file")
                    continue
                values = track_values(t)
                folders, missing = render_folders(folder_template, values, replacement)
                if missing:
                    note = "Missing " + ", ".join(missing)
                    skipped[t.path] = PreviewRow(shown, "", "skipped", note)
                    continue
                if name_template:
                    result = render(name_template, values)
                    if not result.ok:
                        note = "Missing " + ", ".join(result.missing) if result.missing else "Empty"
                        skipped[t.path] = PreviewRow(shown, "", "skipped", note)
                        continue
                    name = make_filename(result.text, t.extension, replacement)
                else:
                    name = t.filename
                if not name:
                    skipped[t.path] = PreviewRow(shown, "", "skipped", "Empty name")
                    continue
                pairs.append((t.path, os.path.join(destination, *folders, name)))
            ops = plan(pairs, kind, policy)
            rows = _ordered_rows(
                tracks,
                ops,
                skipped,
                lambda op: (relative(op.src), os.path.relpath(op.dst, destination)),
            )
            return rows, ops

        return job

    def apply(self, payload: Any) -> None:
        settings = self.host.settings
        settings.remember("organize-destination", self.destination.text().strip())
        settings.remember("organize-folders", self.folders.text().strip())
        if not self.keep_names.isChecked():
            settings.remember("organize-names", self.names.text().strip())
        title = "Organize files" if self.move_mode.isChecked() else "Copy files"
        self.host.run_file_operation(
            payload,
            title,
            keep_in_library=True,
            remove_empty_dirs=self.move_mode.isChecked() and self.cleanup.isChecked(),
        )
