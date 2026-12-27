"""The track table: fast fixed-height rows, a column chooser, and a selection that survives
searching (the model resets on every search; rows are re-selected by path)."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QByteArray, QItemSelection, QItemSelectionModel, QPoint, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QMenu, QTableView, QWidget

from ..core.track import Track
from .library_model import COLUMNS, LibraryModel


class LibraryView(QTableView):
    #: The set of selected tracks changed (also after the model re-selected rows).
    selection_changed = Signal()
    #: A row was activated (double-click / Enter) – play it.
    track_activated = Signal(object)
    context_menu_requested = Signal(QPoint)

    def __init__(self, model: LibraryModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = model
        self._saved_paths: list[str] = []
        self._saved_current: str | None = None
        self._restoring = False
        self.setModel(model)

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setCornerButtonEnabled(False)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context_menu_requested)

        vheader = self.verticalHeader()
        vheader.setVisible(False)
        vheader.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        vheader.setDefaultSectionSize(self.fontMetrics().height() + 8)

        header = self.horizontalHeader()
        header.setSectionsMovable(True)
        header.setHighlightSections(False)
        header.setStretchLastSection(True)
        header.setSortIndicatorClearable(True)
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._header_menu)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.apply_default_columns()
        self.setSortingEnabled(True)

        model.modelAboutToBeReset.connect(self._remember_selection)
        model.modelReset.connect(self._restore_selection)
        model.layoutChanged.connect(self._after_layout_change)
        sel = self.selectionModel()
        sel.selectionChanged.connect(self._on_selection_changed)
        self.doubleClicked.connect(
            lambda index: self.track_activated.emit(model.track_at(index.row()))
        )

    # ------------------------------------------------------------------ columns
    def apply_default_columns(self) -> None:
        header = self.horizontalHeader()
        for i, column in enumerate(COLUMNS):
            header.setSectionHidden(i, not column.visible)
            header.resizeSection(i, column.width)

    def _header_menu(self, pos: QPoint) -> None:
        header = self.horizontalHeader()
        menu = QMenu(self)
        for i, column in enumerate(COLUMNS):
            action = QAction(column.title, menu)
            action.setCheckable(True)
            action.setChecked(not header.isSectionHidden(i))
            visible_count = sum(not header.isSectionHidden(j) for j in range(len(COLUMNS)))
            action.setEnabled(header.isSectionHidden(i) or visible_count > 1)
            action.toggled.connect(lambda on, i=i: self._set_column_visible(i, on))
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction("Reset Columns", self._reset_columns)
        menu.exec(header.mapToGlobal(pos))

    def _set_column_visible(self, index: int, visible: bool) -> None:
        header = self.horizontalHeader()
        header.setSectionHidden(index, not visible)
        if visible and header.sectionSize(index) < 40:
            header.resizeSection(index, COLUMNS[index].width)

    def _reset_columns(self) -> None:
        header = self.horizontalHeader()
        for logical in range(len(COLUMNS)):
            header.moveSection(header.visualIndex(logical), logical)
        self.apply_default_columns()

    def column_menu_actions(self, parent: QMenu) -> None:
        """Fill a View ▸ Columns menu (rebuilt each time it opens)."""
        header = self.horizontalHeader()
        parent.clear()
        for i, column in enumerate(COLUMNS):
            action = parent.addAction(column.title)
            action.setCheckable(True)
            action.setChecked(not header.isSectionHidden(i))
            action.toggled.connect(lambda on, i=i: self._set_column_visible(i, on))
        parent.addSeparator()
        parent.addAction("Reset Columns", self._reset_columns)

    def save_header(self) -> QByteArray:
        return self.horizontalHeader().saveState()

    def restore_header(self, state: QByteArray | None) -> None:
        header = self.horizontalHeader()
        if state is None or not header.restoreState(state) or header.count() != len(COLUMNS):
            self.apply_default_columns()
            header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        if all(header.isSectionHidden(i) for i in range(len(COLUMNS))):
            self.apply_default_columns()

    # ---------------------------------------------------------------- selection
    def selected_rows(self) -> list[int]:
        rows: set[int] = set()
        selection = self.selectionModel().selection()
        for i in range(selection.count()):
            selection_range = selection.at(i)
            rows.update(range(selection_range.top(), selection_range.bottom() + 1))
        return sorted(rows)

    def selected_tracks(self) -> list[Track]:
        model = self._model
        return [model.track_at(r) for r in self.selected_rows()]

    def selected_paths(self) -> list[str]:
        return [t.path for t in self.selected_tracks()]

    def current_track(self) -> Track | None:
        index = self.currentIndex()
        return self._model.track_at(index.row()) if index.isValid() else None

    def select_paths(self, paths: Iterable[str], current: str | None = None) -> None:
        """Select the rows of *paths* (those currently visible) and scroll to *current*."""
        model = self._model
        rows = sorted(r for r in (model.row_of(p) for p in paths) if r is not None)
        selection = QItemSelection()
        last_column = model.columnCount() - 1
        i = 0
        while i < len(rows):
            start = end = rows[i]
            while i + 1 < len(rows) and rows[i + 1] == end + 1:
                i += 1
                end = rows[i]
            selection.select(model.index(start, 0), model.index(end, last_column))
            i += 1
        sel = self.selectionModel()
        flags = (
            QItemSelectionModel.SelectionFlag.ClearAndSelect
            | QItemSelectionModel.SelectionFlag.Rows
        )
        self._restoring = True
        try:
            sel.select(selection, flags)
            current_row = model.row_of(current) if current else (rows[0] if rows else None)
            if current_row is not None:
                index = model.index(current_row, max(0, self.horizontalHeader().logicalIndexAt(0)))
                sel.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)
        finally:
            self._restoring = False
        self.selection_changed.emit()

    def _remember_selection(self) -> None:
        self._saved_paths = self.selected_paths()
        current = self.current_track()
        self._saved_current = current.path if current else None

    def _restore_selection(self) -> None:
        if self._saved_paths:
            self.select_paths(self._saved_paths, self._saved_current)
        else:
            self.selection_changed.emit()

    def _after_layout_change(self) -> None:
        index = self.currentIndex()
        if index.isValid():
            self.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)

    def _on_selection_changed(self) -> None:
        if not self._restoring:
            self.selection_changed.emit()

    # -------------------------------------------------------------------- keys
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            track = self.current_track()
            if track is not None:
                self.track_activated.emit(track)
                return
        super().keyPressEvent(event)
