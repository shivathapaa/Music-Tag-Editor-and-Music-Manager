"""The tool dialogs on real files: the preview shows what will happen, Apply does exactly that,
and Edit ▸ Undo puts everything back."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TypeVar

import pytest
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
from pytestqt.qtbot import QtBot

from music_tag_editor import APP_NAME
from music_tag_editor.core.tags import read_track
from music_tag_editor.core.track import Field
from music_tag_editor.ui import main_window
from music_tag_editor.ui.main_window import MainWindow
from music_tag_editor.ui.tools.base import ToolDialog
from music_tag_editor.ui.tools.duplicates import DuplicatesDialog
from music_tag_editor.ui.tools.rename import OrganizeDialog, RenameDialog
from music_tag_editor.ui.tools.sort_files import SortFilesDialog
from music_tag_editor.ui.tools.tag_tools import TagsFromFilenameDialog, TagToolsDialog

from .conftest import JPEG, FakeTrash, build_library, open_library, wait_idle

pytestmark = pytest.mark.ui

TITLE, ARTIST, ALBUM, TRACK, TRACKTOTAL, DATE = (
    Field.TITLE,
    Field.ARTIST,
    Field.ALBUM,
    Field.TRACK,
    Field.TRACKTOTAL,
    Field.DATE,
)
Row = tuple[str, str, str, str]  # before, after, status, note
D = TypeVar("D", bound=QDialog)


def show_tool(qtbot: QtBot, window: MainWindow, dialog_class: type[D]) -> D:
    dialog = dialog_class(window, window)
    qtbot.addWidget(dialog)
    dialog.show()  # tool dialogs compute their first preview when they appear
    wait_idle(qtbot, window)
    return dialog


def posix(path: str) -> str:
    """A path as the app shows it (with this system's separator), written with "/"."""
    return path.replace(os.sep, "/")


def preview(qtbot: QtBot, window: MainWindow, dialog: ToolDialog) -> list[Row]:
    """Recompute the preview now (not after the typing delay) and wait for it."""
    dialog._timer.stop()
    dialog.refresh()
    wait_idle(qtbot, window)
    rows = dialog.preview_model.rows()
    return [(posix(r.before), posix(r.after), r.status, r.note) for r in rows]


def apply(qtbot: QtBot, window: MainWindow, dialog: ToolDialog) -> None:
    assert dialog.apply_button.isEnabled()
    dialog.apply_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    wait_idle(qtbot, window)


def undo(qtbot: QtBot, window: MainWindow) -> None:
    assert window.act_undo.isEnabled()
    window.undo()
    wait_idle(qtbot, window)


def files_under(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def library_paths(window: MainWindow) -> list[str]:
    return sorted(t.path for t in window.model.all_tracks())


# ------------------------------------------------------------------------------- rename
def test_rename_previews_conflicts_and_skips_then_renames(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    build_library(
        root,
        {
            "Album/01 a.mp3": {TITLE: "Song", TRACK: "1"},
            "Album/02 b.mp3": {TITLE: "Song", TRACK: "2"},  # same name, same folder
            "Album/03 c.flac": {TITLE: "Other: Mix?", TRACK: "3"},  # not allowed in names
            "Album/04 d.ogg": {},  # no title
            "Album/Keep.mp3": {TITLE: "Keep"},  # already named like that
        },
    )
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, RenameDialog)
    assert dialog.scope.everything.isChecked()  # nothing is selected
    dialog.pattern.set_text("{title}")

    dialog.policy.setCurrentIndex(dialog.policy.findText("Skip the file"))
    rows = preview(qtbot, window, dialog)
    assert rows[1] == (
        "02 b.mp3",
        "Song.mp3",
        "conflict",
        "Another file in this batch gets the same name.",
    )

    dialog.policy.setCurrentIndex(0)  # add a number
    rows = preview(qtbot, window, dialog)
    assert rows == [
        ("01 a.mp3", "Song.mp3", "", ""),
        ("02 b.mp3", "Song (1).mp3", "", "Renamed to avoid overwriting an existing file."),
        ("03 c.flac", "Other Mix.flac", "", ""),
        ("04 d.ogg", "", "skipped", "Missing title"),
        ("Keep.mp3", "Keep.mp3", "unchanged", ""),
    ]
    assert dialog.summary.text() == "3 files will be renamed · 1 unchanged · 1 skipped"

    apply(qtbot, window, dialog)

    assert files_under(root) == [
        "Album/04 d.ogg",
        "Album/Keep.mp3",
        "Album/Other Mix.flac",
        "Album/Song (1).mp3",
        "Album/Song.mp3",
    ]
    assert read_track(str(root / "Album/Song (1).mp3")).tag(TRACK) == "2"
    assert library_paths(window) == [str(root / p) for p in files_under(root)]
    assert window.settings.history("rename") == ["{title}"]


# ----------------------------------------------------------------------------- organize
def test_organize_into_tag_folders_cleans_up_and_undoes(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    one = {ARTIST: "Alpha", ALBUM: "One", DATE: "2001"}
    files = build_library(
        root,
        {
            "Inbox/Sub/x3.ogg": {TITLE: "Third", ARTIST: "Beta & Gamma"},
            "Inbox/x1.mp3": {TITLE: "First", TRACK: "1", **one},
            "Inbox/x2.flac": {TITLE: "Second", TRACK: "2", **one},
            "Loose/untitled.m4a": {},
        },
    )
    open_library(qtbot, window, root)
    dest = tmp_path / "Organized"
    dialog = show_tool(qtbot, window, OrganizeDialog)
    assert dialog.destination.text() == str(root)
    dialog.destination.setText(str(dest))
    dialog.folders.set_text("{albumartist|first_artist|Unknown Artist}/{album|Unknown Album}")
    dialog.names.set_text("[{track:02} ]{title}")

    rows = preview(qtbot, window, dialog)

    assert rows == [
        ("Inbox/Sub/x3.ogg", "Beta/Unknown Album/Third.ogg", "", ""),
        ("Inbox/x1.mp3", "Alpha/One/01 First.mp3", "", ""),
        ("Inbox/x2.flac", "Alpha/One/02 Second.flac", "", ""),
        ("Loose/untitled.m4a", "", "skipped", "Missing title"),
    ]
    assert dialog.cleanup.isChecked() and dialog.move_mode.isChecked()

    apply(qtbot, window, dialog)

    assert files_under(dest) == [
        "Alpha/One/01 First.mp3",
        "Alpha/One/02 Second.flac",
        "Beta/Unknown Album/Third.ogg",
    ]
    assert files_under(root) == ["Loose/untitled.m4a"]
    assert not (root / "Inbox").exists()  # emptied folders inside the library are removed
    assert window.library.roots == [str(root), str(dest)]  # the moved tracks stay in the library
    assert library_paths(window) == sorted(
        [str(dest / p) for p in files_under(dest)] + [files["Loose/untitled.m4a"]]
    )

    undo(qtbot, window)

    assert files_under(root) == sorted(files)
    assert not dest.exists()  # the folders the move created are gone again
    assert library_paths(window) == sorted(files.values())


def test_organize_can_copy_instead(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    root = tmp_path / "Music"
    files = build_library(root, {"a.mp3": {TITLE: "A", ARTIST: "X"}})
    open_library(qtbot, window, root)
    dest = tmp_path / "Copies"
    dialog = show_tool(qtbot, window, OrganizeDialog)
    dialog.destination.setText(str(dest))
    dialog.folders.set_text("{artist}")
    dialog.keep_names.setChecked(True)
    dialog.copy_mode.click()
    # "Move" used to stay checked too (the scope chooser's radio buttons broke Qt's automatic
    # exclusivity), so the files were moved, and emptied folders deleted, instead of copied.
    assert not dialog.move_mode.isChecked()
    assert dialog.scope.everything.isChecked()
    assert not dialog.cleanup.isEnabled()

    assert preview(qtbot, window, dialog) == [("a.mp3", "X/a.mp3", "", "")]
    assert dialog.summary.text() == "1 file will be copied"
    apply(qtbot, window, dialog)

    assert files_under(dest) == ["X/a.mp3"]
    assert files_under(root) == ["a.mp3"]
    assert window.library.roots == [str(root)]  # copies outside the library are not added
    assert library_paths(window) == [files["a.mp3"]]

    undo(qtbot, window)
    assert not dest.exists()
    assert files_under(root) == ["a.mp3"]


# ------------------------------------------------------------------- tags from file names
def test_tags_from_file_names(qtbot: QtBot, window: MainWindow, tmp_path: Path) -> None:
    root = tmp_path / "Music"
    files = build_library(
        root,
        {
            "Inbox/Beta - Lost Song.mp3": {},
            "Inbox/Gamma - Found.flac": {ARTIST: "Already"},
            "Inbox/nodash.ogg": {},
        },
    )
    open_library(qtbot, window, root)
    window.view.select_paths(files.values())
    dialog = show_tool(qtbot, window, TagsFromFilenameDialog)
    assert dialog.scope.selected.isChecked()
    assert dialog.pattern.text() == "{artist} - {title}"

    rows = preview(qtbot, window, dialog)
    assert rows == [
        ("Beta - Lost Song", "Artist: Beta · Title: Lost Song", "", ""),
        ("Gamma - Found", "Artist: Gamma · Title: Found", "", ""),
        ("nodash", "", "skipped", "Does not match the pattern"),
    ]

    dialog.only_empty.setChecked(True)
    rows = preview(qtbot, window, dialog)
    assert rows[1] == ("Gamma - Found", "Title: Found", "", "")

    apply(qtbot, window, dialog)

    assert read_track(files["Inbox/Beta - Lost Song.mp3"]).tags == {
        ARTIST: "Beta",
        TITLE: "Lost Song",
    }
    assert read_track(files["Inbox/Gamma - Found.flac"]).tags == {ARTIST: "Already", TITLE: "Found"}
    assert read_track(files["Inbox/nodash.ogg"]).tags == {}
    assert window.act_undo.text() == "Undo Tags from file names"

    undo(qtbot, window)
    assert read_track(files["Inbox/Beta - Lost Song.mp3"]).tags == {}
    assert read_track(files["Inbox/Gamma - Found.flac"]).tags == {ARTIST: "Already"}


def test_tags_from_file_names_with_folders(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    files = build_library(root, {"Alpha/One/03 - Song.mp3": {}})
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, TagsFromFilenameDialog)
    dialog.pattern.set_text("{artist}/{album}/{track} - {title}")

    rows = preview(qtbot, window, dialog)

    assert rows == [
        ("Alpha/One/03 - Song", "Artist: Alpha · Album: One · Track: 3 · Title: Song", "", "")
    ]
    apply(qtbot, window, dialog)
    assert read_track(files["Alpha/One/03 - Song.mp3"]).tags == {
        ARTIST: "Alpha",
        ALBUM: "One",
        TRACK: "3",
        TITLE: "Song",
    }


# ------------------------------------------------------------------------------ tag tools
def test_tag_tools_capitalization_and_find_replace(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    files = build_library(
        root,
        {
            "01.mp3": {TITLE: "hello world", ALBUM: "the album"},
            "02.mp3": {TITLE: "ANOTHER ONE", ALBUM: "the album"},
            "03.mp3": {TITLE: "Already Fine", ALBUM: "the album"},
        },
    )
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, TagToolsDialog)
    assert dialog.action.currentText() == "Change capitalization"
    assert dialog.case_style.currentText() == "Title Case"

    rows = preview(qtbot, window, dialog)
    assert rows == [
        ("01.mp3", "Title: Hello World", "", ""),
        ("02.mp3", "Title: Another One", "", ""),
        ("03.mp3", "", "unchanged", ""),
    ]
    assert dialog.summary.text() == "2 files will be updated · 1 unchanged"

    dialog.action.setCurrentIndex(dialog.action.findText("Find and replace"))
    dialog.replace_field.setCurrentIndex(dialog.replace_field.findText("Album"))
    dialog.find_text.setText("ALBUM")
    dialog.replace_text.setText("record")
    rows = preview(qtbot, window, dialog)
    assert [r[1] for r in rows] == ["Album: the record"] * 3
    dialog.match_case.setChecked(True)
    rows = preview(qtbot, window, dialog)
    assert [r[2] for r in rows] == ["unchanged"] * 3
    assert not dialog.apply_button.isEnabled()

    dialog.match_case.setChecked(False)
    preview(qtbot, window, dialog)
    apply(qtbot, window, dialog)

    assert [read_track(p).tag(ALBUM) for p in files.values()] == ["the record"] * 3
    assert [read_track(p).tag(TITLE) for p in files.values()] == [
        "hello world",
        "ANOTHER ONE",
        "Already Fine",
    ]


def test_tag_tools_numbers_tracks_in_file_order(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    lp = {f"LP/{name}.mp3": {TITLE: name, ARTIST: "A", ALBUM: "LP"} for name in "abcdef"}
    ep = {f"EP/{name}.ogg": {TITLE: name, ARTIST: "A", ALBUM: "EP"} for name in "xy"}
    files = build_library(root, {**lp, **ep})
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, TagToolsDialog)
    assert dialog.scope.everything.isChecked()
    dialog.action.setCurrentIndex(dialog.action.findText("Number tracks"))

    preview(qtbot, window, dialog)
    apply(qtbot, window, dialog)

    numbers = {
        rel: (read_track(p).tag(TRACK), read_track(p).tag(TRACKTOTAL)) for rel, p in files.items()
    }
    assert numbers == {
        **{f"LP/{name}.mp3": (str(i), "6") for i, name in enumerate("abcdef", start=1)},
        "EP/x.ogg": ("1", "2"),
        "EP/y.ogg": ("2", "2"),
    }


def test_tag_tools_only_offers_track_numbers_that_can_be_saved(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    files = build_library(root, {f"{n}.mp3": {TITLE: n, ALBUM: "LP"} for n in "ab"})
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, TagToolsDialog)
    dialog.action.setCurrentIndex(dialog.action.findText("Number tracks"))
    dialog.start.setValue(0)  # "Track: 0" used to be offered, and then failed to save
    assert dialog.start.value() == 1

    rows = preview(qtbot, window, dialog)
    apply(qtbot, window, dialog)

    assert "Track: 0" not in " ".join(r[1] for r in rows)
    assert not window.message_bar.isVisible()  # nothing failed to save
    assert all(read_track(p).tag(TRACK) for p in files.values())


# ----------------------------------------------------------------------------- duplicates
DUPLICATES = {
    "Rock/Song.mp3": {TITLE: "Song", ARTIST: "Band"},
    "Rock/Live/Song.flac": {TITLE: "Song", ARTIST: "Band"},  # lossless: the copy to keep
    "Inbox/song (remastered).m4a": {TITLE: "Song (Remastered)", ARTIST: "band"},
    "Other/Unique.ogg": {TITLE: "Unique", ARTIST: "Band"},
    "Other/untagged.wav": {},
}


@pytest.fixture
def duplicates(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> tuple[Path, dict[str, str], DuplicatesDialog]:
    root = tmp_path / "Music"
    files = build_library(root, DUPLICATES)
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, DuplicatesDialog)
    assert not dialog.move_button.isEnabled()  # nothing found yet
    dialog.search()
    wait_idle(qtbot, window)
    return root, files, dialog


def test_duplicates_are_grouped_with_the_best_copy_unchecked(
    duplicates: tuple[Path, dict[str, str], DuplicatesDialog],
) -> None:
    _root, files, dialog = duplicates
    assert dialog.tree.topLevelItemCount() == 1
    group = dialog.tree.topLevelItem(0)
    assert group is not None
    assert (group.text(0), group.text(2)) == ("Song", "3 copies")
    children = [group.child(i) for i in range(group.childCount())]
    assert posix(children[0].text(7)) == "Rock/Live/Song.flac"  # shown relative to the library
    assert children[0].checkState(0).name == "Unchecked"
    assert [c.checkState(0).name for c in children[1:]] == ["Checked", "Checked"]
    assert sorted(t.path for t in dialog.checked_tracks()) == sorted(
        [files["Rock/Song.mp3"], files["Inbox/song (remastered).m4a"]]
    )
    summary = dialog.summary.text()
    assert summary.startswith("1 group of duplicates · 2 files checked (")
    assert summary.endswith("· 1 tracks without the compared tags were not checked")
    assert dialog.move_button.isEnabled() and dialog.trash_button.isEnabled()


def test_duplicates_move_refuses_a_folder_inside_the_library_and_undo_brings_them_back(
    qtbot: QtBot,
    window: MainWindow,
    duplicates: tuple[Path, dict[str, str], DuplicatesDialog],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, files, dialog = duplicates
    outside = tmp_path / "Duplicates"
    answers = [str(root / "Dupes"), str(outside)]
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_args: answers.pop(0))
    warnings: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda _parent, title, _text, *_rest: warnings.append(title)
    )

    dialog.move_button.click()  # a folder inside the library: refused
    assert warnings == ["Choose Another Folder"]
    assert dialog.isVisible()
    assert files_under(root) == sorted(DUPLICATES)
    assert not window.tasks.running()

    dialog.move_button.click()  # a folder outside: accepted
    wait_idle(qtbot, window)

    assert not dialog.isVisible()
    assert files_under(outside) == ["Inbox/song (remastered).m4a", "Rock/Song.mp3"]
    assert files_under(root) == ["Other/Unique.ogg", "Other/untagged.wav", "Rock/Live/Song.flac"]
    assert library_paths(window) == sorted(
        files[rel] for rel in ("Other/Unique.ogg", "Other/untagged.wav", "Rock/Live/Song.flac")
    )
    assert window.library.roots == [str(root)]

    undo(qtbot, window)

    assert files_under(root) == sorted(DUPLICATES)
    assert not outside.exists()
    assert library_paths(window) == sorted(files.values())  # back in the library, too


def test_duplicates_to_trash_after_confirming_whole_groups(
    qtbot: QtBot,
    window: MainWindow,
    duplicates: tuple[Path, dict[str, str], DuplicatesDialog],
    trash: FakeTrash,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _root, files, dialog = duplicates
    group = dialog.tree.topLevelItem(0)
    assert group is not None
    group.child(0).setCheckState(0, group.child(1).checkState(0))  # every copy checked
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    asked: list[str] = []

    def warning(_parent: object, title: str, *_rest: object) -> QMessageBox.StandardButton:
        asked.append(title)
        return answers.pop(0)

    monkeypatch.setattr(QMessageBox, "warning", warning)
    monkeypatch.setattr(main_window, "confirm", lambda *_args: True)

    dialog.trash_button.click()  # "No": nothing happens
    assert asked == ["Every Copy Checked"]
    assert dialog.isVisible() and trash.trashed == []

    dialog.trash_button.click()  # "Yes"
    wait_idle(qtbot, window)

    copies = [
        files["Rock/Live/Song.flac"],
        files["Rock/Song.mp3"],
        files["Inbox/song (remastered).m4a"],
    ]
    assert sorted(trash.trashed) == sorted(copies)
    assert library_paths(window) == sorted([files["Other/Unique.ogg"], files["Other/untagged.wav"]])


# ----------------------------------------------------------------------------- sort files
def test_sort_files_moves_lossless_files_out_and_back(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    files = build_library(
        root,
        {
            "A/a.mp3": {TITLE: "a"},
            "A/b.flac": {TITLE: "b"},
            "B/c.wav": {TITLE: "c"},
            ".hidden/d.flac": {},  # hidden folders are left alone
        },
    )
    (root / "B" / "cover.jpg").write_bytes(JPEG)
    open_library(qtbot, window, root)
    dest = tmp_path / "Lossless"
    dialog = show_tool(qtbot, window, SortFilesDialog)
    assert dialog.source.text() == str(root)
    assert dialog.presets["Lossless audio"].isChecked()
    dialog.destination.setText(str(dest))

    rows = preview(qtbot, window, dialog)
    assert rows == [("A/b.flac", "A/b.flac", "", ""), ("B/c.wav", "B/c.wav", "", "")]
    assert dialog.summary.text() == "2 files will be moved\nflac: 1 · wav: 1"

    dialog.presets["Images"].setChecked(True)
    assert ("B/cover.jpg", "B/cover.jpg", "", "") in preview(qtbot, window, dialog)
    dialog.presets["Images"].setChecked(False)
    preview(qtbot, window, dialog)
    apply(qtbot, window, dialog)

    assert files_under(dest) == ["A/b.flac", "B/c.wav"]
    assert files_under(root) == [".hidden/d.flac", "A/a.mp3", "B/cover.jpg"]
    assert window.library.roots == [str(root), str(dest)]
    assert library_paths(window) == sorted(
        [files["A/a.mp3"], str(dest / "A/b.flac"), str(dest / "B/c.wav")]
    )

    undo(qtbot, window)

    assert files_under(root) == sorted([*files, "B/cover.jpg"])
    assert not dest.exists()
    assert library_paths(window) == sorted(files[p] for p in ("A/a.mp3", "A/b.flac", "B/c.wav"))


def test_sort_files_from_outside_the_library_leaves_the_library_alone(
    qtbot: QtBot, window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "Music"
    files = build_library(root, {"a.mp3": {TITLE: "a"}})
    downloads = tmp_path / "Downloads"
    build_library(downloads, {"x.flac": {}, "y.mp3": {}})
    open_library(qtbot, window, root)
    dialog = show_tool(qtbot, window, SortFilesDialog)
    dialog.source.setText(str(downloads))
    dialog.destination.setText(str(tmp_path / "Sorted"))

    assert preview(qtbot, window, dialog) == [("x.flac", "x.flac", "", "")]
    apply(qtbot, window, dialog)

    assert files_under(tmp_path / "Sorted") == ["x.flac"]
    assert window.library.roots == [str(root)]
    assert window.windowTitle() == f"Music — {APP_NAME}"
    assert library_paths(window) == [files["a.mp3"]]

    undo(qtbot, window)

    assert files_under(downloads) == ["x.flac", "y.mp3"]
    assert window.library.roots == [str(root)]
    assert library_paths(window) == [files["a.mp3"]]
