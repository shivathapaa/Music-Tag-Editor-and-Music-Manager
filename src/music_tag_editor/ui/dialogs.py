"""Settings, operation history, about and crash dialogs."""

from __future__ import annotations

import platform
from datetime import datetime

import mutagen
from PySide6 import QtCore
from PySide6.QtCore import Qt, Signal, qVersion
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, NADIRA_URL, REPO_URL, __version__, paths
from ..core.fileops import Journal, JournalEntry
from ..settings import Settings, Theme
from . import desktop, formatting, icons


def _pyside_version() -> str:
    # Not in the type stubs; works in frozen builds where package metadata may be absent.
    return str(getattr(QtCore, "__version__", "?"))


def version_report() -> str:
    """Versions for bug reports and the About box."""
    return "\n".join(
        [
            f"{APP_NAME} {__version__}",
            f"Python {platform.python_version()} · Qt {qVersion()} · PySide6 {_pyside_version()}",
            f"mutagen {mutagen.version_string}",
            f"{platform.system()} {platform.release()} ({platform.machine()})",
        ]
    )


class SettingsDialog(QDialog):
    check_updates_now = Signal()
    clear_cache_requested = Signal()

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._settings = settings

        self._theme = QComboBox(self)
        for label, theme in (
            ("System", Theme.SYSTEM),
            ("Light", Theme.LIGHT),
            ("Dark", Theme.DARK),
        ):
            self._theme.addItem(label, theme.value)
        self._theme.setCurrentIndex(max(0, self._theme.findData(settings.theme.value)))

        self._id3 = QComboBox(self)
        self._id3.addItem("ID3v2.3 — works everywhere (recommended)", True)
        self._id3.addItem("ID3v2.4 — newer, less widely supported", False)
        self._id3.setCurrentIndex(0 if settings.id3v23 else 1)
        self._mtime = QCheckBox("Keep the file modification date when saving tags", self)
        self._mtime.setChecked(settings.preserve_mtime)
        self._replacement = QComboBox(self)
        for label, value in (
            ("Remove them", ""),
            ("Replace with _", "_"),
            ("Replace with -", "-"),
            ("Replace with a space", " "),
        ):
            self._replacement.addItem(label, value)
        self._replacement.setCurrentIndex(
            max(0, self._replacement.findData(settings.filename_replacement))
        )
        self._replacement.setToolTip('Characters such as : ? * " < > | are not allowed in names.')
        self._confirm_trash = QCheckBox("Ask before moving files to the Trash", self)
        self._confirm_trash.setChecked(settings.confirm_trash)

        self._reopen = QCheckBox("Reopen the last library on startup", self)
        self._reopen.setChecked(settings.reopen_last_library)
        clear_cache = QPushButton("Clear Library Cache", self)
        clear_cache.setToolTip("Forget the stored tags; the next load reads every file again.")
        clear_cache.clicked.connect(self.clear_cache_requested)

        self._updates = QCheckBox("Check for updates automatically (once a day)", self)
        self._updates.setChecked(settings.check_updates)
        check_now = QPushButton("Check Now", self)
        check_now.clicked.connect(self.check_updates_now)

        appearance = QGroupBox("Appearance", self)
        form = QFormLayout(appearance)
        form.addRow("Theme", self._theme)

        saving = QGroupBox("Saving", self)
        form = QFormLayout(saving)
        form.addRow("MP3 tags", self._id3)
        form.addRow("", self._mtime)
        form.addRow("Invalid characters in file names", self._replacement)
        form.addRow("", self._confirm_trash)

        library = QGroupBox("Library", self)
        form = QFormLayout(library)
        form.addRow(self._reopen)
        row = QHBoxLayout()
        row.addWidget(clear_cache)
        open_data = QPushButton("Open Data Folder", self)
        open_data.clicked.connect(lambda: desktop.open_folder(str(paths.data_dir())))
        row.addWidget(open_data)
        row.addStretch(1)
        form.addRow(row)

        updates = QGroupBox("Updates", self)
        form = QFormLayout(updates)
        row = QHBoxLayout()
        row.addWidget(self._updates, 1)
        row.addWidget(check_now)
        form.addRow(row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        for box in (appearance, saving, library, updates):
            layout.addWidget(box)
        layout.addWidget(buttons)

    def accept(self) -> None:
        s = self._settings
        s.theme = Theme(self._theme.currentData())
        s.id3v23 = bool(self._id3.currentData())
        s.preserve_mtime = self._mtime.isChecked()
        s.filename_replacement = str(self._replacement.currentData())
        s.confirm_trash = self._confirm_trash.isChecked()
        s.reopen_last_library = self._reopen.isChecked()
        s.check_updates = self._updates.isChecked()
        s.sync()
        super().accept()


class HistoryDialog(QDialog):
    """Past file operations (renames, moves, copies) from the journal, with Undo."""

    undo_requested = Signal(object)  # JournalEntry

    def __init__(self, journal: Journal, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Operation History")
        self.resize(640, 380)
        self._journal = journal
        self._tree = QTreeWidget(self)
        self._tree.setHeaderLabels(["When", "Operation", "Files", "Status"])
        self._tree.setRootIsDecorated(False)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self._tree.header()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setStretchLastSection(False)
        self._tree.itemSelectionChanged.connect(self._update_buttons)
        self._tree.itemDoubleClicked.connect(lambda *_: self._undo())

        note = QLabel(
            "File operations are recorded so they can be undone, even after restarting. "
            "Tag edits can be undone with Edit ▸ Undo while the app is open.",
            self,
        )
        note.setWordWrap(True)
        self._undo_button = QPushButton(icons.icon("undo"), "Undo Operation", self)
        self._undo_button.clicked.connect(self._undo)
        close = QPushButton("Close", self)
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._undo_button)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(note)
        layout.addWidget(self._tree, 1)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self) -> None:
        self._tree.clear()
        for entry in reversed(self._journal.entries()):
            when = datetime.fromtimestamp(entry.created).strftime("%Y-%m-%d %H:%M")
            status = "Undone" if entry.undone else ""
            item = QTreeWidgetItem([when, entry.title, f"{entry.count:,}", status])
            item.setData(0, Qt.ItemDataRole.UserRole, entry)
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if entry.undone:
                for col in range(4):
                    item.setForeground(col, self.palette().placeholderText())
            self._tree.addTopLevelItem(item)
        for col in (0, 2, 3):
            self._tree.resizeColumnToContents(col)
        first = self._tree.topLevelItem(0)
        if first is not None:
            self._tree.setCurrentItem(first)
        self._update_buttons()

    def _selected(self) -> JournalEntry | None:
        item = self._tree.currentItem()
        entry = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        return entry if isinstance(entry, JournalEntry) else None

    def _update_buttons(self) -> None:
        entry = self._selected()
        self._undo_button.setEnabled(entry is not None and not entry.undone)

    def _undo(self) -> None:
        entry = self._selected()
        if entry is None or entry.undone:
            return
        latest = self._journal.last_undoable()
        if latest is not None and latest.id != entry.id:
            answer = QMessageBox.question(
                self,
                "Undo Older Operation?",
                "Later operations may have changed the same files. Files that are no longer "
                "where this operation left them are skipped.\n\nUndo it anyway?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.undo_requested.emit(entry)
        self.accept()


class CrashDialog(QDialog):
    """Shown for unexpected errors: what happened, with details to copy into a report."""

    def __init__(self, summary: str, details: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Unexpected Error")
        self.resize(620, 420)
        self._details = f"{details.rstrip()}\n\n{version_report()}"
        heading = QLabel(f"<b>Something went wrong.</b><br>{_escape(summary)}", self)
        heading.setWordWrap(True)
        hint = QLabel(
            "Your files were not changed by this error unless a save was in progress. "
            "If it keeps happening, please report it with the details below.",
            self,
        )
        hint.setWordWrap(True)
        text = QPlainTextEdit(self._details, self)
        text.setReadOnly(True)
        text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)

        copy = QPushButton(icons.icon("copy"), "Copy Details", self)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self._details))
        report = QPushButton("Report Issue…", self)
        report.clicked.connect(lambda: desktop.open_url(f"{REPO_URL}/issues/new/choose"))
        logs = QPushButton("Open Log Folder", self)
        logs.clicked.connect(lambda: desktop.open_folder(str(paths.log_dir())))
        close = QPushButton("Close", self)
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        for b in (copy, report, logs):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(hint)
        layout.addWidget(text, 1)
        layout.addLayout(buttons)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def show_about(parent: QWidget) -> None:
    QMessageBox.about(
        parent,
        f"About {APP_NAME}",
        f"<h3>{APP_NAME} {__version__}</h3>"
        "<p>Edit tags, artwork and file names, organize folders and find duplicates "
        "across your whole music library.</p>"
        f'<p><a href="{REPO_URL}">{REPO_URL.removeprefix("https://")}</a></p>'
        "<p>Free software under the GNU General Public License v3 or later.<br>"
        "Built with Qt, PySide6, mutagen and mediafile.</p>"
        f'<p>From the same developer: <a href="{NADIRA_URL}">Nadira</a>, '
        "a music player for the music you own.</p>"
        f"<p><small>{_escape(version_report()).replace(chr(10), '<br>')}</small></p>",
    )


def confirm(parent: QWidget, title: str, text: str, action: str) -> bool:
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    ok = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(ok)
    box.exec()
    return box.clickedButton() is ok


def summarize_failures(failures: list[tuple[str, str]], limit: int = 8) -> str:
    lines = [f"• {path}\n   {message}" for path, message in failures[:limit]]
    if len(failures) > limit:
        lines.append(f"…and {formatting.count(len(failures) - limit, 'more file')}")
    return "\n".join(lines)
