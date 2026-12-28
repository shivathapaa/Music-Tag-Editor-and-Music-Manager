"""The main window: library table, tag editor, player, menus and the actions behind them."""

from __future__ import annotations

import contextlib
import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)
from send2trash import send2trash

from .. import APP_NAME, NADIRA_URL, REPO_URL, __version__, paths
from ..core import fileops
from ..core.edits import EditOptions, EditRecord, EditResult, FileEdit, apply_edits, undo_edits
from ..core.formats import AUDIO_EXTENSIONS
from ..core.track import Track
from ..settings import Settings
from . import desktop, formatting, icons
from .dialogs import (
    CrashDialog,
    HistoryDialog,
    SettingsDialog,
    confirm,
    show_about,
    summarize_failures,
)
from .editor_panel import COMPLETION_FIELDS, EditorPanel
from .library import Library
from .library_model import LibraryModel
from .library_view import LibraryView
from .theme import apply_theme
from .tools.duplicates import TRASH_NAME, DuplicatesDialog
from .tools.rename import OrganizeDialog, RenameDialog
from .tools.sort_files import SortFilesDialog
from .tools.tag_tools import TagsFromFilenameDialog, TagToolsDialog
from .update_check import UpdateChecker, UpdateInfo, due
from .widgets import MessageBar, TaskIndicator
from .workers import TaskContext, TaskManager

log = logging.getLogger(__name__)

try:
    from .player import PlayerBar

    PLAYER_ERROR = ""
except ImportError as exc:  # Qt Multimedia needs the system's audio libraries (libpulse on Linux)
    from .player_unavailable import PlayerBar  # type: ignore[assignment]

    PLAYER_ERROR = str(exc)

SEARCH_HELP = (
    "Search titles, artists, albums, genres, years, comments and file names.\n\n"
    "artist:daft   only in one field (title, album, genre, year, file, folder…)\n"
    '"get lucky"   an exact phrase\n'
    "-live         leave out matches\n"
    "year:>=2000   compare numbers (year, track, bpm, bitrate, duration)\n"
    "missing:art   files without artwork; has:lyrics, missing:genre…"
)


@dataclass(slots=True)
class UndoEntry:
    label: str
    records: list[EditRecord] = field(default_factory=list)
    journal_id: str | None = None


