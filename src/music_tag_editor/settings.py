"""Typed access to the user's preferences (an INI file, see :mod:`music_tag_editor.paths`)."""

from __future__ import annotations

import json
import os
from enum import StrEnum
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QObject, QSettings, Signal

from . import paths

MAX_RECENT = 10


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class Settings(QObject):
    """Preferences with defaults. Emits :attr:`changed` with the key after each write."""

    changed = Signal(str)

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        file = path or paths.settings_file()
        self._qs = QSettings(os.fspath(file), QSettings.Format.IniFormat)

    # ------------------------------------------------------------------ primitives
    def _get(self, key: str, default: Any, kind: type) -> Any:
        value = self._qs.value(key, default)
        if value is None:
            return default
        try:
            if kind is bool:
                if isinstance(value, str):
                    return value.strip().lower() in ("1", "true", "yes", "on")
                return bool(value)
            return kind(value)
        except (TypeError, ValueError):
            return default

    def _set(self, key: str, value: Any) -> None:
        self._qs.setValue(key, value)
        self.changed.emit(key)

    def _get_list(self, key: str) -> list[str]:
        raw = self._qs.value(key, "")
        try:
            data = json.loads(raw) if isinstance(raw, str) and raw else []
        except ValueError:
            return []
        return [str(x) for x in data] if isinstance(data, list) else []

    def _set_list(self, key: str, values: list[str]) -> None:
        self._set(key, json.dumps(values, ensure_ascii=False))

    def get_bytes(self, key: str) -> QByteArray | None:
        value = self._qs.value(key)
        return value if isinstance(value, QByteArray) and not value.isEmpty() else None

    def set_bytes(self, key: str, value: QByteArray) -> None:
        self._qs.setValue(key, value)

    def get_text(self, key: str, default: str = "") -> str:
        return str(self._get(key, default, str))

    def set_text(self, key: str, value: str) -> None:
        self._set(key, value)

    def sync(self) -> None:
        self._qs.sync()

    def file_path(self) -> str:
        return self._qs.fileName()

    # ------------------------------------------------------------------ appearance
    @property
    def theme(self) -> Theme:
        try:
            return Theme(self._get("appearance/theme", Theme.SYSTEM.value, str))
        except ValueError:
            return Theme.SYSTEM

    @theme.setter
    def theme(self, value: Theme) -> None:
        self._set("appearance/theme", value.value)

    # ---------------------------------------------------------------------- saving
    @property
    def id3v23(self) -> bool:
        """Write ID3v2.3 (widest compatibility: Windows, older players, cars) instead of v2.4."""
        return bool(self._get("saving/id3v23", True, bool))

    @id3v23.setter
    def id3v23(self, value: bool) -> None:
        self._set("saving/id3v23", value)

    @property
    def preserve_mtime(self) -> bool:
        return bool(self._get("saving/preserve_mtime", False, bool))

    @preserve_mtime.setter
    def preserve_mtime(self, value: bool) -> None:
        self._set("saving/preserve_mtime", value)

    @property
    def filename_replacement(self) -> str:
        """What replaces characters that are not allowed in file names ("" removes them)."""
        value = str(self._get("saving/filename_replacement", "", str))
        return value if value in ("", "_", "-", " ") else ""

    @filename_replacement.setter
    def filename_replacement(self, value: str) -> None:
        self._set("saving/filename_replacement", value)

    @property
    def confirm_trash(self) -> bool:
        return bool(self._get("general/confirm_trash", True, bool))

    @confirm_trash.setter
    def confirm_trash(self, value: bool) -> None:
        self._set("general/confirm_trash", value)

    # --------------------------------------------------------------------- library
    @property
    def reopen_last_library(self) -> bool:
        return bool(self._get("library/reopen_last", True, bool))

    @reopen_last_library.setter
    def reopen_last_library(self, value: bool) -> None:
        self._set("library/reopen_last", value)

    @property
    def library_roots(self) -> list[str]:
        return self._get_list("library/roots")

    @library_roots.setter
    def library_roots(self, roots: list[str]) -> None:
        self._set_list("library/roots", roots)

    @property
    def recent_folders(self) -> list[str]:
        return self._get_list("library/recent")

    def add_recent_folder(self, folder: str) -> None:
        folder = os.path.normpath(folder)
        recent = [f for f in self.recent_folders if os.path.normcase(f) != os.path.normcase(folder)]
        self._set_list("library/recent", [folder, *recent][:MAX_RECENT])

    def clear_recent_folders(self) -> None:
        self._set_list("library/recent", [])

    # --------------------------------------------------------------------- updates
    @property
    def check_updates(self) -> bool:
        return bool(self._get("updates/check_automatically", True, bool))

    @check_updates.setter
    def check_updates(self, value: bool) -> None:
        self._set("updates/check_automatically", value)

    @property
    def last_update_check(self) -> float:
        return float(self._get("updates/last_check", 0.0, float))

    @last_update_check.setter
    def last_update_check(self, value: float) -> None:
        self._set("updates/last_check", value)

    @property
    def dismissed_version(self) -> str:
        return str(self._get("updates/dismissed_version", "", str))

    @dismissed_version.setter
    def dismissed_version(self, value: str) -> None:
        self._set("updates/dismissed_version", value)

    # ---------------------------------------------------------------------- player
    @property
    def volume(self) -> int:
        return max(0, min(100, int(self._get("player/volume", 80, int))))

    @volume.setter
    def volume(self, value: int) -> None:
        self._set("player/volume", int(value))

    # ------------------------------------------------------------- tool histories
    def history(self, name: str) -> list[str]:
        return self._get_list(f"history/{name}")

    def remember(self, name: str, value: str, limit: int = 10) -> None:
        if not value:
            return
        items = [value, *(v for v in self.history(name) if v != value)]
        self._set_list(f"history/{name}", items[:limit])
