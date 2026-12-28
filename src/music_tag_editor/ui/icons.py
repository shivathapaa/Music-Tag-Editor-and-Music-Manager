"""Icons: the platform's own theme icons (SF Symbols on macOS, Fluent on Windows, the desktop
icon theme on Linux) with Qt's built-in style icons as a fallback.

A few names have no fallback: Qt's style has nothing that reads as "paste" or "picture", and a
plain text button is clearer than a misleading picture.
"""

from __future__ import annotations

import sys
from functools import cache
from typing import NamedTuple

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QStyle

from .. import paths

_T = QIcon.ThemeIcon
_S = QStyle.StandardPixmap


class Native(NamedTuple):
    """An icon Qt has no common name for, named as each platform's own icon set names it.

    Qt passes a name it doesn't know to SF Symbols on macOS, and draws a one-character name as
    that glyph of Segoe Fluent Icons (Windows 11) or Segoe MDL2 Assets (Windows 10). Elsewhere
    the names are looked up in the desktop's icon theme, in order.
    """

    macos: str
    windows: str
    freedesktop: tuple[str, ...]

    def names(self) -> tuple[str, ...]:
        if sys.platform == "darwin":
            return (self.macos,)
        if sys.platform == "win32":
            return (self.windows,)
        return self.freedesktop


_ICONS: dict[str, tuple[QIcon.ThemeIcon | Native, QStyle.StandardPixmap | None]] = {
    "open-folder": (_T.FolderOpen, _S.SP_DirOpenIcon),
    "add-folder": (_T.FolderNew, _S.SP_FileDialogNewFolder),
    "add-files": (_T.DocumentOpen, _S.SP_FileIcon),
    "reload": (_T.ViewRefresh, _S.SP_BrowserReload),
    "save": (_T.DocumentSave, _S.SP_DialogSaveButton),
    "revert": (_T.DocumentRevert, _S.SP_DialogResetButton),
    "undo": (_T.EditUndo, _S.SP_ArrowBack),
    "search": (_T.SystemSearch, _S.SP_FileDialogContentsView),
    "clear": (_T.EditClear, _S.SP_LineEditClearButton),
    "delete": (_T.EditDelete, _S.SP_TrashIcon),
    "play": (_T.MediaPlaybackStart, _S.SP_MediaPlay),
    "pause": (_T.MediaPlaybackPause, _S.SP_MediaPause),
    "stop": (_T.MediaPlaybackStop, _S.SP_MediaStop),
    "next": (_T.MediaSkipForward, _S.SP_MediaSkipForward),
    "previous": (_T.MediaSkipBackward, _S.SP_MediaSkipBackward),
    "volume": (_T.AudioVolumeHigh, _S.SP_MediaVolume),
    "muted": (_T.AudioVolumeMuted, _S.SP_MediaVolumeMuted),
    "image": (_T.InsertImage, None),
    "copy": (_T.EditCopy, None),
    "paste": (_T.EditPaste, None),
    "export": (_T.DocumentSaveAs, None),
    "info": (_T.DialogInformation, _S.SP_MessageBoxInformation),
    "warning": (_T.DialogWarning, _S.SP_MessageBoxWarning),
    "error": (_T.DialogError, _S.SP_MessageBoxCritical),
    "update": (_T.SoftwareUpdateAvailable, _S.SP_ArrowUp),
    "properties": (_T.DocumentProperties, _S.SP_FileDialogInfoView),
    "reveal": (_T.FolderOpen, _S.SP_DirLinkIcon),
    "close": (_T.WindowClose, _S.SP_TitleBarCloseButton),
    "help": (_T.HelpAbout, _S.SP_DialogHelpButton),
    # The tools (Segoe glyphs: Rename, MoveToFolder, Font, Tag, Copy, Filter).
    "rename": (Native("pencil", "\ue8ac", ("edit-rename", "document-edit")), None),
    "organize": (
        Native("folder.badge.gearshape", "\ue8de", ("folder-move", "folder")),
        _S.SP_DirIcon,
    ),
    "from-filename": (Native("text.insert", "\ue8d2", ("insert-text",)), None),
    "tag-tools": (Native("tag", "\ue8ec", ("tag", "document-properties")), None),
    "duplicates": (Native("doc.on.doc", "\ue8c8", ("edit-copy",)), None),
    "sort-files": (
        Native("line.3.horizontal.decrease", "\ue71c", ("view-filter", "view-sort-ascending")),
        None,
    ),
}


@cache
def icon(name: str) -> QIcon:
    theme, fallback = _ICONS[name]
    for theme_name in theme.names() if isinstance(theme, Native) else (theme,):
        themed = QIcon.fromTheme(theme_name)
        if not themed.isNull():
            return themed
    style = QApplication.style()
    if fallback is None or style is None:
        return QIcon()
    return style.standardIcon(fallback)


@cache
def app_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        png = paths.resource(f"icons/app-{size}.png")
        if png.is_file():
            result.addFile(str(png))
    svg = paths.resource("icons/app.svg")
    if result.isNull() and svg.is_file():
        result.addFile(str(svg))
    return result


def clear_cache() -> None:
    """Forget resolved icons (after a theme change)."""
    icon.cache_clear()
