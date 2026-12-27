"""Tools ▸ Sort Files by Type…: move or copy files with chosen extensions to another folder
(for example all lossless audio, or all the images and cue sheets)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QWidget,
)

from ...core.fileops import ConflictPolicy, OpKind, PlannedOp
from ...core.sorter import EXTENSION_PRESETS, count_by_extension, parse_extensions, plan_sort
from .base import PreviewRow, ToolDialog, ToolHost, row_from_op, summarize


class SortFilesDialog(ToolDialog):
    verb = "moved"
    apply_label = "Sort Files"
    preview_headers = ("File", "Destination")

    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(host, "Sort Files by Type", parent)
        settings = host.settings
        roots = [r for r in host.library_roots() if os.path.isdir(r)]

        self.source = QLineEdit(self)
        self.source.setText((settings.history("sort-source") or roots or [""])[0])
        self.destination = QLineEdit(self)
        self.destination.setText((settings.history("sort-destination") or [""])[0])
        self.destination.setPlaceholderText("Choose a folder")

        self.presets: dict[str, QCheckBox] = {}
        presets_grid = QGridLayout()
        for i, (label, extensions) in enumerate(EXTENSION_PRESETS.items()):
            box = QCheckBox(label, self)
            box.setToolTip(", ".join(extensions))
            presets_grid.addWidget(box, i // 3, i % 3)
            self.presets[label] = box
        self.presets["Lossless audio"].setChecked(True)
        self.custom = QLineEdit(self)
        self.custom.setPlaceholderText("More extensions, e.g. log, cue, m3u8")

        self.move_mode = QRadioButton("Move", self)
        self.copy_mode = QRadioButton("Copy", self)
        self.move_mode.setChecked(True)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.move_mode)
        mode_row.addWidget(self.copy_mode)
        mode_row.addStretch(1)
        self.keep_structure = QCheckBox("Keep the sub-folder structure", self)
        self.keep_structure.setChecked(True)
        self.policy = QComboBox(self)
        self.policy.addItem("Add a number, e.g. “Name (1)”", ConflictPolicy.NUMBER)
        self.policy.addItem("Skip the file", ConflictPolicy.SKIP)

        self.options.addRow("From folder", self._folder_row(self.source, "Sort Files From"))
        self.options.addRow("To folder", self._folder_row(self.destination, "Sort Files Into"))
        self.options.addRow("File types", presets_grid)
        self.options.addRow("", self.custom)
        self.options.addRow("Files", mode_row)
        self.options.addRow("", self.keep_structure)
        self.options.addRow("If the name is taken", self.policy)
        for signal in (
            self.source.textChanged,
            self.destination.textChanged,
            self.custom.textChanged,
            self.move_mode.toggled,
            self.keep_structure.toggled,
            self.policy.currentIndexChanged,
        ):
            signal.connect(self.schedule_refresh)
        for box in self.presets.values():
            box.toggled.connect(self.schedule_refresh)

    def _folder_row(self, edit: QLineEdit, title: str) -> QHBoxLayout:
        button = QPushButton("Choose…", self)

        def browse() -> None:
            folder = QFileDialog.getExistingDirectory(self, title, edit.text())
            if folder:
                edit.setText(folder)

        button.clicked.connect(browse)
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        row.addWidget(button)
        return row

    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        source = os.path.expanduser(self.source.text().strip())
        destination = os.path.expanduser(self.destination.text().strip())
        if not source or not os.path.isdir(source):
            raise ValueError("Choose the folder to sort files from.")
        if not destination:
            raise ValueError("Choose the folder to move the files into.")
        extensions: list[str] = []
        for label, box in self.presets.items():
            if box.isChecked():
                extensions.extend(EXTENSION_PRESETS[label])
        extensions.extend(parse_extensions(self.custom.text()))
        if not extensions:
            raise ValueError("Choose at least one file type.")
        kind = OpKind.MOVE if self.move_mode.isChecked() else OpKind.COPY
        keep = self.keep_structure.isChecked()
        policy = ConflictPolicy(self.policy.currentData())
        self.verb = "moved" if kind is OpKind.MOVE else "copied"

        def job() -> tuple[list[PreviewRow], Any]:
            ops = plan_sort(
                source, destination, extensions, kind=kind, keep_structure=keep, policy=policy
            )
            rows = [
                row_from_op(
                    op, os.path.relpath(op.src, source), os.path.relpath(op.dst, destination)
                )
                for op in ops
            ]
            return rows, ops

        return job

    def _on_planned(self, token: int, result: tuple[list[PreviewRow], Any]) -> None:
        super()._on_planned(token, result)
        if token != self._token:
            return
        rows, ops = result
        counts = count_by_extension(op for op in ops if isinstance(op, PlannedOp))
        if counts:
            by_type = " · ".join(f"{ext}: {n:,}" for ext, n in counts.most_common(8))
            self.summary.setText(f"{summarize(rows, self.verb)}\n{by_type}")

    def apply(self, payload: Any) -> None:
        settings = self.host.settings
        settings.remember("sort-source", self.source.text().strip())
        settings.remember("sort-destination", self.destination.text().strip())
        title = "Sort files" if self.move_mode.isChecked() else "Copy files by type"
        self.host.run_file_operation(payload, title, keep_in_library=True)
