"""The library table: what the model does when files are added, searched for, removed, moved or
re-read; how it sorts; how untitled and unreadable files look; and a selection that survives
searching and sorting."""

from __future__ import annotations

import os
import random
from typing import TYPE_CHECKING, Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from music_tag_editor.core.track import Field, Track
from music_tag_editor.ui.library_model import COLUMN_INDEX, COLUMNS, LibraryModel
from music_tag_editor.ui.library_view import LibraryView

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot

pytestmark = pytest.mark.ui

ROOT = os.path.abspath(os.path.join(os.sep, "Music"))
ASCENDING = Qt.SortOrder.AscendingOrder
DESCENDING = Qt.SortOrder.DescendingOrder
Role = Qt.ItemDataRole


def p(name: str) -> str:
    """An absolute path inside the (imaginary) library: ``p("Album/01.mp3")``."""
    return os.path.join(ROOT, *name.split("/"))


def track(name: str, **tags: str) -> Track:
    return Track(path=p(name), format="MP3", tags={Field(k): v for k, v in tags.items()})


def names(model: LibraryModel) -> list[str]:
    """The rows, as paths relative to the library without the extension."""
    return [
        os.path.splitext(os.path.relpath(model.track_at(r).path, ROOT))[0].replace(os.sep, "/")
        for r in range(model.rowCount())
    ]


def cell(model: LibraryModel, name: str, column: str, role: int = Role.DisplayRole) -> Any:
    row = model.row_of(p(name))
    assert row is not None, f"{name} is not shown"
    return model.data(model.index(row, COLUMN_INDEX[column]), role)


