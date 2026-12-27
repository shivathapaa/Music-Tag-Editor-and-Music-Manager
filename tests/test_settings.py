"""Preferences: defaults, a round trip through the INI file, and values that make no sense."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from music_tag_editor import paths
from music_tag_editor.settings import MAX_RECENT, Settings, Theme


def test_the_default_file_is_inside_the_test_profile(app_home: Path) -> None:
    assert paths.config_dir() == app_home
    settings = Settings()
    assert Path(settings.file_path()) == app_home / "settings.ini"
    settings.volume = 10
    settings.sync()
    assert (app_home / "settings.ini").is_file()


def test_defaults(tmp_path: Path) -> None:
    s = Settings(tmp_path / "settings.ini")
    assert s.theme is Theme.SYSTEM
    assert s.id3v23 is True
    assert s.preserve_mtime is False
    assert s.filename_replacement == ""
    assert s.confirm_trash is True
    assert s.reopen_last_library is True
    assert s.library_roots == []
    assert s.recent_folders == []
    assert s.check_updates is True
    assert s.last_update_check == 0.0
    assert s.dismissed_version == ""
    assert s.volume == 80
    assert s.history("rename") == []
    assert s.get_bytes("window/geometry") is None
    assert s.get_text("anything", "fallback") == "fallback"


def test_everything_survives_a_restart(tmp_path: Path) -> None:
    file = tmp_path / "settings.ini"
    roots = [str(tmp_path / "Müsic, Vol. 1"), str(tmp_path / 'say "hi"; ok=1')]
    s = Settings(file)
    s.theme = Theme.DARK
    s.id3v23 = False
    s.preserve_mtime = True
    s.filename_replacement = "_"
    s.confirm_trash = False
    s.reopen_last_library = False
    s.library_roots = roots
    s.add_recent_folder(roots[1])
    s.add_recent_folder(roots[0])
    s.check_updates = False
    s.last_update_check = 1_767_225_600.25
    s.dismissed_version = "2.1.0"
    s.volume = 35
    s.remember("rename", "{track:02} - {title}")
    s.remember("rename", "{artist}, {title}")
    s.set_bytes("window/geometry", QByteArray(b"\x00\x01binary\xff"))
    s.set_text("window/splitter", "a,b")
    s.sync()

    again = Settings(file)
    assert again.theme is Theme.DARK
    assert again.id3v23 is False
    assert again.preserve_mtime is True
    assert again.filename_replacement == "_"
    assert again.confirm_trash is False
    assert again.reopen_last_library is False
    assert again.library_roots == roots
    assert again.recent_folders == [os.path.normpath(r) for r in roots]
    assert again.check_updates is False
    assert again.last_update_check == 1_767_225_600.25
    assert again.dismissed_version == "2.1.0"
    assert again.volume == 35
    assert again.history("rename") == ["{artist}, {title}", "{track:02} - {title}"]
    assert again.get_bytes("window/geometry") == QByteArray(b"\x00\x01binary\xff")
    assert again.get_text("window/splitter") == "a,b"


def test_nonsense_in_the_file_falls_back_to_defaults(tmp_path: Path) -> None:
    file = tmp_path / "settings.ini"
    raw = QSettings(str(file), QSettings.Format.IniFormat)
    for key, value in {
        "appearance/theme": "purple",
        "saving/filename_replacement": "/",
        "saving/id3v23": "nope",
        "general/confirm_trash": "0",
        "library/reopen_last": "yes",
        "library/roots": "not json",
        "library/recent": '{"a": 1}',
        "updates/last_check": "yesterday",
        "player/volume": "loud",
        "history/rename": "[1, 2",
    }.items():
        raw.setValue(key, value)
    raw.sync()

    s = Settings(file)
    assert s.theme is Theme.SYSTEM
    assert s.filename_replacement == ""
    assert s.id3v23 is False
    assert s.confirm_trash is False
    assert s.reopen_last_library is True
    assert s.library_roots == []
    assert s.recent_folders == []
    assert s.last_update_check == 0.0
    assert s.volume == 80
    assert s.history("rename") == []

    s.volume = 250
    assert s.volume == 100
    s.volume = -5
    assert s.volume == 0


def test_recent_folders_are_unique_newest_first_and_limited(tmp_path: Path) -> None:
    s = Settings(tmp_path / "settings.ini")
    folders = [str(tmp_path / f"Music {n}") for n in range(MAX_RECENT + 2)]
    for folder in folders:
        s.add_recent_folder(folder)
    assert s.recent_folders == folders[::-1][:MAX_RECENT]

    s.add_recent_folder(folders[5] + os.sep)  # the same folder, written differently
    assert s.recent_folders[0] == folders[5]
    assert s.recent_folders.count(folders[5]) == 1
    assert len(s.recent_folders) == MAX_RECENT

    s.clear_recent_folders()
    assert s.recent_folders == []


def test_tool_histories_keep_the_latest_distinct_entries(tmp_path: Path) -> None:
    s = Settings(tmp_path / "settings.ini")
    for value in ("a", "b", "a", ""):
        s.remember("parse", value)
    assert s.history("parse") == ["a", "b"]
    for n in range(5):
        s.remember("short", str(n), limit=3)
    assert s.history("short") == ["4", "3", "2"]
    assert s.history("other") == []


def test_every_change_is_announced(tmp_path: Path) -> None:
    s = Settings(tmp_path / "settings.ini")
    keys: list[str] = []
    s.changed.connect(keys.append)
    s.theme = Theme.LIGHT
    s.volume = 20
    s.add_recent_folder(str(tmp_path))
    s.remember("rename", "{title}")
    assert keys == ["appearance/theme", "player/volume", "library/recent", "history/rename"]
