"""The library table model.

Filtering and sorting happen in Python on plain lists (a ``QSortFilterProxyModel`` would call
back into Python for every comparison, which is slow for large libraries). Sorting is a
layout change that keeps the selection; filtering resets the model and the view restores the
selection by path (see :class:`~music_tag_editor.ui.library_view.LibraryView`).
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QMimeData,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QApplication

from ..core.query import Query, parse_query
from ..core.track import Field, Track, fold
from . import formatting, icons

TrackRole = Qt.ItemDataRole.UserRole + 1

_LEADING_INT = re.compile(r"\s*(\d+)")
_YEAR = re.compile(r"\s*(\d{4})")
_DIGITS = re.compile(r"(\d+)")
AnyIndex = QModelIndex | QPersistentModelIndex

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_CENTER = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def natural_key(text: str) -> list[str | int]:
    """Sort key that orders ``Track 2`` before ``Track 10`` (case- and accent-insensitive)."""
    parts: list[str | int] = []
    for i, part in enumerate(_DIGITS.split(text)):
        parts.append(int(part) if i % 2 else fold(part))
    return parts


def _int(text: str) -> int:
    m = _LEADING_INT.match(text)
    return int(m.group(1)) if m else -1


def _album_order(t: Track) -> tuple[str, int, int, str]:
    """Album, then disc and track: the order an album plays in."""
    tags = t.tags
    return (
        fold(tags.get(Field.ALBUM, "")),
        _int(tags.get(Field.DISC, "")),
        _int(tags.get(Field.TRACK, "")),
        fold(t.filename),
    )


def _library_order(t: Track) -> tuple[str, str, int, int, str]:
    """Album artist (or artist), then album order: how tracks are ordered among equals."""
    tags = t.tags
    return (fold(tags.get(Field.ALBUMARTIST) or tags.get(Field.ARTIST, "")), *_album_order(t))


def title_or_stem(t: Track) -> str:
    """The title, or the file name without extension for untitled files."""
    return t.tags.get(Field.TITLE) or t.stem


def _year(t: Track) -> str:
    date = t.tags.get(Field.DATE, "")
    m = _YEAR.match(date)
    return m.group(1) if m else date


def _tag(f: Field) -> Callable[[Track], str]:
    return lambda t: t.tags.get(f, "")


def _folded(f: Field) -> Callable[[Track], str]:
    return lambda t: fold(t.tags.get(f, ""))


def _number(f: Field) -> Callable[[Track], int]:
    return lambda t: _int(t.tags.get(f, ""))


@dataclass(frozen=True, slots=True)
class Column:
    key: str
    title: str
    display: Callable[[Track], str]
    #: The primary sort key; only this part is reversed by a descending sort.
    sort_key: Callable[[Track], Any]
    width: int
    align: Qt.AlignmentFlag = _LEFT
    visible: bool = True  # by default
    #: Order among equal sort keys, always ascending (so albums keep their track order).
    then: Callable[[Track], Any] = _library_order


def _modified(t: Track) -> str:
    if not t.mtime_ns:
        return ""
    return datetime.fromtimestamp(t.mtime_ns / 1e9).strftime("%Y-%m-%d %H:%M")


COLUMNS: tuple[Column, ...] = (
    Column(
        "title",
        "Title",
        title_or_stem,
        lambda t: fold(title_or_stem(t)),
        width=210,
        then=lambda t: (fold(t.tags.get(Field.ARTIST, "")), *_album_order(t)),
    ),
    Column(
        "artist", "Artist", _tag(Field.ARTIST), _folded(Field.ARTIST), width=150, then=_album_order
    ),
    Column(
        "album",
        "Album",
        _tag(Field.ALBUM),
        _folded(Field.ALBUM),
        width=170,
        then=lambda t: _library_order(t)[:1] + _album_order(t)[1:],
    ),
    Column(
        "albumartist",
        "Album Artist",
        _tag(Field.ALBUMARTIST),
        _folded(Field.ALBUMARTIST),
        width=160,
        visible=False,
        then=_album_order,
    ),
    Column("track", "Track", _tag(Field.TRACK), _number(Field.TRACK), width=50, align=_CENTER),
    Column(
        "disc",
        "Disc",
        _tag(Field.DISC),
        _number(Field.DISC),
        width=50,
        align=_CENTER,
        visible=False,
    ),
    Column("year", "Year", _year, _tag(Field.DATE), width=54, align=_CENTER),
    Column("genre", "Genre", _tag(Field.GENRE), _folded(Field.GENRE), width=100),
    Column(
        "composer",
        "Composer",
        _tag(Field.COMPOSER),
        _folded(Field.COMPOSER),
        width=150,
        visible=False,
    ),
    Column(
        "bpm", "BPM", _tag(Field.BPM), _number(Field.BPM), width=54, align=_CENTER, visible=False
    ),
    Column(
        "comment",
        "Comment",
        lambda t: t.tags.get(Field.COMMENT, "").replace("\n", " "),
        _folded(Field.COMMENT),
        width=180,
        visible=False,
    ),
    Column(
        "duration",
        "Time",
        lambda t: formatting.duration(t.duration) if t.duration else "",
        lambda t: t.duration,
        width=52,
        align=_RIGHT,
    ),
    Column("format", "Format", lambda t: t.format, lambda t: t.format, width=60, align=_CENTER),
    Column(
        "bitrate",
        "Bitrate",
        lambda t: formatting.bitrate(t.bitrate),
        lambda t: t.bitrate,
        width=80,
        align=_RIGHT,
        visible=False,
    ),
    Column(
        "samplerate",
        "Sample Rate",
        lambda t: formatting.sample_rate(t.sample_rate),
        lambda t: (t.sample_rate, t.bit_depth),
        width=96,
        align=_RIGHT,
        visible=False,
    ),
    Column(
        "size",
        "Size",
        lambda t: formatting.size(t.size),
        lambda t: t.size,
        width=80,
        align=_RIGHT,
        visible=False,
    ),
    Column(
        "art",
        "Artwork",
        lambda t: "Yes" if t.has_art else "",
        lambda t: t.has_art,
        width=70,
        visible=False,
    ),
    Column(
        "filename",
        "Filename",
        lambda t: t.filename,
        lambda t: natural_key(t.filename),
        width=100,  # the last column: it takes the remaining width
        then=lambda t: natural_key(t.folder),
    ),
    Column(
        "folder",
        "Folder",
        lambda t: t.folder,
        lambda t: natural_key(t.folder),
        width=260,
        visible=False,
        then=lambda t: natural_key(t.filename),
    ),
    Column("modified", "Modified", _modified, lambda t: t.mtime_ns, width=130, visible=False),
)

COLUMN_INDEX = {c.key: i for i, c in enumerate(COLUMNS)}


@cache
def _italic() -> QFont:
    # Only the italic property is set, so the view's own font supplies everything else.
    font = QFont()
    font.setItalic(True)
    return font


class LibraryModel(QAbstractTableModel):
    """All tracks of the library, the subset that matches the search, in display order."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._all: dict[str, Track] = {}
        self._path_keys: dict[str, list[str | int]] = {}  # natural order when unsorted
        # (primary, secondary) sort keys of the current sort column, by path: computing them is
        # most of the cost of sorting, and scans re-sort often.
        self._sort_keys: dict[str, tuple[Any, Any]] = {}
        self._rows: list[Track] = []
        self._row_index: dict[str, int] | None = None
        self._query = Query()
        self._sort_column = -1
        self._sort_order = Qt.SortOrder.AscendingOrder
        self._resort_timer = QTimer(self)
        self._resort_timer.setSingleShot(True)
        self._resort_timer.timeout.connect(self._resort)

    # ------------------------------------------------------------- Qt model API
    def rowCount(self, parent: AnyIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: AnyIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(COLUMNS)

    def data(self, index: AnyIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        track = self._rows[index.row()]
        column = COLUMNS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return column.display(track)
        if role == TrackRole:
            return track
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(column.align)
        untitled = column.key == "title" and not track.tags.get(Field.TITLE)
        if role == Qt.ItemDataRole.ToolTipRole:
            if track.error:
                return f"This file could not be read:\n{track.error}"
            if untitled:
                return "This file has no title tag; its file name is shown instead."
            if column.key == "year":
                date = track.tags.get(Field.DATE, "")
                return date if date != column.display(track) else None
            if column.key in ("folder", "filename", "comment"):
                return column.display(track) or None
            return None
        if role == Qt.ItemDataRole.DecorationRole and track.error and column.key == "title":
            return icons.icon("warning")
        if role == Qt.ItemDataRole.ForegroundRole and (track.error or untitled):
            return QApplication.palette().color(QPalette.ColorRole.PlaceholderText)
        if role == Qt.ItemDataRole.FontRole and untitled:
            return _italic()
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if orientation != Qt.Orientation.Horizontal or not 0 <= section < len(COLUMNS):
            return None
        column = COLUMNS[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return column.title
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(column.align)
        return None

    def flags(self, index: AnyIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return (
            Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDragEnabled
        )

    def mimeTypes(self) -> list[str]:
        return ["text/uri-list"]

    def mimeData(self, indexes: Sequence[QModelIndex]) -> QMimeData:
        rows = sorted({i.row() for i in indexes})
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(self._rows[r].path) for r in rows])
        return mime

    def supportedDragActions(self) -> Qt.DropAction:
        return Qt.DropAction.CopyAction

    # --------------------------------------------------------------------- access
    def track_at(self, row: int) -> Track:
        return self._rows[row]

    def row_of(self, path: str) -> int | None:
        if self._row_index is None:
            self._row_index = {t.path: i for i, t in enumerate(self._rows)}
        return self._row_index.get(path)

    def track_for(self, path: str) -> Track | None:
        return self._all.get(path)

    def all_tracks(self) -> list[Track]:
        """Every track (also those the search hides), in the table's order.

        Tools work through them in this order (e.g. numbering tracks), so it must not depend on
        the order in which the scanner's reader threads happened to finish.
        """
        return self._sorted(list(self._all.values()))

    def paths(self) -> list[str]:
        """Every track's path, in no particular order (cheaper than :meth:`all_tracks`)."""
        return list(self._all)

    def visible_tracks(self) -> list[Track]:
        return list(self._rows)

    def total_count(self) -> int:
        return len(self._all)

    def is_filtered(self) -> bool:
        return bool(self._query)

    @property
    def query(self) -> Query:
        return self._query

    # ------------------------------------------------------------------ mutation
    def clear(self) -> None:
        self.beginResetModel()
        self._all.clear()
        self._path_keys.clear()
        self._sort_keys.clear()
        self._rows = []
        self._row_index = None
        self.endResetModel()

    def add_tracks(self, tracks: Iterable[Track]) -> None:
        """Add new tracks (appended, then re-sorted shortly) or replace known ones in place."""
        fresh: list[Track] = []
        replaced: list[Track] = []
        for track in tracks:
            if track.path in self._all:
                replaced.append(track)
                continue
            self._all[track.path] = track
            if self._query.matches(track):
                fresh.append(track)
        if replaced:
            self.update_tracks(replaced)
        if fresh:
            fresh = self._sorted(fresh)  # an ordered run makes the merge below cheap
            first = len(self._rows)
            self.beginInsertRows(QModelIndex(), first, first + len(fresh) - 1)
            self._rows.extend(fresh)
            if self._row_index is not None:
                for i, t in enumerate(fresh, start=first):
                    self._row_index[t.path] = i
            self.endInsertRows()
            if first and not self._resort_timer.isActive():
                # Batches from a scan arrive quickly: coalesce the re-sorts.
                self._resort_timer.start(150 if len(self._rows) < 20_000 else 1000)

    def flush(self) -> None:
        """Apply a pending re-sort now (end of a scan)."""
        if self._resort_timer.isActive():
            self._resort_timer.stop()
            self._resort()

    def update_tracks(self, tracks: Iterable[Track]) -> None:
        """Replace tracks (same path) and repaint their rows; rows keep their position."""
        rows: list[int] = []
        for track in tracks:
            if track.path not in self._all:
                continue
            self._all[track.path] = track
            self._sort_keys.pop(track.path, None)
            row = self.row_of(track.path)
            if row is not None:
                self._rows[row] = track
                rows.append(row)
        self._emit_rows_changed(rows)

    def relocate(self, pairs: Iterable[tuple[str, str]], fresh: Iterable[Track] = ()) -> None:
        """Follow files that were renamed or moved; *fresh* may carry re-read tracks."""
        moves = {old: new for old, new in pairs if old != new and old in self._all}
        if not moves:
            self.update_tracks(fresh)
            return
        updated = {t.path: t for t in fresh}
        new_all: dict[str, Track] = {}
        for path, track in self._all.items():
            new_path = moves.get(path)
            if new_path is None:
                new_all[path] = track
                continue
            moved = updated.get(new_path) or dataclasses.replace(track, path=new_path)
            moved.invalidate()
            new_all[new_path] = moved
            self._path_keys.pop(path, None)
            self._sort_keys.pop(path, None)
        self._all = new_all
        rows: list[int] = []
        for row, track in enumerate(self._rows):
            if track.path in moves:
                self._rows[row] = new_all[moves[track.path]]
                rows.append(row)
        self._row_index = None
        self._emit_rows_changed(rows)
        rest = [t for p, t in updated.items() if p not in moves.values()]
        if rest:
            self.update_tracks(rest)

    def remove_paths(self, paths: Iterable[str]) -> None:
        doomed = {p for p in paths if p in self._all}
        if not doomed:
            return
        for path in doomed:
            del self._all[path]
            self._path_keys.pop(path, None)
            self._sort_keys.pop(path, None)
        rows = sorted((r for r in (self.row_of(p) for p in doomed) if r is not None), reverse=True)
        # Remove contiguous runs from the bottom up.
        i = 0
        while i < len(rows):
            last = rows[i]
            first = last
            while i + 1 < len(rows) and rows[i + 1] == first - 1:
                i += 1
                first = rows[i]
            self.beginRemoveRows(QModelIndex(), first, last)
            del self._rows[first : last + 1]
            self._row_index = None
            self.endRemoveRows()
            i += 1

    def _emit_rows_changed(self, rows: list[int]) -> None:
        if rows:
            last_column = len(COLUMNS) - 1
            self.dataChanged.emit(self.index(min(rows), 0), self.index(max(rows), last_column))

    # ---------------------------------------------------------------- filtering
    def set_query(self, text: str) -> None:
        query = parse_query(text)
        if query.text.strip() == self._query.text.strip():
            return
        self._query = query
        self.beginResetModel()
        rows = (
            [t for t in self._all.values() if query.matches(t)]
            if query
            else list(self._all.values())
        )
        self._rows = self._sorted(rows)
        self._row_index = None
        self.endResetModel()

    # ------------------------------------------------------------------ sorting
    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        column = column if 0 <= column < len(COLUMNS) else -1
        if column != self._sort_column:
            self._sort_keys.clear()
        self._sort_column = column
        self._sort_order = order
        self._resort_timer.stop()
        self._resort()

    def sort_state(self) -> tuple[int, Qt.SortOrder]:
        return self._sort_column, self._sort_order

    def _sorted(self, rows: list[Track]) -> list[Track]:
        if self._sort_column < 0:
            keys = self._path_keys

            def path_key(t: Track) -> list[str | int]:
                key = keys.get(t.path)
                if key is None:
                    key = keys[t.path] = natural_key(t.path)
                return key

            return sorted(rows, key=path_key)
        column = COLUMNS[self._sort_column]
        cached = self._sort_keys
        for track in rows:
            if track.path not in cached:
                cached[track.path] = (column.sort_key(track), column.then(track))
        # Two stable passes: the secondary order stays ascending when the primary is reversed.
        ordered = sorted(rows, key=lambda t: cached[t.path][1])
        ordered.sort(
            key=lambda t: cached[t.path][0],
            reverse=self._sort_order == Qt.SortOrder.DescendingOrder,
        )
        return ordered

    def _resort(self) -> None:
        if len(self._rows) < 2:
            return
        new_rows = self._sorted(self._rows)
        self.layoutAboutToBeChanged.emit()
        old_rows = self._rows
        new_pos = {t.path: i for i, t in enumerate(new_rows)}
        persistent = self.persistentIndexList()
        moved = []
        for idx in persistent:
            row = new_pos.get(old_rows[idx.row()].path) if 0 <= idx.row() < len(old_rows) else None
            moved.append(QModelIndex() if row is None else self.createIndex(row, idx.column()))
        self._rows = new_rows
        self._row_index = new_pos
        self.changePersistentIndexList(persistent, moved)
        self.layoutChanged.emit()

    # ------------------------------------------------------------------ summaries
    def values_for(self, field: Field) -> list[str]:
        """Distinct non-empty values of *field* across the library (for completers)."""
        seen: dict[str, str] = {}
        for track in self._all.values():
            value = track.tags.get(field)
            if value:
                seen.setdefault(fold(value), value)
        return sorted(seen.values(), key=fold)
