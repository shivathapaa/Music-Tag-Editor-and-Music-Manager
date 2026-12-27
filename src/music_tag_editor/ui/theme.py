"""Light/dark appearance."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ..settings import Theme
from . import icons

_native_style: list[str] = []  # the platform's default style, remembered once


def apply_theme(theme: Theme) -> None:
    """Follow the system appearance, or force light/dark."""
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    hints = app.styleHints()
    if theme is Theme.LIGHT:
        hints.setColorScheme(Qt.ColorScheme.Light)
    elif theme is Theme.DARK:
        hints.setColorScheme(Qt.ColorScheme.Dark)
    else:
        hints.unsetColorScheme()
    fit_style_to_scheme(app)
    icons.clear_cache()


def fit_style_to_scheme(app: QApplication) -> None:
    """The classic Windows style has no dark palette; Fusion does."""
    if sys.platform != "win32":
        return
    style = app.style()
    if not _native_style and style is not None:
        _native_style.append(style.name().lower())
    if _native_style != ["windowsvista"]:
        return
    dark = app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    app.setStyle("fusion" if dark else "windowsvista")
