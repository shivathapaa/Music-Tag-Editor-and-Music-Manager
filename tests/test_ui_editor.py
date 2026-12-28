"""The tag editor panel: what it shows for one or several files, what counts as a change, what
blocks saving, and the edits it hands over to be saved."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QProxyStyle,
    QPushButton,
    QStyle,
    QStyleHintReturn,
    QStyleOption,
    QWidget,
)

from music_tag_editor.core.tags import UNCHANGED
from music_tag_editor.core.track import Field, Track
from music_tag_editor.ui.editor_panel import EditorPanel
from music_tag_editor.ui.field_widgets import CLEARED_PLACEHOLDER, MIXED_PLACEHOLDER
from music_tag_editor.ui.workers import TaskManager

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot

pytestmark = pytest.mark.ui

ROOT = os.path.abspath(os.path.join(os.sep, "Music"))
TRACK_ERROR = "Track: Use a whole number, optionally followed by /total (for example 3/12)."


def track(name: str, **tags: str) -> Track:
    return Track(
        path=os.path.join(ROOT, name), format="MP3", tags={Field(k): v for k, v in tags.items()}
    )


ALBUM = [
    track("1.mp3", title="One", artist="Band", genre="Rock", compilation="1"),
    track("2.mp3", title="Two", artist="Band", genre="Rock"),
    track("3.mp3", title="Three", artist="Band"),
]


@pytest.fixture
def panel(qtbot: QtBot) -> Iterator[EditorPanel]:
    tasks = TaskManager()
    editor = EditorPanel(tasks)
    qtbot.addWidget(editor)
    editor.resize(420, 900)
    editor.show()
    yield editor
    qtbot.waitUntil(lambda: not tasks.running())


def line(panel: EditorPanel, field: Field) -> QLineEdit:
    widget = panel.editor(field).widget
    assert isinstance(widget, QLineEdit)
    return widget


def compilation(panel: EditorPanel) -> QCheckBox:
    widget = panel.editor(Field.COMPILATION).widget
    assert isinstance(widget, QCheckBox)
    return widget


def filename(panel: EditorPanel) -> QLineEdit:
    edit = panel.findChild(QLineEdit, "field-filename")
    assert isinstance(edit, QLineEdit)
    return edit


def button(panel: EditorPanel, text: str) -> QPushButton:
    [found] = [b for b in panel.findChildren(QPushButton) if b.text() == text]
    return found


def shown_text(panel: EditorPanel, start: str) -> list[str]:
    """Visible labels whose text starts with *start*."""
    return [
        label.text()
        for label in panel.findChildren(QLabel)
        if label.isVisible() and label.text().startswith(start)
    ]


def test_one_file_shows_its_tags_and_its_name(panel: EditorPanel) -> None:
    song = track(
        "01 Song.mp3",
        title="Song",
        artist="Band",
        album="LP",
        track="1",
        tracktotal="10",
        date="2001",
        compilation="1",
    )
    panel.set_tracks([song])
    assert line(panel, Field.TITLE).text() == "Song"
    assert line(panel, Field.TRACK).text() == "1"
    assert line(panel, Field.TRACKTOTAL).text() == "10"
    assert line(panel, Field.DATE).text() == "2001"
    assert line(panel, Field.ALBUMARTIST).text() == ""
    assert line(panel, Field.ALBUMARTIST).placeholderText() == ""
    assert compilation(panel).checkState() == Qt.CheckState.Checked
    assert filename(panel).isVisible()
    assert filename(panel).text() == "01 Song"
    assert shown_text(panel, "Band") == ["Band — LP"]
    assert not panel.is_dirty()
    assert panel.build_edits() == []
    assert not button(panel, "Save").isEnabled()


class MacFormStyle(QProxyStyle):
    """Lays out forms as the macOS style does: fields keep their preferred width."""

    def styleHint(
        self,
        hint: QStyle.StyleHint,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
        data: QStyleHintReturn | None = None,
    ) -> int:
        if hint == QStyle.StyleHint.SH_FormLayoutFieldGrowthPolicy:
            return QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint.value
        return super().styleHint(hint, option, widget, data)


def test_file_details_show_with_the_macos_form_layout(panel: EditorPanel) -> None:
    """The File section's values used to be laid out zero pixels wide on macOS."""
    style = MacFormStyle()
    for widget in (panel, *panel.findChildren(QWidget)):
        widget.setStyle(style)
    song = Track(
        path=os.path.join(ROOT, "Album", "Song.flac"),
        size=24_500_000,
        format="FLAC",
        duration=185.0,
        bitrate=1_059_000,
        sample_rate=44_100,
        bit_depth=16,
        channels=2,
    )
    panel.set_tracks([song])
    QApplication.processEvents()

    [details] = [
        form
        for form in panel.findChildren(QFormLayout)
        if (item := form.itemAt(0, QFormLayout.ItemRole.LabelRole)) is not None
        and isinstance(label := item.widget(), QLabel)
        and label.text() == "Format"
    ]
    shown = {}
    for row in range(details.rowCount()):
        name = details.itemAt(row, QFormLayout.ItemRole.LabelRole)
        value = details.itemAt(row, QFormLayout.ItemRole.FieldRole)
        label = value.widget() if value is not None else None
        if name is None or not name.widget().isVisible() or not isinstance(label, QLabel):
            continue  # the Show in Finder button, or a row without a value (Modified)
        assert label.isVisible() and label.width() > label.fontMetrics().averageCharWidth()
        shown[name.widget().text()] = label.text()
    assert shown == {
        "Format": "FLAC · 16-bit · 44.1 kHz · Stereo",
        "Bitrate": "1059 kbps",
        "Duration": "3:05",
        "Size": "24.5 MB",
        "Location": os.path.join(ROOT, "Album"),
    }