class _LogBridge(QObject, logging.Handler):
    """Forwards warnings from any thread to the Activity panel."""

    message = Signal(str, str)

    def __init__(self) -> None:
        QObject.__init__(self)
        logging.Handler.__init__(self, logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:  # type: ignore[override]
        with contextlib.suppress(RuntimeError):  # the window is already gone
            self.message.emit(record.levelname.lower(), record.getMessage())


class SearchField(QLineEdit):
    """The library search. Its placeholder shows a few filters when there is room for them."""

    escape_pressed = Signal()
    down_pressed = Signal()

    PLACEHOLDER = "Search  (artist:name  -word  year:>2000)"
    SHORT_PLACEHOLDER = "Search"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(200)
        self.setMaximumWidth(460)
        self.setPlaceholderText(self.PLACEHOLDER)

    def sizeHint(self) -> QSize:
        return QSize(self.maximumWidth(), super().sizeHint().height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # The search icon sits at the start and the clear button at the end, each about as
        # wide as the field is high.
        room = self.width() - 2 * self.height()
        long_fits = self.fontMetrics().horizontalAdvance(self.PLACEHOLDER) <= room
        self.setPlaceholderText(self.PLACEHOLDER if long_fits else self.SHORT_PLACEHOLDER)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.clear()
            self.escape_pressed.emit()
            return
        if event.key() == Qt.Key.Key_Down:
            self.down_pressed.emit()
            return
        super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.tasks = TaskManager(self)
        self.journal = fileops.Journal(paths.journal_file())
        self.model = LibraryModel(self)
        self.library = Library(self.model, self.tasks, str(paths.cache_file()), self)
        self.view = LibraryView(self.model, self)
        self.editor = EditorPanel(self.tasks, self)
        self.player = PlayerBar(settings, self._neighbour, self)
        if not self.player.available:
            log.warning("Audio playback is not available. %s", PLAYER_ERROR)
            self.player.hide()
        self.message_bar = MessageBar(self)
        self.updates = UpdateChecker(self)
        self._undo: list[UndoEntry] = []
        self._writing = 0
        self._when_idle: list[Callable[[], None]] = []
        self._editor_paths: list[str] = []
        self._suppress_selection = False
        self._manual_update_check = False
        self._scan_started_at = 0.0

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.setAcceptDrops(True)
        self.setUnifiedTitleAndToolBarOnMac(True)
        self._build_central()
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()
        self._build_activity()
        self._connect()
        self._restore_state()
        self._update_stack()
        self._update_actions()

    # ======================================================================= building
    def _build_central(self) -> None:
        self.stack = QStackedWidget(self)
        self.welcome = self._build_welcome()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.view)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(self.editor)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(0, False)
        self.splitter.setSizes([900, 380])

        separator = QFrame(self)
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.message_bar)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(separator)
        layout.addWidget(self.player)
        self.setCentralWidget(central)

    def _build_welcome(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.addStretch(2)
        logo = QLabel(page)
        logo.setPixmap(icons.app_icon().pixmap(96, 96))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel(APP_NAME, page)
        font = title.font()
        font.setPointSizeF(font.pointSizeF() * 1.6)
        font.setBold(True)
        title.setFont(font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.welcome_text = QLabel(page)
        self.welcome_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.welcome_text.setWordWrap(True)
        open_button = QPushButton(icons.icon("open-folder"), "Open Music Folder…", page)
        open_button.setDefault(True)
        open_button.setMinimumWidth(220)
        open_button.clicked.connect(self.open_folder)
        hint = QLabel("You can also drop folders or files onto this window.", page)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setEnabled(False)
        self.recent_box = QVBoxLayout()
        self.recent_box.setSpacing(2)
        for w in (logo, title, self.welcome_text):
            layout.addWidget(w)
        layout.addSpacing(12)
        layout.addWidget(open_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        layout.addSpacing(16)
        layout.addLayout(self.recent_box)
        layout.addStretch(3)
        return page

    def _action(
        self,
        text: str,
        slot: Callable[[], object],
        shortcut: QKeySequence | QKeySequence.StandardKey | str | list[QKeySequence] | None = None,
        *,
        icon: str | None = None,
        label: str | None = None,
        tip: str | None = None,
        role: QAction.MenuRole | None = None,
    ) -> QAction:
        """An action named *text* in menus and *label* (if given) on the toolbar."""
        action = QAction(text, self)
        if icon:
            action.setIcon(icons.icon(icon))
        if label:
            action.setIconText(label)
        if isinstance(shortcut, (list, QKeySequence.StandardKey)):
            action.setShortcuts(shortcut)
        elif shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        if tip:
            action.setStatusTip(tip)
            action.setToolTip(tip)
        if role is not None:
            action.setMenuRole(role)
        action.triggered.connect(lambda: slot())  # noqa: PLW0108 - drop the "checked" argument
        self.addAction(action)  # shortcuts work even when the menu bar is hidden
        return action

    def _build_actions(self) -> None:
        a = self._action
        std = QKeySequence.StandardKey
        self.act_open = a(
            "Open Folder…",
            self.open_folder,
            std.Open,
            icon="open-folder",
            tip="Open a music folder as the library",
        )
        self.act_add_folder = a(
            "Add Folder…",
            self.add_folder,
            "Ctrl+Shift+O",
            icon="add-folder",
            tip="Add another folder to the library",
        )
        self.act_add_files = a("Add Files…", self.add_files, icon="add-files")
        self.act_reload = a(
            "Reload",
            self.reload,
            [QKeySequence("F5"), QKeySequence("Ctrl+R")],
            icon="reload",
            tip="Look for new, changed and removed files",
        )
        self.act_close_library = a("Close Library", self.close_library)
        reveal = {"darwin": "Show in Finder", "win32": "Show in Explorer"}.get(
            sys.platform, "Show in File Manager"
        )
        self.act_reveal = a(reveal, self.reveal_current, "Ctrl+Shift+R", icon="reveal")
        self.act_settings = a(
            "Settings…",
            self.show_settings,
            std.Preferences if sys.platform == "darwin" else "Ctrl+,",
            role=QAction.MenuRole.PreferencesRole,
        )
        self.act_quit = a("Quit", self.close, std.Quit, role=QAction.MenuRole.QuitRole)

        self.act_save = a(
            "Save", self.save, std.Save, icon="save", tip="Write the changes to the files"
        )
        self.act_revert = a("Revert Changes", self.editor.revert, icon="revert")
        # The menu says what will be undone; the toolbar button keeps its short name.
        self.act_undo = a("Undo", self.undo, std.Undo, icon="undo", label="Undo")
        self.act_history = a("Operation History…", self.show_history)
        self.act_find = a("Find", self.focus_search, std.Find, icon="search")
        self.act_trash = a(
            f"Move to {TRASH_NAME}…",
            self.trash_selected,
            [QKeySequence(std.Delete), QKeySequence("Ctrl+Backspace")],
            icon="delete",
        )
        self.act_copy_path = a("Copy File Path", self.copy_paths, icon="copy")

        self.act_rename = a(
            "Rename Files…",
            lambda: self.open_tool(RenameDialog),
            "Ctrl+Shift+N",
            icon="rename",
            label="Rename",
            tip="Rename files from their tags",
        )
        self.act_organize = a(
            "Organize into Folders…",
            lambda: self.open_tool(OrganizeDialog),
            icon="organize",
            label="Organize",
            tip="Move or copy files into folders named after their artist, album and more",
        )
        self.act_from_filename = a(
            "Tags from File Names…",
            lambda: self.open_tool(TagsFromFilenameDialog),
            icon="from-filename",
            label="Tags from Names",
            tip="Fill in tags from the file names",
        )
        self.act_tag_tools = a(
            "Tag Tools…",
            lambda: self.open_tool(TagToolsDialog),
            "Ctrl+T",
            icon="tag-tools",
            tip="Fix capitalization, find and replace, clean up spaces and number tracks",
        )
        self.act_duplicates = a(
            "Find Duplicates…",
            lambda: self.open_tool(DuplicatesDialog),
            icon="duplicates",
            label="Duplicates",
            tip="Find copies of the same song and keep the best one",
        )
        self.act_sort_files = a(
            "Sort Files by Type…",
            lambda: self.open_tool(SortFilesDialog),
            icon="sort-files",
            label="Sort by Type",
            tip="Move or copy files of chosen types, such as images or playlists, to a folder",
        )

        self.act_play = a("Play / Pause", self.play_pause, "Space", icon="play")
        self.act_next = a("Next Track", self.player.next, "Ctrl+Right", icon="next")
        self.act_previous = a("Previous Track", self.player.previous, "Ctrl+Left", icon="previous")
        self.act_stop = a("Stop", self.player.stop, icon="stop")

        self.act_show_editor = a("Show Tag Editor", self._toggle_editor, "Ctrl+E")
        self.act_show_editor.setCheckable(True)
        self.act_show_editor.setChecked(True)

        self.act_guide = a("User Guide", lambda: desktop.open_url(f"{REPO_URL}#readme"))
        self.act_updates = a(
            "Check for Updates…", lambda: self.check_updates(manual=True), icon="update"
        )
        self.act_report = a(
            "Report an Issue…", lambda: desktop.open_url(f"{REPO_URL}/issues/new/choose")
        )
        self.act_logs = a("Open Log Folder", lambda: desktop.open_folder(str(paths.log_dir())))
        self.act_nadira = a(
            "Get Nadira, a Music Player",
            lambda: desktop.open_url(f"{NADIRA_URL}download/"),
            tip="A music player for the music you own, by the same developer (opens its website)",
        )
        self.act_about = a(
            f"About {APP_NAME}", lambda: show_about(self), role=QAction.MenuRole.AboutRole
        )
        self.act_about_qt = a("About Qt", QApplication.aboutQt, role=QAction.MenuRole.AboutQtRole)

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        file_menu.addAction(self.act_open)
        file_menu.addAction(self.act_add_folder)
        file_menu.addAction(self.act_add_files)
        self.recent_menu = file_menu.addMenu("Open Recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        file_menu.addSeparator()
        file_menu.addAction(self.act_reload)
        file_menu.addAction(self.act_close_library)
        file_menu.addSeparator()
        file_menu.addAction(self.act_reveal)
        file_menu.addSeparator()
        file_menu.addAction(self.act_settings)
        file_menu.addSeparator()
        file_menu.addAction(self.act_quit)

        edit_menu = bar.addMenu("&Edit")
        edit_menu.addAction(self.act_undo)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_save)
        edit_menu.addAction(self.act_revert)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_find)
        edit_menu.addAction(self.act_copy_path)
        edit_menu.addAction(self.act_trash)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_history)

        tools_menu = bar.addMenu("&Tools")
        for act in (self.act_rename, self.act_organize, self.act_from_filename):
            tools_menu.addAction(act)
        tools_menu.addAction(self.act_tag_tools)
        tools_menu.addSeparator()
        tools_menu.addAction(self.act_duplicates)
        tools_menu.addAction(self.act_sort_files)

        play_menu = bar.addMenu("&Playback")
        for act in (self.act_play, self.act_stop, self.act_next, self.act_previous):
            play_menu.addAction(act)
            act.setEnabled(self.player.available)

        view_menu = bar.addMenu("&View")
        self.columns_menu = view_menu.addMenu("Columns")
        self.columns_menu.aboutToShow.connect(
            lambda: self.view.column_menu_actions(self.columns_menu)
        )
        view_menu.addAction(self.act_show_editor)
        self._view_menu = view_menu

        help_menu = bar.addMenu("&Help")
        help_menu.addAction(self.act_guide)
        help_menu.addAction(self.act_updates)
        help_menu.addAction(self.act_report)
        help_menu.addAction(self.act_logs)
        help_menu.addSeparator()
        help_menu.addAction(self.act_nadira)
        help_menu.addSeparator()
        help_menu.addAction(self.act_about)
        help_menu.addAction(self.act_about_qt)

    def _new_toolbar(self, title: str, name: str) -> QToolBar:
        toolbar = QToolBar(title, self)
        toolbar.setObjectName(name)
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.toggleViewAction().setVisible(False)  # can't be hidden, so can't get lost
        self.addToolBar(toolbar)
        return toolbar

    def _build_toolbar(self) -> None:
        toolbar = self._new_toolbar("Main Toolbar", "main-toolbar")
        toolbar.addActions([self.act_open, self.act_reload])
        toolbar.addSeparator()
        toolbar.addActions([self.act_save, self.act_undo])
        toolbar.addSeparator()
        # Every tool in plain sight, not only in the Tools menu and the table's context menu.
        toolbar.addActions(
            [self.act_rename, self.act_organize, self.act_from_filename, self.act_tag_tools]
        )
        toolbar.addSeparator()
        toolbar.addActions([self.act_duplicates, self.act_sort_files])

        # The search has a toolbar of its own. A toolbar that is too short for its buttons moves
        # the last ones into a » menu: that may happen to tools, never to the search. The main
        # toolbar gets its room first; the search fills the rest, at the right-hand end.
        search_bar = self._new_toolbar("Search", "search-toolbar")
        holder = QWidget(search_bar)
        holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        self.search = SearchField(holder)
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(SEARCH_HELP)
        self.search.addAction(icons.icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        row.addWidget(self.search, 0, Qt.AlignmentFlag.AlignRight)
        search_bar.addWidget(holder)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(lambda: self.model.set_query(self.search.text()))

    def _build_statusbar(self) -> None:
        status = self.statusBar()
        self.summary_label = QLabel(self)
        self.selection_label = QLabel(self)
        self.task_indicator = TaskIndicator(self.tasks, self)
        status.addPermanentWidget(self.task_indicator)
        status.addPermanentWidget(self.selection_label)
        status.addPermanentWidget(self.summary_label)

    def _build_activity(self) -> None:
        self.activity = QPlainTextEdit(self)
        self.activity.setReadOnly(True)
        self.activity.setMaximumBlockCount(2000)
        self.activity_dock = QDockWidget("Activity", self)
        self.activity_dock.setObjectName("activity-dock")
        self.activity_dock.setWidget(self.activity)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.activity_dock)
        self.activity_dock.hide()
        toggle = self.activity_dock.toggleViewAction()
        toggle.setText("Show Activity Log")
        toggle.setShortcut(QKeySequence("Ctrl+L"))
        self._view_menu.addAction(toggle)
        self._log_bridge = _LogBridge()
        self._log_bridge.message.connect(self.log_activity)
        logging.getLogger().addHandler(self._log_bridge)

    def _connect(self) -> None:
        self.view.selection_changed.connect(self._on_selection_changed)
        self.view.track_activated.connect(self.player.play)
        self.view.context_menu_requested.connect(self._table_menu)
        self.editor.save_requested.connect(self.save)
        self.editor.dirty_changed.connect(lambda _dirty: self._update_actions())
        self.editor.reveal_requested.connect(desktop.reveal)
        self.library.scan_started.connect(self._on_scan_started)
        self.library.scan_finished.connect(self._on_scan_finished)
        self.library.contents_changed.connect(self._on_contents_changed)
        self.library.roots_changed.connect(self._on_roots_changed)
        self.player.error.connect(lambda message: self.notify(message, "warning"))
        self.updates.finished.connect(self._on_update_result)
        self.updates.failed.connect(self._on_update_failed)
        self.search.textChanged.connect(lambda _text: self._search_timer.start())
        self.search.escape_pressed.connect(self.view.setFocus)
        self.search.down_pressed.connect(self.view.setFocus)
        self.settings.changed.connect(self._on_setting_changed)
        self.splitter.splitterMoved.connect(lambda *_: self._sync_editor_toggle())

    # ======================================================================== state
    def _restore_state(self) -> None:
        s = self.settings
        geometry = s.get_bytes("window/geometry")
        if geometry is None or not self.restoreGeometry(geometry):
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                available = screen.availableGeometry()
                self.resize(min(1360, available.width() - 80), min(820, available.height() - 80))
        state = s.get_bytes("window/state")
        if state is not None:
            self.restoreState(state)
        for toolbar in self.findChildren(QToolBar):
            toolbar.show()  # 2.0.0 let you hide them; now they hold the tools and the search
        splitter = s.get_bytes("window/splitter")
        if splitter is not None:
            self.splitter.restoreState(splitter)
        self.view.restore_header(s.get_bytes("library/header"))
        self._sync_editor_toggle()

    def _save_state(self) -> None:
        s = self.settings
        s.set_bytes("window/geometry", self.saveGeometry())
        s.set_bytes("window/state", self.saveState())
        s.set_bytes("window/splitter", self.splitter.saveState())
        s.set_bytes("library/header", self.view.save_header())
        s.library_roots = self.library.roots
        s.sync()

    def start(self, paths_to_open: list[str]) -> None:
        """Called once the window is visible."""
        if paths_to_open:
            self.library.open(paths_to_open)
        elif self.settings.reopen_last_library and self.settings.library_roots:
            self.library.open(self.settings.library_roots)
        else:
            self._update_stack()
        missing = self.library.missing_roots()
        if missing:
            self.notify(
                "Some library folders are not available right now (unplugged drive?): "
                + ", ".join(missing),
                "warning",
                bar=True,
            )
        if self.settings.check_updates and due(self.settings.last_update_check):
            QTimer.singleShot(4000, lambda: self.check_updates(manual=False))

    # ====================================================================== library
    def _confirm_unsaved(self, then: Callable[[], None]) -> None:
        """Run *then* once unsaved tag edits are saved or discarded (or not at all)."""
        if not self.editor.is_dirty():
            then()
            return
        choice = self._ask_unsaved()
        if choice == "save":
            if self.save():
                self._run_when_idle(then)
        elif choice == "discard":
            self.editor.revert()
            then()

    def _ask_unsaved(self) -> str:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Unsaved Changes")
        n = len(self.editor.tracks())
        target = "this file" if n == 1 else f"these {n:,} files"
        box.setText(f"Save the changes to {target}?")
        box.setInformativeText("Your changes will be lost if you don't save them.")
        save = box.addButton(QMessageBox.StandardButton.Save)
        discard = box.addButton(QMessageBox.StandardButton.Discard)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(save)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save:
            return "save"
        if clicked is discard:
            return "discard"
        return "cancel"

    def open_folder(self) -> None:
        start = self.library.roots[0] if self.library.roots else os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Open Music Folder", start)
        if folder:
            self.open_paths([folder])

    def open_paths(self, paths_to_open: list[str]) -> None:
        def go() -> None:
            for p in paths_to_open:
                if os.path.isdir(p):
                    self.settings.add_recent_folder(p)
            self.library.open(paths_to_open)

        self._confirm_unsaved(go)

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add Folder to Library")
        if folder:
            self.settings.add_recent_folder(folder)
            self.library.add([folder])

    def add_files(self) -> None:
        patterns = " ".join(f"*.{ext}" for ext in sorted(AUDIO_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add Audio Files", "", f"Audio files ({patterns})"
        )
        if files:
            self.library.add(files)

    def reload(self) -> None:
        self._confirm_unsaved(self.library.reload)

    def close_library(self) -> None:
        def go() -> None:
            self.player.stop()
            self.library.close()
            self.settings.library_roots = []

        self._confirm_unsaved(go)

    def _fill_recent_menu(self) -> None:
        self.recent_menu.clear()
        recent = self.settings.recent_folders
        for folder in recent:
            action = self.recent_menu.addAction(folder)
            action.triggered.connect(lambda _=False, f=folder: self.open_paths([f]))
            action.setEnabled(os.path.isdir(folder))
        if recent:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Clear Menu", self.settings.clear_recent_folders)
        else:
            self.recent_menu.addAction("No recent folders").setEnabled(False)

    def _refresh_welcome(self) -> None:
        while self.recent_box.count():
            item = self.recent_box.takeAt(0)
            if item is not None and (widget := item.widget()) is not None:
                widget.deleteLater()
        recent = [f for f in self.settings.recent_folders if os.path.isdir(f)][:5]
        if recent:
            label = QLabel("Recent folders", self.welcome)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setEnabled(False)
            self.recent_box.addWidget(label)
        for folder in recent:
            button = QPushButton(os.path.basename(folder) or folder, self.welcome)
            button.setFlat(True)
            button.setToolTip(folder)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, f=folder: self.open_paths([f]))
            self.recent_box.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)

    def _update_stack(self) -> None:
        has_rows = self.model.total_count() > 0
        if has_rows or self.library.is_scanning():
            self.stack.setCurrentWidget(self.view)
            return
        if self.library.roots:
            self.welcome_text.setText(
                "No audio files were found in "
                + ", ".join(os.path.basename(r) or r for r in self.library.roots)
                + "."
            )
        else:
            self.welcome_text.setText(
                "Open a folder of music to edit tags, artwork and file names,\n"
                "organize folders and find duplicates."
            )
        self._refresh_welcome()
        self.stack.setCurrentWidget(self.welcome)

    def _on_roots_changed(self) -> None:
        roots = self.library.roots
        if len(roots) == 1:
            name = os.path.basename(roots[0]) or roots[0]
            self.setWindowTitle(f"{name} — {APP_NAME}")
        elif roots:
            self.setWindowTitle(f"{len(roots)} folders — {APP_NAME}")
        else:
            self.setWindowTitle(APP_NAME)
        self.settings.library_roots = roots
        self._update_stack()

    def _on_scan_started(self) -> None:
        self._scan_started_at = time.monotonic()
        self._update_stack()
        self._update_actions()

    def _on_scan_finished(self, stats: object) -> None:
        self._update_actions()
        self._update_stack()
        self._update_completions()
        if stats is None:
            self.notify("Loading the library failed. See the Activity log for details.", "error")
            return
        cancelled = getattr(stats, "cancelled", False)
        total = getattr(stats, "total", 0)
        errors = getattr(stats, "errors", 0)
        if cancelled:
            self.statusBar().showMessage("Loading cancelled.", 4000)
            return
        elapsed = time.monotonic() - self._scan_started_at
        message = f"Loaded {formatting.count(total, 'track')} in {elapsed:.1f} s"
        if errors:
            message += f" · {formatting.count(errors, 'file')} could not be read"
            self.log_activity(
                "warning", f"{formatting.count(errors, 'file')} could not be read (marked ⚠)."
            )
        self.statusBar().showMessage(message, 6000)

    def _on_contents_changed(self) -> None:
        self._update_summary()
        if self.stack.currentWidget() is self.welcome and self.model.total_count():
            self._update_stack()

    def _update_completions(self) -> None:
        self.editor.set_completions({f: self.model.values_for(f) for f in COMPLETION_FIELDS})

    # ===================================================================== selection
    def _on_selection_changed(self) -> None:
        if self._suppress_selection:
            return
        tracks = self.view.selected_tracks()
        paths = [t.path for t in tracks]
        # While a write runs, the (locked) editor still holds the changes being saved: no
        # question then; it shows fresh values when the write is done.
        if self.editor.is_dirty() and not self._writing and paths != self._editor_paths:
            choice = self._ask_unsaved()
            if choice == "cancel":
                self._suppress_selection = True
                try:
                    self.view.select_paths(self._editor_paths)
                finally:
                    self._suppress_selection = False
                return
            if choice == "save":
                self.save()
        self._load_editor(tracks)

    def _load_editor(self, tracks: list[Track]) -> None:
        self._editor_paths = [t.path for t in tracks]
        self.editor.set_tracks(tracks)
        self._update_selection_label(tracks)
        self._update_actions()

    def _reload_editor(self) -> None:
        if self.editor.is_dirty():
            return
        self._load_editor(self.view.selected_tracks())

    def selected_tracks(self) -> list[Track]:
        return self.view.selected_tracks()

    def all_tracks(self) -> list[Track]:
        return self.model.all_tracks()

    def library_roots(self) -> list[str]:
        return list(self.library.roots)

    def _update_selection_label(self, tracks: list[Track]) -> None:
        if len(tracks) > 1:
            total = sum(t.duration for t in tracks)
            size = sum(t.size for t in tracks)
            self.selection_label.setText(
                f"{len(tracks):,} selected · {formatting.duration(total)} · {formatting.size(size)}"
            )
        else:
            self.selection_label.setText("")

    def _update_summary(self) -> None:
        visible = self.model.visible_tracks()
        total = self.model.total_count()
        if not total:
            self.summary_label.setText("")
            return
        duration = formatting.long_duration(sum(t.duration for t in visible))
        size = formatting.size(sum(t.size for t in visible))
        count = (
            f"{len(visible):,} of {formatting.count(total, 'track')}"
            if self.model.is_filtered()
            else formatting.count(total, "track")
        )
        self.summary_label.setText(f"{count} · {duration} · {size}")

    # ====================================================================== saving
    def _edit_options(self) -> EditOptions:
        return EditOptions(id3v23=self.settings.id3v23, preserve_mtime=self.settings.preserve_mtime)

    def save(self) -> bool:
        """Save the editor's changes. Returns whether a save was started (or nothing to do)."""
        if self._writing:
            self.statusBar().showMessage("Please wait until the current operation finishes.", 4000)
            return False
        problems = self.editor.errors()
        if problems:
            QMessageBox.warning(self, "Cannot Save", "\n".join(problems))
            return False
        edits = self.editor.build_edits(self.settings.filename_replacement)
        if not edits:
            return True
        title = "Save" if len(edits) == 1 else f"Save {len(edits):,} files"
        self.run_tag_edits(edits, title)
        return True

    def run_tag_edits(self, edits: list[FileEdit], title: str) -> None:
        if not edits:
            return
        if self._writing:
            self.statusBar().showMessage("Please wait until the current operation finishes.", 4000)
            return
        options = self._edit_options()
        hold = self.player.release(e.path for e in edits)
        self.library.note_writing(e.path for e in edits)
        self._begin_writing()

        def run(ctx: TaskContext) -> EditResult:
            return apply_edits(edits, options, ctx.progress, ctx.cancel)

        def done(result: EditResult) -> None:
            renamed = dict(result.renamed)
            self.library.apply_saved(result.tracks, result.renamed)
            self.player.resume(hold, renamed)
            for track in result.tracks:
                self.player.update_track(track)
            saved = len(result.records)
            if result.records:
                self._push_undo(UndoEntry(title, records=result.records))
            message = f"{title}: {formatting.count(saved, 'file')} saved"
            if result.renamed:
                message += f", {len(result.renamed):,} renamed"
            if result.cancelled:
                message += " (cancelled)"
            self.log_activity("info", message)
            self.statusBar().showMessage(message, 5000)
            if result.art_undo_dropped:
                self.log_activity(
                    "info", "Artwork changes to this many files cannot be undone; tags can."
                )
            if result.failures:
                self._report_failures(f"{title}: some files were not saved", result.failures)
            self._reload_editor_after_write()

        self.tasks.run(
            run,
            title=f"{title}…",
            on_result=done,
            on_error=self._task_failed,
            on_finished=self._end_writing,
        )

    def _reload_editor_after_write(self) -> None:
        # The editor shows fresh values (its tracks were replaced in the model).
        tracks = self.view.selected_tracks()
        self._editor_paths = [t.path for t in tracks]
        self.editor.set_tracks(tracks)
        self._update_selection_label(tracks)

    def _begin_writing(self) -> None:
        self._writing += 1
        self.editor.set_busy(True)
        self._update_actions()

    def _end_writing(self) -> None:
        self._writing = max(0, self._writing - 1)
        if not self._writing:
            self.editor.set_busy(False)
            callbacks, self._when_idle = self._when_idle, []
            for callback in callbacks:
                callback()
        self._update_actions()

    def _run_when_idle(self, callback: Callable[[], None]) -> None:
        if self._writing:
            self._when_idle.append(callback)
        else:
            callback()

    def _task_failed(self, message: str, details: str) -> None:
        dialog = CrashDialog(message, details, self)
        dialog.exec()

    def _report_failures(self, heading: str, failures: list[tuple[str, str]]) -> None:
        for path, message in failures:
            self.log_activity("warning", f"{path}: {message}")
        text = f"{heading} ({formatting.count(len(failures), 'file')})."
        self.notify(
            text,
            "warning",
            bar=True,
            actions=[("Details", lambda: self._show_failures(heading, failures))],
        )

    def _show_failures(self, heading: str, failures: list[tuple[str, str]]) -> None:
        box = QMessageBox(QMessageBox.Icon.Warning, heading, heading, parent=self)
        box.setInformativeText(summarize_failures(failures))
        box.exec()

    # ===================================================================== file ops
    def run_file_operation(
        self,
        ops: list[fileops.PlannedOp],
        title: str,
        *,
        keep_in_library: bool,
        remove_empty_dirs: bool = False,
    ) -> None:
        todo = [op for op in ops if op.status is fileops.Status.READY]
        if not todo:
            return
        if self._writing:
            self.statusBar().showMessage("Please wait until the current operation finishes.", 4000)
            return
        sources = [op.src for op in todo]
        hold = self.player.release(sources)
        self.library.note_writing(sources)
        self._begin_writing()
        roots = list(self.library.roots)
        journal = self.journal

        def run(ctx: TaskContext) -> fileops.ExecResult:
            return fileops.execute(
                todo,
                title,
                journal=journal,
                progress=ctx.progress,
                cancel=ctx.cancel,
                remove_empty_source_dirs=remove_empty_dirs,
                cleanup_roots=roots,
            )

        def done(result: fileops.ExecResult) -> None:
            moved = result.moved_pairs
            self.library.apply_moves(moved, keep_in_library=keep_in_library)
            self.library.apply_copies(result.copied_pairs)
            self.player.resume(hold, dict(moved))
            if result.entry is not None:
                self._push_undo(UndoEntry(title, journal_id=result.entry.id))
            n = len(result.done)
            message = f"{title}: {formatting.count(n, 'file')} done"
            if result.cancelled:
                message += " (cancelled)"
            self.log_activity("info", message)
            self.statusBar().showMessage(message, 5000)
            if result.failed:
                self._report_failures(
                    f"{title}: some files were not changed",
                    [(op.src, op.note) for op in result.failed],
                )
            self._reload_editor_after_write()

        self.tasks.run(
            run,
            title=f"{title}…",
            on_result=done,
            on_error=self._task_failed,
            on_finished=self._end_writing,
        )

    def move_to_trash(self, tracks: list[Track]) -> None:
        if not tracks or self._writing:
            return
        if self.settings.confirm_trash and not confirm(
            self,
            f"Move to {TRASH_NAME}",
            f"Move {formatting.count(len(tracks), 'file')} to the {TRASH_NAME}?",
            f"Move to {TRASH_NAME}",
        ):
            return
        paths_to_trash = [t.path for t in tracks]
        hold = self.player.release(paths_to_trash)
        if hold is not None:
            self.player.stop()
        self.library.note_writing(paths_to_trash)
        self._begin_writing()

        def run(ctx: TaskContext) -> tuple[list[str], list[tuple[str, str]]]:
            done: list[str] = []
            failed: list[tuple[str, str]] = []
            for i, path in enumerate(paths_to_trash, start=1):
                if ctx.cancelled:
                    break
                try:
                    send2trash(path)
                    done.append(path)
                except OSError as exc:
                    failed.append((path, str(exc)))
                ctx.progress(i, len(paths_to_trash))
            return done, failed

        def finished(result: tuple[list[str], list[tuple[str, str]]]) -> None:
            done, failed = result
            self.library.forget(done)
            message = f"Moved {formatting.count(len(done), 'file')} to the {TRASH_NAME}"
            self.log_activity("info", message)
            self.statusBar().showMessage(message, 5000)
            if failed:
                self._report_failures(f"Some files were not moved to the {TRASH_NAME}", failed)
            self._reload_editor_after_write()

        self.tasks.run(
            run,
            title=f"Moving to {TRASH_NAME}…",
            on_result=finished,
            on_error=self._task_failed,
            on_finished=self._end_writing,
        )

    def trash_selected(self) -> None:
        if self.view.hasFocus() or self.stack.currentWidget() is self.view:
            # The selection is read after saving: saving can rename the selected files.
            self._confirm_unsaved(lambda: self.move_to_trash(self.view.selected_tracks()))

    def open_tool(self, dialog_class: type) -> None:
        if self.library.is_scanning():
            self.notify("Please wait until the library has finished loading.", "info")
            return
        if self._writing:
            self.statusBar().showMessage("Please wait until the current operation finishes.", 4000)
            return

        def go() -> None:
            dialog = dialog_class(self, self)
            dialog.exec()

        self._confirm_unsaved(go)

    # ======================================================================== undo
    def _push_undo(self, entry: UndoEntry) -> None:
        self._undo.append(entry)
        del self._undo[:-50]
        self._update_actions()

    def undo(self) -> None:
        if not self._undo or self._writing:
            return
        self._confirm_unsaved(self._undo_last)

    def _undo_last(self) -> None:
        if not self._undo:
            return
        entry = self._undo.pop()
        if entry.journal_id is not None:
            journal_entry = next(
                (e for e in self.journal.entries() if e.id == entry.journal_id), None
            )
            if journal_entry is not None and not journal_entry.undone:
                self.undo_file_operation(journal_entry)
            self._update_actions()
            return
        records = entry.records
        hold = self.player.release(r.path for r in records)
        self._begin_writing()
        options = self._edit_options()

        def run(ctx: TaskContext) -> EditResult:
            return undo_edits(records, options, ctx.progress)

        def done(result: EditResult) -> None:
            self.library.apply_saved(result.tracks, result.renamed)
            self.player.resume(hold, dict(result.renamed))
            message = f"Undid “{entry.label}” ({formatting.count(len(result.tracks), 'file')})"
            self.log_activity("info", message)
            self.statusBar().showMessage(message, 5000)
            if result.failures:
                self._report_failures("Some files could not be restored", result.failures)
            self._reload_editor_after_write()

        self.tasks.run(
            run,
            title="Undoing…",
            cancellable=False,
            on_result=done,
            on_error=self._task_failed,
            on_finished=self._end_writing,
        )

    def undo_file_operation(self, entry: fileops.JournalEntry) -> None:
        if self._writing:
            return
        self._undo = [u for u in self._undo if u.journal_id != entry.id]
        sources = [op["dst"] for op in entry.ops]
        hold = self.player.release(sources)
        self.library.note_writing(sources)
        self._begin_writing()
        journal = self.journal

        def run(ctx: TaskContext) -> fileops.UndoResult:
            result = fileops.undo(entry, ctx.progress)
            journal.mark_undone(entry.id)
            return result

        def done(result: fileops.UndoResult) -> None:
            restored = result.restored
            known = [(a, b) for a, b in restored if self.model.track_for(a) is not None]
            unknown = [b for a, b in restored if self.model.track_for(a) is None]
            self.library.apply_moves(known, keep_in_library=True)
            self.library.forget(result.removed_copies)
            # Files the library had let go of (e.g. moved-away duplicates) are read back in.
            self.library.read_files(unknown)
            self.player.resume(hold, dict(restored))
            message = f"Undid “{entry.title}”: {formatting.count(len(restored), 'file')} moved back"
            if result.removed_copies:
                message += f", {formatting.count(len(result.removed_copies), 'copy', 'copies')}"
                message += " removed"
            self.log_activity("info", message)
            self.statusBar().showMessage(message, 6000)
            for note in result.skipped:
                self.log_activity("warning", note)
            if result.skipped:
                self.notify(
                    f"{formatting.count(len(result.skipped), 'file')} could not be restored. "
                    "See the Activity log.",
                    "warning",
                    bar=True,
                )
            self._reload_editor_after_write()

        self.tasks.run(
            run,
            title="Undoing…",
            cancellable=False,
            on_result=done,
            on_error=self._task_failed,
            on_finished=self._end_writing,
        )

    def show_history(self) -> None:
        dialog = HistoryDialog(self.journal, self)
        dialog.undo_requested.connect(
            lambda entry: self._confirm_unsaved(lambda: self.undo_file_operation(entry))
        )
        dialog.exec()

    # ===================================================================== actions
    def _update_actions(self) -> None:
        writing = bool(self._writing)
        scanning = self.library.is_scanning()
        has_library = self.model.total_count() > 0
        selection = bool(self._editor_paths)
        self.act_save.setEnabled(self.editor.is_dirty() and not writing)
        self.act_revert.setEnabled(self.editor.is_dirty() and not writing)
        self.act_undo.setEnabled(bool(self._undo) and not writing)
        self.act_undo.setText(f"Undo {self._undo[-1].label}" if self._undo else "Undo")
        for act in (
            self.act_rename,
            self.act_organize,
            self.act_from_filename,
            self.act_tag_tools,
            self.act_duplicates,
        ):
            act.setEnabled(has_library and not writing and not scanning)
        self.act_sort_files.setEnabled(not writing and not scanning)
        self.act_trash.setEnabled(selection and not writing)
        self.act_reveal.setEnabled(selection)
        self.act_copy_path.setEnabled(selection)
        self.act_reload.setEnabled(bool(self.library.roots) and not writing)
        self.act_close_library.setEnabled(bool(self.library.roots))
        self.act_play.setEnabled(has_library and self.player.available)

    def _table_menu(self, pos: QPoint) -> None:
        menu = QMenu(self)
        track = self.view.current_track()
        if track is not None and self.player.available:
            menu.addAction(icons.icon("play"), "Play", lambda: self.player.play(track))
        menu.addAction(self.act_reveal)
        menu.addAction(self.act_copy_path)
        menu.addSeparator()
        for act in (self.act_rename, self.act_from_filename, self.act_tag_tools):
            menu.addAction(act)
        menu.addAction(self.act_organize)
        menu.addSeparator()
        menu.addAction(self.act_trash)
        menu.exec(self.view.viewport().mapToGlobal(pos))

    def reveal_current(self) -> None:
        track = self.view.current_track()
        if track is not None:
            desktop.reveal(track.path)

    def copy_paths(self) -> None:
        tracks = self.view.selected_tracks()
        if tracks:
            QGuiApplication.clipboard().setText("\n".join(t.path for t in tracks))

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def play_pause(self) -> None:
        if self.player.current_track is None:
            track = self.view.current_track()
            if track is None and self.model.rowCount():
                track = self.model.track_at(0)
            if track is not None:
                self.player.play(track)
            return
        self.player.toggle()

    def _neighbour(self, path: str | None, step: int) -> Track | None:
        model = self.model
        if not model.rowCount():
            return None
        if path is None:
            return self.view.current_track() or model.track_at(0)
        row = model.row_of(path)
        if row is None:
            return None
        target = row + step
        return model.track_at(target) if 0 <= target < model.rowCount() else None

    def _toggle_editor(self) -> None:
        sizes = self.splitter.sizes()
        if self.act_show_editor.isChecked():
            if sizes[1] == 0:
                total = sum(sizes)
                self.splitter.setSizes([max(200, total - 380), 380])
        else:
            self.splitter.setSizes([sum(sizes), 0])

    def _sync_editor_toggle(self) -> None:
        self.act_show_editor.setChecked(self.splitter.sizes()[1] > 0)

    def show_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        dialog.check_updates_now.connect(lambda: self.check_updates(manual=True))
        dialog.clear_cache_requested.connect(self._clear_cache)
        dialog.exec()

    def _clear_cache(self) -> None:
        self.library.cache.clear()
        self.notify("The library cache was cleared. Reload to read every file again.", "info")

    def _on_setting_changed(self, key: str) -> None:
        if key == "appearance/theme":
            apply_theme(self.settings.theme)

    # ===================================================================== updates
    def check_updates(self, *, manual: bool) -> None:
        self._manual_update_check = manual
        self.updates.check()

    def _on_update_result(self, info: UpdateInfo | None) -> None:
        self.settings.last_update_check = time.time()
        manual = self._manual_update_check
        if info is None:
            if manual:
                QMessageBox.information(
                    self, "No Updates", f"{APP_NAME} {__version__} is the latest version."
                )
            return
        if not manual and info.version == self.settings.dismissed_version:
            return
        self.notify(
            f"{APP_NAME} {info.version} is available (you have {__version__}).",
            "update",
            bar=True,
            actions=[
                ("Download", lambda: desktop.open_url(info.url)),
            ],
            on_dismiss=lambda: setattr(self.settings, "dismissed_version", info.version),
        )

    def _on_update_failed(self, message: str) -> None:
        if self._manual_update_check:
            QMessageBox.warning(
                self,
                "Update Check Failed",
                f"Could not reach GitHub to check for updates.\n\n{message}",
            )

    # ================================================================ notifications
    def notify(
        self,
        text: str,
        kind: str = "info",
        *,
        bar: bool = False,
        actions: list[tuple[str, Callable[[], None]]] | None = None,
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        if kind != "update":
            self.log_activity(kind, text)
        if bar or actions:
            self.message_bar.show_message(text, kind=kind, actions=actions, on_dismiss=on_dismiss)
        else:
            self.statusBar().showMessage(text, 6000)

    def log_activity(self, kind: str, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        prefix = {"warning": "⚠ ", "error": "✖ "}.get(kind, "")
        self.activity.appendPlainText(f"{stamp}  {prefix}{text}")

    # ================================================================ drag and drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        dropped = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if not dropped:
            return
        event.acceptProposedAction()
        if self.library.roots:
            self.library.add(dropped)
        else:
            self.open_paths(dropped)

    # ======================================================================= close
    def _close_when_saved(self) -> None:
        if not self.editor.is_dirty():
            self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._writing:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self.tasks.wait(120_000)  # let saves and moves finish; never cut a write short
                # Apply their results now, while the library cache is still open. This also
                # reloads the editor, so edits that were just saved don't count as unsaved.
                QApplication.sendPostedEvents()
            finally:
                QApplication.restoreOverrideCursor()
        if self.editor.is_dirty():
            choice = self._ask_unsaved()
            if choice == "cancel":
                event.ignore()
                return
            if choice == "save" and self.save():
                self._run_when_idle(self._close_when_saved)
                event.ignore()
                return
        self.player.stop()
        self._save_state()
        logging.getLogger().removeHandler(self._log_bridge)
        self.library.shutdown()
        event.accept()
