"""Cover art: how pictures are stored, what the artwork box shows for files with the same,
different or no covers, and the change it collects for saving."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QToolButton

from music_tag_editor.core.tags import UNCHANGED, image_mime, read_track, write_changes
from music_tag_editor.core.track import Track
from music_tag_editor.ui import formatting
from music_tag_editor.ui.artwork import (
    ArtState,
    ArtworkWidget,
    describe_image,
    encode_image,
    image_bytes_from_file,
)
from music_tag_editor.ui.editor_panel import EditorPanel
from music_tag_editor.ui.workers import TaskManager

from .conftest import FIXTURES, JPEG, make_png

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot

pytestmark = pytest.mark.ui

PNG = make_png(3, 2)


def picture(fmt: QImage.Format, color: QColor | Qt.GlobalColor) -> QImage:
    image = QImage(8, 6, fmt)
    image.fill(color)
    return image


def song(folder: Path, name: str, art: bytes | None = None) -> Track:
    """A real file (a copy of a silent fixture), with *art* as its cover."""
    path = folder / name
    shutil.copyfile(FIXTURES / f"silence{path.suffix}", path)
    if art is not None:
        write_changes(str(path), {}, art=art)
    track = read_track(str(path))
    assert track.has_art == (art is not None)
    return track


@pytest.fixture
def tasks(qtbot: QtBot) -> Iterator[TaskManager]:
    manager = TaskManager()
    yield manager
    qtbot.waitUntil(lambda: not manager.running())


@pytest.fixture
def widget(qtbot: QtBot, tasks: TaskManager) -> ArtworkWidget:
    art = ArtworkWidget(tasks)
    qtbot.addWidget(art)
    art.show()
    return art


def button(widget: ArtworkWidget, *texts: str) -> QToolButton:
    [found] = [b for b in widget.findChildren(QToolButton) if b.text() in texts]
    return found


def loaded(qtbot: QtBot, widget: ArtworkWidget) -> ArtState:
    qtbot.waitUntil(lambda: widget._state is not ArtState.LOADING)
    return widget._state


# ----------------------------------------------------------------------- pictures
def test_opaque_pictures_become_jpeg_and_transparent_ones_png() -> None:
    jpeg = encode_image(picture(QImage.Format.Format_RGB32, QColor("teal")))
    assert image_mime(jpeg) == "image/jpeg"
    decoded = QImage.fromData(jpeg)
    assert (decoded.width(), decoded.height()) == (8, 6)

    png = encode_image(picture(QImage.Format.Format_ARGB32, Qt.GlobalColor.transparent))
    assert image_mime(png) == "image/png"
    decoded = QImage.fromData(png)
    assert decoded.hasAlphaChannel()
    assert decoded.pixelColor(0, 0).alpha() == 0

    with pytest.raises(ValueError, match="could not be converted"):
        encode_image(QImage())


def test_image_files_are_converted_only_when_tags_cannot_hold_them(tmp_path: Path) -> None:
    png_file = tmp_path / "cover.png"
    png_file.write_bytes(PNG)
    assert image_bytes_from_file(str(png_file)) == PNG  # used as it is

    bmp_file = tmp_path / "cover.bmp"
    assert picture(QImage.Format.Format_RGB32, QColor("red")).save(str(bmp_file))
    assert image_mime(image_bytes_from_file(str(bmp_file))) == "image/jpeg"

    text_file = tmp_path / "notes.txt"
    text_file.write_text("not a picture")
    with pytest.raises(ValueError):
        image_bytes_from_file(str(text_file))

    jpeg = encode_image(picture(QImage.Format.Format_RGB32, QColor("red")))
    assert describe_image(jpeg) == f"8 × 6 · JPEG · {formatting.size(len(jpeg))}"
    assert describe_image(PNG) == f"3 × 2 · PNG · {formatting.size(len(PNG))}"
    # Qt cannot decode the tiny test JPEG; then only the type and size are shown.
    assert describe_image(JPEG) == f"JPEG · {formatting.size(len(JPEG))}"


# ------------------------------------------------------------------- the artwork box
def test_the_box_compares_the_covers_of_the_selection(
    qtbot: QtBot, widget: ArtworkWidget, tasks: TaskManager, tmp_path: Path
) -> None:
    red = song(tmp_path, "red.mp3", JPEG)
    red_too = song(tmp_path, "red.flac", JPEG)
    other = song(tmp_path, "other.m4a", PNG)
    bare = song(tmp_path, "bare.mp3")

    widget.set_tracks([])
    assert widget._state is ArtState.EMPTY
    assert not widget.isEnabled()

    widget.set_tracks([bare])
    assert widget._state is ArtState.NONE
    assert widget.isEnabled()
    assert button(widget, "Add…", "Replace…").text() == "Add…"
    assert not button(widget, "Remove").isEnabled()

    widget.set_tracks([red, bare])  # only some have a cover: nothing needs to be read
    assert widget._state is ArtState.DIFFERENT
    assert not tasks.running()
    assert widget._details.text() == "The selected files have different (or missing) covers."

    widget.set_tracks([red, red_too])
    assert widget._state is ArtState.LOADING
    assert loaded(qtbot, widget) is ArtState.SAME
    assert widget._details.text() == f"Same cover in all files\n{describe_image(JPEG)}"
    assert button(widget, "Add…", "Replace…").text() == "Replace…"
    assert button(widget, "Export…").isEnabled()
    assert button(widget, "Remove").isEnabled()

    widget.set_tracks([red, other])
    assert loaded(qtbot, widget) is ArtState.DIFFERENT
    assert not button(widget, "Export…").isEnabled()

    widget.set_tracks([other])
    assert loaded(qtbot, widget) is ArtState.SAME
    assert widget._details.text() == describe_image(PNG)

    # A comparison that finishes after the selection moved on is dropped.
    widget.set_tracks([red, red_too])
    widget.set_tracks([bare])
    qtbot.waitUntil(lambda: not tasks.running())
    assert widget._state is ArtState.NONE


def test_a_new_cover_or_its_removal_waits_for_saving(
    qtbot: QtBot, widget: ArtworkWidget, tmp_path: Path
) -> None:
    widget.set_tracks([song(tmp_path, "red.mp3", JPEG)])
    assert loaded(qtbot, widget) is ArtState.SAME
    pending: list[object] = []
    widget.changed.connect(lambda: pending.append(widget.pending))

    widget.set_pending(PNG)
    assert widget.is_dirty()
    assert widget._details.text() == f"New cover (not saved)\n{describe_image(PNG)}"
    assert button(widget, "Revert").isVisible()

    widget.revert()
    assert not widget.is_dirty()
    assert not button(widget, "Revert").isVisible()

    widget.remove()
    assert widget.pending is None
    assert widget._details.text() == "Will be removed when you save"
    assert not button(widget, "Remove").isEnabled()
    assert not button(widget, "Export…").isEnabled()
    assert pending == [PNG, UNCHANGED, None]


def test_dropped_or_pasted_pictures_become_the_new_cover(
    widget: ArtworkWidget, tmp_path: Path
) -> None:
    widget.set_tracks([song(tmp_path, "bare.mp3")])

    image_data = QMimeData()
    image_data.setImageData(picture(QImage.Format.Format_RGB32, QColor("navy")))
    assert widget._use_mime(image_data)
    assert isinstance(widget.pending, bytes)
    assert image_mime(widget.pending) == "image/jpeg"

    cover = tmp_path / "cover.png"
    cover.write_bytes(PNG)
    a_file = QMimeData()
    a_file.setUrls([QUrl.fromLocalFile(str(cover))])
    assert widget._use_mime(a_file)
    assert widget.pending == PNG

    just_text = QMimeData()
    just_text.setText("hello")
    assert not widget._use_mime(just_text)
    assert widget.pending == PNG


def test_the_editor_saves_artwork_changes_and_locks_them_while_saving(
    qtbot: QtBot, tasks: TaskManager, tmp_path: Path
) -> None:
    panel = EditorPanel(tasks)
    qtbot.addWidget(panel)
    panel.show()
    red = song(tmp_path, "red.mp3", JPEG)

    panel.set_tracks([red])
    panel.artwork.set_pending(PNG)
    assert panel.is_dirty()
    [edit] = panel.build_edits()
    assert (edit.changes, edit.art) == ({}, PNG)

    # Saving starts while the cover is still being read; when it arrives the artwork must
    # stay locked like every other field until the save is done.
    panel.set_tracks([red])
    panel.set_busy(True)
    assert loaded(qtbot, panel.artwork) is ArtState.SAME
    assert not panel.artwork.isEnabled()
    panel.set_busy(False)
    assert panel.artwork.isEnabled()
