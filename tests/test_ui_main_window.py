"""The main window end to end, on real files: open a library, edit tags (one file or several),
rename and move files, undo all of it, move to the Trash, and close without hanging."""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QToolBar,
    QToolButton,
)
from pytestqt.qtbot import QtBot

from music_tag_editor import APP_NAME, NADIRA_URL, paths
from music_tag_editor.core import fileops
from music_tag_editor.core import scanner as scanner_module
from music_tag_editor.core.cache import TrackCache
from music_tag_editor.core.tags import read_track
from music_tag_editor.core.track import Field, Track
from music_tag_editor.settings import Settings
from music_tag_editor.ui import desktop, main_window
from music_tag_editor.ui.dialogs import HistoryDialog
from music_tag_editor.ui.field_widgets import MIXED_PLACEHOLDER
from music_tag_editor.ui.main_window import MainWindow, SearchField
from music_tag_editor.ui.tools.duplicates import TRASH_NAME
from music_tag_editor.ui.tools.rename import OrganizeDialog, RenameDialog

from .conftest import FakeTrash, build_library, close_window, open_library, wait_idle

pytestmark = pytest.mark.ui

ALBUM = "Alpha/Album One"
FIRST, SECOND, THIRD, LOOSE = (
    f"{ALBUM}/01 First.mp3",
    f"{ALBUM}/02 Second.flac",
    f"{ALBUM}/03 Third.ogg",
    "Beta/loose.m4a",
)


def _album_tags(title: str, track: str, **extra: str) -> dict[Field, str]:
    tags = {
        Field.TITLE: title,
        Field.ARTIST: "Alpha",
        Field.ALBUM: "Album One",
        Field.TRACK: track,
        Field.DATE: "2001",
    }
    tags.update({Field(k): v for k, v in extra.items()})
    return tags


FILES: dict[str, dict[Field, str]] = {
    FIRST: _album_tags("First", "1", genre="Rock"),
    SECOND: _album_tags("Second", "2", genre="Pop"),
    THIRD: _album_tags("Third", "3"),  # no genre
    LOOSE: {},  # untagged
}