# ----------------------------------------------------------------------- the model
def test_new_files_appear_in_natural_file_name_order(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks([track(f"Track {n}.mp3") for n in (10, 2, 1)])
    assert names(model) == ["Track 1", "Track 2", "Track 10"]

    # Later batches (a scan delivers several) are appended at once and sorted in shortly after.
    with qtbot.waitSignal(model.layoutChanged, timeout=2000):
        model.add_tracks([track("track 11.mp3"), track("Track 3.mp3")])
        assert names(model) == ["Track 1", "Track 2", "Track 10", "Track 3", "track 11"]
    assert names(model) == ["Track 1", "Track 2", "Track 3", "Track 10", "track 11"]
    assert model.total_count() == 5

    # A file the model already has is replaced in place, not added again.
    inserted: list[object] = []
    model.rowsInserted.connect(lambda *args: inserted.append(args))
    with qtbot.waitSignal(model.dataChanged) as changed:
        model.add_tracks([track("Track 2.mp3", title="Two")])
    assert not inserted
    assert changed.args is not None and changed.args[0].row() == 1
    assert cell(model, "Track 2.mp3", "title") == "Two"
    assert model.rowCount() == model.total_count() == 5


def test_searching_hides_rows_but_keeps_every_track(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks(
        [
            track("a.mp3", artist="Alpha", title="One"),
            track("b.mp3", artist="Beta", title="Two"),
            track("c.mp3", artist="Älpha", title="Three"),
            track("d.mp3", artist="Gamma", title="Alpha Song"),
        ]
    )
    with qtbot.waitSignal(model.modelReset):
        model.set_query("artist:alpha")
    assert names(model) == ["a", "c"]  # case and accents don't matter
    assert model.is_filtered()
    assert model.total_count() == 4
    assert [t.path for t in model.visible_tracks()] == [p("a.mp3"), p("c.mp3")]
    assert [t.path for t in model.all_tracks()] == [
        p(n) for n in ("a.mp3", "b.mp3", "c.mp3", "d.mp3")
    ]

    with qtbot.assertNotEmitted(model.modelReset):
        model.set_query("  artist:alpha ")  # the same search: the table is left alone

    # New files that don't match stay hidden until the search changes.
    model.add_tracks([track("e.mp3", artist="Beta")])
    assert model.rowCount() == 2
    assert model.total_count() == 5
    model.set_query("alpha")  # free text: any field or the file name
    assert names(model) == ["a", "c", "d"]
    model.set_query("")
    assert not model.is_filtered()
    assert names(model) == ["a", "b", "c", "d", "e"]


def test_removed_files_lose_their_rows(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks([track(f"{n}.mp3") for n in range(1, 7)])
    removed: list[tuple[int, int]] = []
    model.rowsRemoved.connect(lambda _parent, first, last: removed.append((first, last)))

    model.remove_paths([p("2.mp3"), p("3.mp3"), p("5.mp3"), p("unknown.mp3")])
    assert removed == [(4, 4), (1, 2)]  # contiguous runs, from the bottom up
    assert names(model) == ["1", "4", "6"]
    assert model.row_of(p("6.mp3")) == 2
    assert model.track_for(p("2.mp3")) is None
    assert model.total_count() == 3

    # A file hidden by the search is forgotten too.
    model.set_query("file:6")
    removed.clear()
    model.remove_paths([p("4.mp3")])
    assert not removed
    assert model.total_count() == 2
    model.set_query("")
    assert names(model) == ["1", "6"]


def test_moved_files_keep_their_row_and_can_be_found_by_their_new_name(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks([track("a.mp3", title="A"), track("b.mp3", title="B"), track("c.mp3")])
    model.set_query("zebra")  # fills the tracks' search caches with the old names
    assert model.rowCount() == 0
    model.set_query("")

    with qtbot.waitSignal(model.dataChanged):
        model.relocate([(p("b.mp3"), p("Elsewhere/zebra.mp3")), (p("x.mp3"), p("y.mp3"))])
    assert names(model) == ["a", "Elsewhere/zebra", "c"]  # same row until the next sort
    assert model.track_for(p("b.mp3")) is None
    assert model.track_for(p("y.mp3")) is None
    moved = model.track_for(p("Elsewhere/zebra.mp3"))
    assert moved is not None
    assert moved.tags == {Field.TITLE: "B"}
    assert model.row_of(p("Elsewhere/zebra.mp3")) == 1
    model.set_query("zebra")
    assert names(model) == ["Elsewhere/zebra"]
    model.set_query("")

    # A save that renamed a file brings the re-read track along ...
    fresh = track("c renamed.mp3", title="C")
    model.relocate([(p("c.mp3"), p("c renamed.mp3"))], fresh=[fresh])
    assert model.track_for(p("c renamed.mp3")) is fresh
    # ... and one without renames only refreshes the tags.
    again = track("a.mp3", title="A again")
    model.relocate([], fresh=[again])
    assert model.track_for(p("a.mp3")) is again
    assert cell(model, "a.mp3", "title") == "A again"


def test_re_read_tags_repaint_the_row_where_it_is(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks([track("a.mp3", title="Apple"), track("b.mp3", title="Banana")])
    model.sort(COLUMN_INDEX["title"])

    with qtbot.waitSignal(model.dataChanged) as changed:
        model.update_tracks([track("a.mp3", title="Zucchini"), track("unknown.mp3")])
    assert changed.args is not None
    top_left, bottom_right = changed.args[0], changed.args[1]
    assert (top_left.row(), top_left.column()) == (0, 0)
    assert (bottom_right.row(), bottom_right.column()) == (0, len(COLUMNS) - 1)
    assert cell(model, "a.mp3", "title") == "Zucchini"
    assert names(model) == ["a", "b"]  # rows don't jump while you edit

    with qtbot.assertNotEmitted(model.dataChanged):
        model.update_tracks([track("unknown.mp3", title="?")])


def test_sorting_again_uses_new_tags_and_new_names(qtbot: QtBot) -> None:
    """Sort keys are remembered between sorts, so changes must be noticed."""
    model = LibraryModel()
    model.add_tracks([track("a.mp3", title="Apple"), track("b.mp3", title="Banana")])
    model.sort(COLUMN_INDEX["title"])
    assert names(model) == ["a", "b"]

    model.update_tracks([track("a.mp3", title="Zucchini")])
    model.sort(COLUMN_INDEX["title"])
    assert names(model) == ["b", "a"]

    model.relocate([(p("b.mp3"), p("z.mp3"))], fresh=[track("z.mp3", title="Zebra")])
    model.sort(COLUMN_INDEX["title"])
    assert names(model) == ["z", "a"]  # Zebra < Zucchini
    model.sort(COLUMN_INDEX["title"], DESCENDING)
    assert names(model) == ["a", "z"]
    assert [t.path for t in model.all_tracks()] == [p("a.mp3"), p("z.mp3")]

    model.sort(COLUMN_INDEX["filename"])  # another column: keys are computed afresh
    assert names(model) == ["a", "z"]
    assert sorted(model.paths()) == [p("a.mp3"), p("z.mp3")]


def test_values_for_completion_are_distinct_and_sorted(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks(
        [
            track("1.mp3", genre="rock"),
            track("2.mp3", genre="Rock"),
            track("3.mp3", genre="Électro"),
            track("4.mp3", genre="ambient"),
            track("5.mp3"),
        ]
    )
    assert model.values_for(Field.GENRE) == ["ambient", "Électro", "rock"]


# ---------------------------------------------------------------------------- sorting
ALBUMS = [
    track("Old/10.mp3", artist="Zed", album="Old", date="1999", track="10"),
    track("Old/2.mp3", artist="Zed", album="Old", date="1999", track="2"),
    track("Old/1.mp3", artist="Zed", album="Old", date="1999", track="1"),
    track("Mid/b.mp3", artist="Mid", album="Mid", date="2005", disc="2", track="1"),
    track("Mid/a.mp3", artist="Mid", album="Mid", date="2005", disc="1", track="2"),
    track("Spring/y.mp3", artist="Abba", album="Spring", date="2010-04-01", track="2"),
    track("Spring/z.mp3", artist="Abba", album="Spring", date="2010-04-01", track="1"),
    track("Autumn/2.mp3", artist="Abba", album="Autumn", date="2010-10-01", track="2"),
    track("Autumn/1.mp3", artist="Abba", album="Autumn", date="2010-10-01", track="1"),
]


def test_sorting_by_year_keeps_every_album_in_track_order(qtbot: QtBot) -> None:
    model = LibraryModel()
    view = LibraryView(model)
    qtbot.addWidget(view)
    tracks = list(ALBUMS)
    random.Random(4).shuffle(tracks)
    model.add_tracks(tracks)
    year = COLUMN_INDEX["year"]

    view.sortByColumn(year, DESCENDING)
    assert model.sort_state() == (year, DESCENDING)
    assert names(model) == [
        "Autumn/1",
        "Autumn/2",  # same year as Spring, released later
        "Spring/z",
        "Spring/y",
        "Mid/a",  # disc 1 before disc 2
        "Mid/b",
        "Old/1",
        "Old/2",
        "Old/10",  # track numbers sort as numbers
    ]

    view.sortByColumn(year, ASCENDING)
    assert names(model) == [
        "Old/1",
        "Old/2",
        "Old/10",
        "Mid/a",
        "Mid/b",
        "Spring/z",
        "Spring/y",
        "Autumn/1",
        "Autumn/2",
    ]
    assert [cell(model, "Spring/z.mp3", "year"), cell(model, "Old/1.mp3", "year")] == [
        "2010",
        "1999",
    ]

    # Without a sort column the table goes back to file order.
    model.sort(-1)
    assert names(model) == [
        "Autumn/1",
        "Autumn/2",
        "Mid/a",
        "Mid/b",
        "Old/1",
        "Old/2",
        "Old/10",
        "Spring/y",
        "Spring/z",
    ]


# ------------------------------------------------------------------------ appearance
def test_untitled_files_show_their_file_name_in_italics(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks(
        [
            track("b untitled.mp3"),
            track("x.mp3", title="A titled", date="2001-05-04"),
            track("y.mp3", title="C titled", date="2001"),
            Track(path=p("broken.mp3"), error="Not an audio file"),
        ]
    )
    placeholder = QApplication.palette().color(QPalette.ColorRole.PlaceholderText)

    assert cell(model, "b untitled.mp3", "title") == "b untitled"
    font = cell(model, "b untitled.mp3", "title", Role.FontRole)
    assert isinstance(font, QFont)
    assert font.italic()
    assert cell(model, "b untitled.mp3", "title", Role.ToolTipRole) == (
        "This file has no title tag; its file name is shown instead."
    )
    assert cell(model, "b untitled.mp3", "title", Role.ForegroundRole) == placeholder
    assert cell(model, "b untitled.mp3", "artist", Role.FontRole) is None  # only the title cell

    for role in (Role.FontRole, Role.ToolTipRole, Role.ForegroundRole):
        assert cell(model, "x.mp3", "title", role) is None

    assert cell(model, "broken.mp3", "title", Role.ToolTipRole) == (
        "This file could not be read:\nNot an audio file"
    )
    assert isinstance(cell(model, "broken.mp3", "title", Role.DecorationRole), QIcon)
    assert cell(model, "broken.mp3", "title", Role.ForegroundRole) == placeholder

    # The year column shows the year; the full date is in the tooltip.
    assert cell(model, "x.mp3", "year") == "2001"
    assert cell(model, "x.mp3", "year", Role.ToolTipRole) == "2001-05-04"
    assert cell(model, "y.mp3", "year", Role.ToolTipRole) is None

    # Sorting by title uses what is shown.
    model.sort(COLUMN_INDEX["title"])
    titles = [model.data(model.index(r, COLUMN_INDEX["title"])) for r in range(model.rowCount())]
    assert titles == ["A titled", "b untitled", "broken", "C titled"]


def test_dragging_rows_offers_the_files(qtbot: QtBot) -> None:
    model = LibraryModel()
    model.add_tracks([track("a.mp3"), track("b.mp3"), track("c.mp3")])
    title, artist = COLUMN_INDEX["title"], COLUMN_INDEX["artist"]
    mime = model.mimeData([model.index(0, title), model.index(0, artist), model.index(2, title)])
    assert [os.path.normpath(url.toLocalFile()) for url in mime.urls()] == [
        p("a.mp3"),
        p("c.mp3"),
    ]


# -------------------------------------------------------------------------- the view
def test_the_selection_survives_searching_and_sorting(qtbot: QtBot) -> None:
    model = LibraryModel()
    view = LibraryView(model)
    qtbot.addWidget(view)
    view.resize(900, 400)
    view.show()
    artists = {"a": "X", "b": "Y", "c": "X", "d": "X", "e": "Y"}
    model.add_tracks([track(f"{name}.mp3", artist=artist) for name, artist in artists.items()])
    seen: list[list[str]] = []
    view.selection_changed.connect(lambda: seen.append(view.selected_paths()))

    view.select_paths([p("b.mp3"), p("c.mp3"), p("d.mp3")], current=p("d.mp3"))
    assert seen == [[p("b.mp3"), p("c.mp3"), p("d.mp3")]]  # one notification, not one per row

    model.set_query("artist:x")
    assert names(model) == ["a", "c", "d"]
    assert view.selected_paths() == [p("c.mp3"), p("d.mp3")]
    assert seen[-1] == [p("c.mp3"), p("d.mp3")]
    current = view.current_track()
    assert current is not None and current.path == p("d.mp3")

    model.set_query("")
    assert view.selected_paths() == [p("c.mp3"), p("d.mp3")]  # b was hidden, so it was dropped

    view.sortByColumn(COLUMN_INDEX["filename"], DESCENDING)
    assert names(model) == ["e", "d", "c", "b", "a"]
    assert view.selected_paths() == [p("d.mp3"), p("c.mp3")]
    current = view.current_track()
    assert current is not None and current.path == p("d.mp3")

    with qtbot.waitSignal(view.track_activated) as activated:
        QTest.keyClick(view, Qt.Key.Key_Return)
    assert activated.args is not None and activated.args[0].path == p("d.mp3")