def test_several_files_show_what_they_share(panel: EditorPanel) -> None:
    panel.set_tracks(ALBUM)
    assert line(panel, Field.ARTIST).text() == "Band"
    assert not panel.editor(Field.ARTIST).mixed
    for field in (Field.TITLE, Field.GENRE):
        assert panel.editor(field).mixed
        assert line(panel, field).text() == ""
        assert line(panel, field).placeholderText() == MIXED_PLACEHOLDER
    assert not panel.editor(Field.ALBUM).mixed  # empty everywhere
    assert line(panel, Field.ALBUM).placeholderText() == ""
    assert compilation(panel).checkState() == Qt.CheckState.PartiallyChecked
    assert not filename(panel).isVisible()
    assert shown_text(panel, "3 tracks") == ["3 tracks selected"]
    assert not panel.is_dirty()


def test_only_the_fields_you_change_are_saved(panel: EditorPanel, qtbot: QtBot) -> None:
    panel.set_tracks(ALBUM)
    dirty: list[bool] = []
    panel.dirty_changed.connect(dirty.append)

    line(panel, Field.ARTIST).setText(" Band ")  # the same value, give or take spaces
    assert not panel.is_dirty()
    qtbot.keyClicks(line(panel, Field.ALBUM), "Greatest Hits")
    assert panel.is_dirty()
    assert dirty == [True]  # once, not for every key
    panel.editor(Field.GENRE).clear_all()  # a mixed field can be cleared everywhere
    assert line(panel, Field.GENRE).placeholderText() == CLEARED_PLACEHOLDER

    edits = panel.build_edits()
    assert [e.path for e in edits] == [t.path for t in ALBUM]
    for edit in edits:
        assert edit.changes == {Field.ALBUM: "Greatest Hits", Field.GENRE: ""}
        assert edit.art is UNCHANGED
        assert edit.new_name is None
    assert button(panel, "Save").isEnabled()
    assert shown_text(panel, "Changes for") == ["Changes for 3 files"]

    compilation(panel).click()  # from "some" to a definite yes
    assert compilation(panel).checkState() == Qt.CheckState.Checked
    assert panel.build_edits()[0].changes[Field.COMPILATION] == "1"

    panel.revert()
    assert not panel.is_dirty()
    assert dirty == [True, False]
    assert line(panel, Field.ALBUM).text() == ""
    assert line(panel, Field.GENRE).placeholderText() == MIXED_PLACEHOLDER
    assert compilation(panel).checkState() == Qt.CheckState.PartiallyChecked
    assert panel.build_edits() == []


def test_invalid_values_are_shown_and_cannot_be_saved(panel: EditorPanel) -> None:
    panel.set_tracks([track("a.mp3", title="A", track="3")])
    requests: list[bool] = []
    panel.save_requested.connect(lambda: requests.append(True))
    number = line(panel, Field.TRACK)

    number.setText("three")
    line(panel, Field.DATE).setText("2017-13")
    assert panel.is_dirty()
    assert panel.errors() == ["Year: The month must be between 1 and 12.", TRACK_ERROR]
    assert shown_text(panel, "Year:") == ["\n".join(panel.errors())]
    assert number.toolTip() == TRACK_ERROR.removeprefix("Track: ")
    assert not button(panel, "Save").isEnabled()
    QTest.keyClick(number, Qt.Key.Key_Return)
    assert requests == []

    number.setText("4/12")
    line(panel, Field.DATE).setText("2017-10")
    assert panel.errors() == []
    QTest.keyClick(number, Qt.Key.Key_Return)
    assert requests == [True]
    [edit] = panel.build_edits()
    assert edit.changes == {Field.TRACK: "4/12", Field.DATE: "2017-10"}

    # While a save runs nothing can be edited (or saved twice).
    panel.set_busy(True)
    assert not number.isEnabled()
    assert not button(panel, "Save").isEnabled()
    assert shown_text(panel, "Saving") == ["Saving…"]
    panel.set_busy(False)
    assert number.isEnabled()
    assert button(panel, "Save").isEnabled()


def test_renaming_one_file(panel: EditorPanel) -> None:
    panel.set_tracks([track("01 Song.mp3", title="Song")])
    name = filename(panel)

    name.setText("02 New: Song?")
    assert panel.is_dirty()
    [edit] = panel.build_edits()
    assert edit.new_name == "02 New Song.mp3"
    assert edit.changes == {}
    assert panel.build_edits("_")[0].new_name == "02 New_ Song_.mp3"
    assert shown_text(panel, "Will be saved as") == ["Will be saved as “02 New Song.mp3”"]

    name.setText("   ")
    assert panel.errors() == ["Filename: enter a name."]
    assert not button(panel, "Save").isEnabled()

    name.setText("01 Song")
    assert not panel.is_dirty()
    assert panel.build_edits() == []
    assert shown_text(panel, "Will be saved as") == []


def test_unreadable_files_are_left_out(panel: EditorPanel) -> None:
    good = track("good.mp3", title="Good")
    bad = Track(path=os.path.join(ROOT, "bad.mp3"), error="Not an audio file")
    panel.set_tracks([good, bad])
    assert line(panel, Field.TITLE).text() == "Good"
    assert shown_text(panel, "⚠") == [
        "⚠ 1 of the selected files could not be read and will be skipped."
    ]
    line(panel, Field.TITLE).setText("Better")
    assert [e.path for e in panel.build_edits()] == [good.path]

    panel.set_tracks([bad])
    assert shown_text(panel, "⚠") == ["⚠ This file could not be read:\nNot an audio file"]
    assert not line(panel, Field.TITLE).isEnabled()
    assert not panel.is_dirty()