@pytest.fixture
def music(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "Music"
    return root, build_library(root, FILES)


@pytest.fixture
def loaded(qtbot: QtBot, window: MainWindow, music: tuple[Path, dict[str, str]]) -> dict[str, str]:
    root, files = music
    open_library(qtbot, window, root)
    return files


def title_field(window: MainWindow) -> QLineEdit:
    widget = window.editor.editor(Field.TITLE).widget
    assert isinstance(widget, QLineEdit)
    return widget


def library_paths(window: MainWindow) -> list[str]:
    return sorted(t.path for t in window.model.all_tracks())


def toolbar(window: MainWindow, name: str) -> QToolBar:
    bar = window.findChild(QToolBar, name)
    assert isinstance(bar, QToolBar)
    return bar


def toolbar_buttons(window: MainWindow) -> dict[str, QToolButton]:
    """The main toolbar's buttons, by label, apart from those moved into its » menu."""
    bar = toolbar(window, "main-toolbar")
    buttons = (bar.widgetForAction(action) for action in bar.actions())
    return {b.text(): b for b in buttons if isinstance(b, QToolButton) and b.isVisible()}


def resize(qtbot: QtBot, window: MainWindow, width: int) -> None:
    """Make *window* *width* pixels wide, or as narrow as it goes (that depends on the fonts)."""
    window.resize(width, 800)

    def resized() -> None:
        assert window.width() == max(width, window.minimumWidth())

    qtbot.waitUntil(resized)
    QApplication.processEvents()  # lay out the toolbars


def roomy_width(window: MainWindow) -> int:
    """A window width with room for every tool and the whole search, whatever the fonts."""
    bars = (toolbar(window, name) for name in ("main-toolbar", "search-toolbar"))
    return sum(bar.sizeHint().width() for bar in bars) + 50  # and some to spare


def answer_message_boxes(
    monkeypatch: pytest.MonkeyPatch, button: QMessageBox.StandardButton
) -> list[str]:
    """Answer every ``QMessageBox.exec()`` by clicking *button*; returns the questions."""
    asked: list[str] = []

    def answer(box: QMessageBox) -> int:
        asked.append(box.text())
        box.button(button).click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return asked


# ---------------------------------------------------------------------------- library
def test_opening_a_folder_reads_every_sub_folder(
    qtbot: QtBot, window: MainWindow, music: tuple[Path, dict[str, str]]
) -> None:
    root, files = music
    assert window.stack.currentWidget() is window.welcome

    open_library(qtbot, window, root)

    assert window.model.rowCount() == len(FILES)
    assert library_paths(window) == sorted(files.values())
    assert all(t.error is None for t in window.model.all_tracks())
    assert window.model.track_for(files[SECOND]).tag(Field.GENRE) == "Pop"
    assert window.library.roots == [str(root)]
    assert window.settings.library_roots == [str(root)]
    assert window.windowTitle() == f"Music — {APP_NAME}"
    assert window.stack.currentWidget() is window.view
    qtbot.waitUntil(lambda: window.summary_label.text().startswith("4 tracks"))
    assert window.act_rename.isEnabled() and window.act_reload.isEnabled()


def test_a_large_scan_is_shown_a_slice_at_a_time(
    qtbot: QtBot,
    window: MainWindow,
    music: tuple[Path, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rows are added a few at a time; the library counts as loading until the last are in."""
    from music_tag_editor.ui import library as library_module

    monkeypatch.setattr(library_module, "FLUSH_LIMIT", 1)
    root, _files = music
    finished: list[int] = []
    window.library.scan_finished.connect(lambda _stats: finished.append(window.model.rowCount()))
    sizes: list[int] = []
    window.model.rowsInserted.connect(lambda _parent, first, last: sizes.append(last - first + 1))

    window.library.open([str(root)])
    qtbot.waitUntil(lambda: bool(finished), timeout=10_000)

    assert finished == [len(FILES)]  # every track was in the table when loading ended
    assert set(sizes) == {1}
    assert not window.library.is_scanning()
    wait_idle(qtbot, window)


def test_reload_picks_up_added_and_removed_files(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], tmp_path: Path
) -> None:
    os.remove(loaded[LOOSE])
    added = build_library(tmp_path / "Music", {"Gamma/new.wav": {Field.TITLE: "New"}})

    window.reload()
    wait_idle(qtbot, window)

    paths_now = library_paths(window)
    assert loaded[LOOSE] not in paths_now
    assert added["Gamma/new.wav"] in paths_now
    assert window.model.rowCount() == len(FILES)


# ------------------------------------------------------------------------------ toolbar
#: The tools' toolbar labels and their names in the Tools menu.
TOOLS = {
    "Rename": "Rename Files…",
    "Organize": "Organize into Folders…",
    "Tags from Names": "Tags from File Names…",
    "Tag Tools": "Tag Tools…",
    "Duplicates": "Find Duplicates…",
    "Sort by Type": "Sort Files by Type…",
}


def test_every_tool_has_a_toolbar_button(
    qtbot: QtBot,
    window: MainWindow,
    music: tuple[Path, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resize(qtbot, window, roomy_width(window))
    buttons = toolbar_buttons(window)
    assert {label: buttons[label].defaultAction().text() for label in TOOLS} == TOOLS
    assert all(buttons[label].toolTip() for label in TOOLS)  # says what the tool does
    # Before a library is open, only Sort Files by Type has files to work on.
    assert [label for label in TOOLS if buttons[label].isEnabled()] == ["Sort by Type"]

    open_library(qtbot, window, music[0])
    assert all(buttons[label].isEnabled() for label in TOOLS)
    opened: list[object] = []
    monkeypatch.setattr(OrganizeDialog, "exec", lambda dialog: opened.append(dialog) or 0)
    qtbot.mouseClick(buttons["Organize"], Qt.MouseButton.LeftButton)
    assert [type(dialog) for dialog in opened] == [OrganizeDialog]


def test_a_narrow_window_keeps_the_search_and_tucks_tools_away(
    qtbot: QtBot, window: MainWindow
) -> None:
    search = window.search
    resize(qtbot, window, window.minimumWidth())  # as narrow as it goes
    assert not set(TOOLS) <= set(toolbar_buttons(window))  # some are in the » menu
    assert search.isVisible()
    assert search.width() >= search.minimumWidth()
    assert search.placeholderText() == SearchField.SHORT_PLACEHOLDER

    resize(qtbot, window, roomy_width(window))
    assert set(TOOLS) <= set(toolbar_buttons(window))
    assert search.width() == search.maximumWidth()
    # The filters show in the placeholder if they fit beside the icon and the clear button;
    # whether they do at the widest depends on the fonts.
    room = search.width() - 2 * search.height()
    fits = search.fontMetrics().horizontalAdvance(SearchField.PLACEHOLDER) <= room
    shown = SearchField.PLACEHOLDER if fits else SearchField.SHORT_PLACEHOLDER
    assert search.placeholderText() == shown


def test_toolbars_hidden_in_an_older_version_come_back(qtbot: QtBot, settings: Settings) -> None:
    old = MainWindow(settings)
    old.show()
    for toolbar in old.findChildren(QToolBar):
        toolbar.hide()
    close_window(qtbot, old)  # remembers the window's layout

    window = MainWindow(settings)
    window.show()
    try:
        assert all(toolbar.isVisible() for toolbar in window.findChildren(QToolBar))
    finally:
        close_window(qtbot, window)


# ---------------------------------------------------------------------------- help menu
def test_the_help_menu_and_the_about_box_lead_to_nadira(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(desktop, "open_url", opened.append)
    about: list[str] = []
    monkeypatch.setattr(QMessageBox, "about", lambda parent, title, text: about.append(text))

    menus = {action.text(): action.menu() for action in window.menuBar().actions()}
    assert window.act_nadira in menus["&Help"].actions()
    window.act_nadira.trigger()
    assert opened == [f"{NADIRA_URL}download/"]  # where every platform's download is

    window.act_about.trigger()
    assert f'<a href="{NADIRA_URL}">Nadira</a>' in about[0]


# ------------------------------------------------------------------------ tag editing
def test_edit_title_save_and_undo(qtbot: QtBot, window: MainWindow, loaded: dict[str, str]) -> None:
    path = loaded[FIRST]
    original = read_track(path).tags
    window.view.select_paths([path])
    assert [t.path for t in window.editor.tracks()] == [path]
    title = title_field(window)
    assert title.text() == "First"

    title.clear()
    qtbot.keyClicks(title, "Premier")
    assert window.editor.is_dirty()
    assert window.act_save.isEnabled()
    qtbot.keyClick(title, Qt.Key.Key_Return)  # Return in a field saves
    wait_idle(qtbot, window)

    assert read_track(path).tags == {**original, Field.TITLE: "Premier"}
    assert window.model.track_for(path).tag(Field.TITLE) == "Premier"
    assert not window.editor.is_dirty()
    assert title.text() == "Premier"
    assert window.act_undo.isEnabled()
    assert window.act_undo.text() == "Undo Save"
    # The toolbar button keeps its short name; its tooltip says what it undoes.
    assert toolbar_buttons(window)["Undo"].toolTip() == "Undo Save"

    window.undo()
    wait_idle(qtbot, window)

    assert read_track(path).tags == original
    assert window.model.track_for(path).tag(Field.TITLE) == "First"
    assert title.text() == "First"
    assert not window.act_undo.isEnabled()


def test_batch_edit_changes_only_the_edited_field(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str]
) -> None:
    album = [loaded[FIRST], loaded[SECOND], loaded[THIRD]]
    before = {p: read_track(p).tags for p in album}
    window.view.select_paths(album)
    editor = window.editor
    genre = editor.editor(Field.GENRE)
    assert genre.mixed
    assert genre.widget.text() == ""
    assert genre.widget.placeholderText() == MIXED_PLACEHOLDER
    assert editor.editor(Field.TITLE).mixed
    assert editor.editor(Field.ALBUM).widget.text() == "Album One"

    genre.widget.setText("Jazz")
    edits = editor.build_edits()
    assert sorted(e.path for e in edits) == sorted(album)
    assert all(e.changes == {Field.GENRE: "Jazz"} and e.new_name is None for e in edits)
    assert window.save()
    wait_idle(qtbot, window)

    for p in album:
        assert read_track(p).tags == {**before[p], Field.GENRE: "Jazz"}
    assert read_track(loaded[LOOSE]).tags == {}
    assert window.act_undo.text() == "Undo Save 3 files"

    window.undo()
    wait_idle(qtbot, window)

    for p in album:
        assert read_track(p).tags == before[p]
        assert window.model.track_for(p).tags == before[p]


def test_rename_in_the_editor_and_undo(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str]
) -> None:
    path = loaded[SECOND]
    renamed = os.path.join(os.path.dirname(path), "Second Remix.flac")
    window.view.select_paths([path])
    name = window.editor.findChild(QLineEdit, "field-filename")
    assert name is not None and name.isVisible()
    assert name.text() == "02 Second"

    name.setText("Second: Remix?")  # ':' and '?' are not allowed in file names
    assert [e.new_name for e in window.editor.build_edits()] == ["Second Remix.flac"]
    assert window.save()
    wait_idle(qtbot, window)

    assert not os.path.exists(path) and os.path.exists(renamed)
    assert read_track(renamed).tag(Field.TITLE) == "Second"
    assert window.model.track_for(path) is None
    assert window.model.track_for(renamed) is not None
    assert window.view.selected_paths() == [renamed]
    assert name.text() == "Second Remix"

    window.undo()
    wait_idle(qtbot, window)

    assert os.path.exists(path) and not os.path.exists(renamed)
    assert window.view.selected_paths() == [path]
    assert name.text() == "02 Second"


def test_invalid_value_blocks_saving(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = loaded[FIRST]
    window.view.select_paths([path])
    window.editor.editor(Field.TRACK).widget.setText("three")
    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warnings.append(text))

    assert window.save() is False

    assert warnings and warnings[0].startswith("Track: ")
    assert not window.tasks.running()
    assert read_track(path).tag(Field.TRACK) == "1"


@pytest.mark.parametrize("answer", ["cancel", "discard", "save"])
def test_changing_the_selection_asks_about_unsaved_changes(
    qtbot: QtBot,
    window: MainWindow,
    loaded: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    answer: str,
) -> None:
    first, second = loaded[FIRST], loaded[SECOND]
    window.view.select_paths([first])
    title_field(window).setText("Edited")
    button = {
        "cancel": QMessageBox.StandardButton.Cancel,
        "discard": QMessageBox.StandardButton.Discard,
        "save": QMessageBox.StandardButton.Save,
    }[answer]
    asked = answer_message_boxes(monkeypatch, button)

    window.view.select_paths([second])
    wait_idle(qtbot, window)

    assert asked == ["Save the changes to this file?"]
    if answer == "cancel":
        assert window.view.selected_paths() == [first]
        assert [t.path for t in window.editor.tracks()] == [first]
        assert window.editor.is_dirty()
        assert title_field(window).text() == "Edited"
    else:
        assert [t.path for t in window.editor.tracks()] == [second]
        assert not window.editor.is_dirty()
        assert title_field(window).text() == "Second"
    expected = "Edited" if answer == "save" else "First"
    assert read_track(first).tag(Field.TITLE) == expected


def test_changing_the_selection_during_a_save_does_not_ask(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str]
) -> None:
    first, second = loaded[FIRST], loaded[SECOND]
    window.view.select_paths([first])
    title_field(window).setText("Being Saved")
    assert window.save()
    assert window.tasks.running()  # the write is in flight

    window.view.select_paths([second])  # no "unsaved changes" question: they are being saved

    assert [t.path for t in window.editor.tracks()] == [second]
    wait_idle(qtbot, window)
    assert read_track(first).tag(Field.TITLE) == "Being Saved"
    assert [t.path for t in window.editor.tracks()] == [second]
    assert title_field(window).text() == "Second"
    assert not window.editor.is_dirty()


# ----------------------------------------------------------------------- file operations
def drive(dialog_class: type, behaviour: Callable[[object], None]) -> Callable[[object], int]:
    """A stand-in for ``exec()`` that shows the dialog, runs *behaviour* and returns."""

    def exec_(dialog: object) -> int:
        assert isinstance(dialog, dialog_class)
        dialog.show()
        behaviour(dialog)
        return int(dialog.result())

    return exec_


def test_rename_tool_then_undo_restores_the_exact_paths(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    album = [loaded[FIRST], loaded[SECOND], loaded[THIRD]]
    window.view.select_paths(album)
    preview: list[tuple[str, str, str]] = []

    def rename(dialog: RenameDialog) -> None:
        dialog.pattern.set_text("{track:02} - {artist} - {title}")
        dialog._timer.stop()  # skip the typing delay
        dialog.refresh()
        qtbot.waitUntil(lambda: not window.tasks.running())
        preview.extend((r.before, r.after, r.status) for r in dialog.preview_model.rows())
        dialog.apply_button.click()

    monkeypatch.setattr(RenameDialog, "exec", drive(RenameDialog, rename))  # type: ignore[arg-type]
    window.open_tool(RenameDialog)
    wait_idle(qtbot, window)

    assert preview == [
        ("01 First.mp3", "01 - Alpha - First.mp3", ""),
        ("02 Second.flac", "02 - Alpha - Second.flac", ""),
        ("03 Third.ogg", "03 - Alpha - Third.ogg", ""),
    ]
    folder = os.path.dirname(loaded[FIRST])
    renamed = [os.path.join(folder, after) for _, after, _ in preview]
    assert sorted(os.listdir(folder)) == sorted(os.path.basename(p) for p in renamed)
    assert library_paths(window) == sorted([*renamed, loaded[LOOSE]])
    assert window.view.selected_paths() == renamed
    entry = window.journal.entries()[-1]
    assert (entry.title, entry.count, entry.undone) == ("Rename files", 3, False)

    window.undo()
    wait_idle(qtbot, window)

    assert sorted(os.listdir(folder)) == ["01 First.mp3", "02 Second.flac", "03 Third.ogg"]
    assert library_paths(window) == sorted(loaded.values())
    assert window.journal.entries()[-1].undone
    assert not window.act_undo.isEnabled()
    # The journal on disk agrees (undo works after a restart, too).
    journal = Path(paths.journal_file()).read_text(encoding="utf-8")
    saved = [json.loads(line) for line in journal.splitlines()]
    assert saved[-1]["undone"] is True


def test_move_into_a_new_folder_and_undo_from_the_history(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    src = loaded[LOOSE]
    new_folder = Path(src).parent / "Sub" / "Deeper"
    dst = str(new_folder / "moved.m4a")
    window.run_file_operation(fileops.plan([(src, dst)]), "Move one", keep_in_library=True)
    wait_idle(qtbot, window)
    assert os.path.exists(dst) and not os.path.exists(src)
    assert window.model.track_for(dst) is not None
    assert window.model.track_for(src) is None

    def undo_newest(dialog: HistoryDialog) -> None:
        button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Undo Operation")
        assert button.isEnabled()
        button.click()

    monkeypatch.setattr(HistoryDialog, "exec", drive(HistoryDialog, undo_newest))  # type: ignore[arg-type]
    window.show_history()
    wait_idle(qtbot, window)

    assert os.path.exists(src) and not os.path.exists(dst)
    assert not (Path(src).parent / "Sub").exists()  # folders the move created are gone again
    assert window.model.track_for(src) is not None
    assert window.model.track_for(dst) is None
    assert window.journal.entries()[-1].undone
    assert not window.act_undo.isEnabled()  # the same operation can't be undone twice


def test_move_to_trash(
    qtbot: QtBot,
    window: MainWindow,
    loaded: dict[str, str],
    trash: FakeTrash,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = loaded[LOOSE]
    window.view.select_paths([path])
    asked: list[str] = []
    monkeypatch.setattr(
        main_window, "confirm", lambda _parent, _title, text, _action: asked.append(text) or True
    )

    window.trash_selected()
    wait_idle(qtbot, window)

    assert asked == [f"Move 1 file to the {TRASH_NAME}?"]
    assert trash.trashed == [path]
    assert not os.path.exists(path)
    assert window.model.track_for(path) is None
    assert window.model.rowCount() == len(FILES) - 1
    assert window.editor.tracks() == []


@pytest.mark.parametrize("answer", ["cancel", "save"])
def test_move_to_trash_asks_about_unsaved_changes_first(
    qtbot: QtBot,
    window: MainWindow,
    loaded: dict[str, str],
    trash: FakeTrash,
    monkeypatch: pytest.MonkeyPatch,
    answer: str,
) -> None:
    path = loaded[LOOSE]
    window.view.select_paths([path])
    title_field(window).setText("Edited")
    monkeypatch.setattr(main_window, "confirm", lambda *_args: True)
    button = {
        "cancel": QMessageBox.StandardButton.Cancel,
        "save": QMessageBox.StandardButton.Save,
    }[answer]
    asked = answer_message_boxes(monkeypatch, button)

    window.trash_selected()
    wait_idle(qtbot, window)

    assert asked == ["Save the changes to this file?"]
    if answer == "cancel":
        assert trash.trashed == []
        assert window.editor.is_dirty()
        assert title_field(window).text() == "Edited"
    else:  # saved first (the Trash keeps the edited file), then moved
        assert trash.trashed == [path]
        assert window.model.track_for(path) is None


def test_the_app_works_without_audio_playback(
    qtbot: QtBot,
    settings: Settings,
    music: tuple[Path, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Qt Multimedia can fail to load (Linux without libpulse): the player is left out."""
    from music_tag_editor.ui import player_unavailable

    monkeypatch.setattr(main_window, "PlayerBar", player_unavailable.PlayerBar)
    win = MainWindow(settings)
    win.show()
    try:
        root, files = music
        open_library(qtbot, win, root)
        assert not win.player.isVisible()
        assert not win.act_play.isEnabled()
        assert not win.act_next.isEnabled()

        with qtbot.waitSignal(win.player.error) as blocker:
            win.view.select_paths([files[FIRST]])
            win.play_pause()  # e.g. Space pressed in the table
        assert blocker.args == ["Audio playback is not available on this system."]
    finally:
        close_window(qtbot, win)


# ------------------------------------------------------------------------------ closing
def test_closing_while_the_library_loads_does_not_hang(
    qtbot: QtBot, window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "Big"
    build_library(root, {f"Disc/{i:02}.mp3": {} for i in range(24)})
    real_read = scanner_module.read_track
    reading = threading.Event()
    read: list[str] = []

    def slow_read(path: str, st: os.stat_result | None = None) -> Track:
        reading.set()
        time.sleep(0.05)
        read.append(path)
        return real_read(path, st)

    monkeypatch.setattr(scanner_module, "read_track", slow_read)
    window.library.open([str(root)])
    qtbot.waitUntil(reading.is_set)
    assert window.library.is_scanning()

    started = time.monotonic()
    assert window.close()
    elapsed = time.monotonic() - started

    assert elapsed < 2.0
    assert QThreadPool.globalInstance().activeThreadCount() == 0
    assert len(read) < 24  # the scan was cancelled, not run to the end
    qtbot.waitUntil(lambda: not window.tasks.running())


def test_closing_during_a_save_finishes_the_write_without_asking(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str]
) -> None:
    path = loaded[FIRST]
    window.view.select_paths([path])
    title_field(window).setText("Saved On Quit")
    assert window.save()
    assert window.tasks.running()  # the write is in flight

    started = time.monotonic()
    assert window.close()  # no "unsaved changes" question: they are being saved

    assert time.monotonic() - started < 5
    assert read_track(path).tag(Field.TITLE) == "Saved On Quit"
    assert QThreadPool.globalInstance().activeThreadCount() == 0
    assert not window.tasks.running()
    # The result reached the library before it shut down (and nothing ran after that).
    assert window.model.track_for(path).tag(Field.TITLE) == "Saved On Quit"
    with TrackCache(paths.cache_file()) as cache:
        stored = json.loads(cache.load_all()[path][2])
    assert stored["t"]["title"] == "Saved On Quit"


def test_closing_with_unsaved_changes_can_cancel(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    window.view.select_paths([loaded[FIRST]])
    title_field(window).setText("Not yet")
    asked = answer_message_boxes(monkeypatch, QMessageBox.StandardButton.Cancel)

    assert window.close() is False

    assert asked == ["Save the changes to this file?"]
    assert window.isVisible()
    assert window.editor.is_dirty()


def test_closing_with_unsaved_changes_can_save_first(
    qtbot: QtBot, window: MainWindow, loaded: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = loaded[FIRST]
    window.view.select_paths([path])
    title_field(window).setText("Kept")
    answer_message_boxes(monkeypatch, QMessageBox.StandardButton.Save)

    assert window.close() is False  # not yet: the window closes itself once the save is done

    qtbot.waitUntil(lambda: not window.isVisible())
    assert read_track(path).tag(Field.TITLE) == "Kept"
    assert not window.tasks.running()
