"""Tools ▸ Find Duplicates…: group likely duplicates, suggest the best copy to keep, and move
the others to a folder (undoable) or to the Trash."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from ...core.duplicates import PRESETS, DuplicateGroup, DuplicateOptions, find_duplicates
from ...core.fileops import ConflictPolicy, OpKind, plan
from ...core.scanner import is_under
from ...core.track import Field, Track
from .. import formatting
from ..workers import TaskContext
from .base import ScopeChooser, ToolHost

TRASH_NAME = "Recycle Bin" if os.name == "nt" else "Trash"
_TRACK_ROLE = Qt.ItemDataRole.UserRole + 1


def _root_of(path: str, roots: list[str]) -> str | None:
    """The innermost library root that contains *path*."""
    return next((r for r in sorted(roots, key=len, reverse=True) if is_under(path, [r])), None)


class DuplicatesDialog(QDialog):
    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.host = host
        self.setWindowTitle("Find Duplicates")
        self.resize(980, 640)
        self._selected = host.selected_tracks()
        self._all = host.all_tracks()
        self._token = 0
        self._groups: int | None = None  # None until the first search
        self._skipped = 0

        self.scope = ScopeChooser(
            len(self._selected), len(self._all), prefer_selection=False, parent=self
        )
        self.preset = QComboBox(self)
        for label, fields in PRESETS:
            self.preset.addItem(label, fields)
        self.punctuation = QCheckBox("Ignore case, accents and punctuation", self)
        self.featuring = QCheckBox("Ignore “feat.” credits", self)
        self.versions = QCheckBox("Ignore “Remastered”, “Deluxe”, “Explicit”…", self)
        for box in (self.punctuation, self.featuring, self.versions):
            box.setChecked(True)
        self.tolerance = QSpinBox(self)
        self.tolerance.setRange(0, 60)
        self.tolerance.setValue(3)
        self.tolerance.setSuffix(" s")
        self.tolerance.setSpecialValueText("Ignore length")
        self.tolerance.setToolTip("Only match tracks whose lengths differ by at most this much.")
        find = QPushButton("Find Duplicates", self)
        find.setDefault(True)
        find.clicked.connect(self.search)

        options = QFormLayout()
        options.addRow("Search", self.scope)
        match_row = QHBoxLayout()
        match_row.addWidget(self.preset)
        match_row.addWidget(QLabel("Length within", self))
        match_row.addWidget(self.tolerance)
        match_row.addStretch(1)
        match_row.addWidget(find)
        options.addRow("Match", match_row)
        flags = QHBoxLayout()
        for box in (self.punctuation, self.featuring, self.versions):
            flags.addWidget(box)
        flags.addStretch(1)
        options.addRow("", flags)

        self.tree = QTreeWidget(self)
        self.tree.setHeaderLabels(
            ["Title", "Artist", "Album", "Format", "Bitrate", "Time", "Size", "Location"]
        )
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        header = self.tree.header()
        header.setStretchLastSection(True)
        for col, width in enumerate((240, 160, 160, 70, 80, 60, 80)):
            header.resizeSection(col, width)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.tree.itemChanged.connect(self._update_summary)

        self.summary = QLabel(
            "Choose what counts as a duplicate, then press Find Duplicates.", self
        )
        self.summary.setWordWrap(True)
        suggest = QPushButton("Check Suggested", self)
        suggest.setToolTip("Check every copy except the best one in each group")
        suggest.clicked.connect(self._check_suggested)
        clear = QPushButton("Uncheck All", self)
        clear.clicked.connect(lambda: self._set_all(False))
        self.move_button = QPushButton("Move Checked to Folder…", self)
        self.move_button.clicked.connect(self._move_checked)
        self.trash_button = QPushButton(f"Move Checked to {TRASH_NAME}", self)
        self.trash_button.clicked.connect(self._trash_checked)
        close = QPushButton("Close", self)
        close.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        for b in (suggest, clear):
            buttons.addWidget(b)
        buttons.addStretch(1)
        for b in (self.move_button, self.trash_button, close):
            buttons.addWidget(b)

        layout = QVBoxLayout(self)
        layout.addLayout(options)
        layout.addWidget(self.tree, 1)
        layout.addWidget(self.summary)
        layout.addLayout(buttons)
        self._update_summary()

    # ------------------------------------------------------------------- search
    def search(self) -> None:
        tracks = list(self._selected if self.scope.use_selection() else self._all)
        fields: tuple[Field, ...] = tuple(self.preset.currentData())
        opts = DuplicateOptions(
            fields=fields,
            ignore_punctuation=self.punctuation.isChecked(),
            ignore_featuring=self.featuring.isChecked(),
            ignore_version_tags=self.versions.isChecked(),
            duration_tolerance=float(self.tolerance.value()),
        )
        self._token += 1
        token = self._token
        self.summary.setText(f"Comparing {formatting.count(len(tracks), 'track')}…")
        self.tree.clear()

        def job(ctx: TaskContext) -> tuple[list[DuplicateGroup], int]:
            return find_duplicates(tracks, opts)

        self.host.tasks.run(
            job,
            title="Finding duplicates",
            on_result=lambda result: self._on_found(token, result),
        )

    def _on_found(self, token: int, result: tuple[list[DuplicateGroup], int]) -> None:
        if token == self._token:
            self._show(*result)

    def _show(self, groups: list[DuplicateGroup], skipped: int) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        bold = self.tree.font()
        bold.setBold(True)
        roots = self.host.library_roots()
        for group in groups:
            best = group.best
            parent = QTreeWidgetItem(
                [f"{best.tag(Field.TITLE) or best.filename}", best.tag(Field.ARTIST)]
            )
            parent.setFirstColumnSpanned(False)
            parent.setText(2, f"{len(group.tracks)} copies")
            parent.setFont(0, bold)
            parent.setFlags(parent.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            for track in group.tracks:
                item = QTreeWidgetItem(
                    [
                        track.tag(Field.TITLE) or track.filename,
                        track.tag(Field.ARTIST),
                        track.tag(Field.ALBUM),
                        track.format,
                        formatting.bitrate(track.bitrate),
                        formatting.duration(track.duration) if track.duration else "",
                        formatting.size(track.size),
                        self._location(track.path, roots),
                    ]
                )
                item.setData(0, _TRACK_ROLE, track)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                keep = track is best
                item.setCheckState(0, Qt.CheckState.Unchecked if keep else Qt.CheckState.Checked)
                item.setToolTip(7, track.path)
                if keep:
                    item.setToolTip(0, "Suggested to keep: the best quality copy")
                    for col in range(8):
                        item.setFont(col, bold)
                parent.addChild(item)
            self.tree.addTopLevelItem(parent)
            parent.setExpanded(True)
        self.tree.blockSignals(False)
        self._groups = len(groups)
        self._skipped = skipped
        self._update_summary()

    @staticmethod
    def _location(path: str, roots: list[str]) -> str:
        """Where a copy is, relative to its library root (the full path is the tooltip)."""
        root = _root_of(path, roots)
        return os.path.relpath(path, root) if root else path

    # ------------------------------------------------------------------ checks
    def _items(self) -> list[QTreeWidgetItem]:
        items: list[QTreeWidgetItem] = []
        it = QTreeWidgetItemIterator(self.tree)
        while (item := it.value()) is not None:
            if item.data(0, _TRACK_ROLE) is not None:
                items.append(item)
            it += 1
        return items

    def checked_tracks(self) -> list[Track]:
        return [
            item.data(0, _TRACK_ROLE)
            for item in self._items()
            if item.checkState(0) == Qt.CheckState.Checked
        ]

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.tree.blockSignals(True)
        for item in self._items():
            item.setCheckState(0, state)
        self.tree.blockSignals(False)
        self._update_summary()

    def _check_suggested(self) -> None:
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(i)
            if parent is None:
                continue
            for j in range(parent.childCount()):
                child = parent.child(j)
                if child is not None:
                    state = Qt.CheckState.Unchecked if j == 0 else Qt.CheckState.Checked
                    child.setCheckState(0, state)
        self.tree.blockSignals(False)
        self._update_summary()

    def _fully_checked_groups(self) -> int:
        count = 0
        for i in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(i)
            if parent is None or not parent.childCount():
                continue
            children = [parent.child(j) for j in range(parent.childCount())]
            if all(c is not None and c.checkState(0) == Qt.CheckState.Checked for c in children):
                count += 1
        return count

    def _update_summary(self, *_: object) -> None:
        checked = self.checked_tracks()
        groups = self._groups
        if groups is None:
            self.move_button.setEnabled(False)
            self.trash_button.setEnabled(False)
            return
        size = sum(t.size for t in checked)
        text = f"{formatting.count(groups, 'group')} of duplicates"
        if groups:
            text += f" · {formatting.count(len(checked), 'file')} checked ({formatting.size(size)})"
        skipped = self._skipped
        if skipped:
            text += f" · {skipped:,} tracks without the compared tags were not checked"
        self.summary.setText(text)
        self.move_button.setEnabled(bool(checked))
        self.trash_button.setEnabled(bool(checked))

    def _confirm_whole_groups(self) -> bool:
        whole = self._fully_checked_groups()
        if not whole:
            return True
        answer = QMessageBox.warning(
            self,
            "Every Copy Checked",
            f"In {formatting.count(whole, 'group')}, every copy is checked, so no copy of "
            "those songs would stay in your library. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    # ----------------------------------------------------------------- actions
    def _move_checked(self) -> None:
        tracks = self.checked_tracks()
        if not tracks or not self._confirm_whole_groups():
            return
        roots = [r for r in self.host.library_roots() if os.path.isdir(r)]
        start = os.path.dirname(roots[0]) if roots else ""
        destination = QFileDialog.getExistingDirectory(self, "Move Duplicates To", start)
        if not destination:
            return
        if is_under(destination, roots):
            QMessageBox.warning(
                self,
                "Choose Another Folder",
                "That folder is inside your library, so the duplicates would still be part of "
                "it. Choose a folder outside the library.",
            )
            return
        pairs = []
        for track in tracks:
            root = _root_of(track.path, roots)
            relative = os.path.relpath(track.path, root) if root else track.filename
            pairs.append((track.path, os.path.join(destination, relative)))
        ops = plan(pairs, OpKind.MOVE, ConflictPolicy.NUMBER)
        self.host.run_file_operation(
            ops, "Move duplicates", keep_in_library=False, remove_empty_dirs=True
        )
        self.accept()

    def _trash_checked(self) -> None:
        tracks = self.checked_tracks()
        if not tracks or not self._confirm_whole_groups():
            return
        self.host.move_to_trash(tracks)
        self.accept()
