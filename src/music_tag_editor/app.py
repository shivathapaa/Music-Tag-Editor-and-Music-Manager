"""Entry point: ``music-tag-editor [--version] [--self-test FOLDER --report FILE] [PATH ...]``."""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from types import TracebackType

from . import APP_ID, APP_NAME, __version__

log = logging.getLogger(__name__)


class _CrashState:
    showing = False


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="music-tag-editor", description=f"{APP_NAME}")
    parser.add_argument("paths", nargs="*", help="music folders or files to open")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument(
        "--self-test",
        metavar="FOLDER",
        help="check this build against the audio files in FOLDER, then exit",
    )
    parser.add_argument("--report", metavar="FILE", help="where --self-test writes its report")
    parser.add_argument("--debug", action="store_true", help="verbose logging")
    args, _unknown = parser.parse_known_args(argv)  # ignore e.g. macOS "-psn_..." arguments
    return args


def setup_logging(debug: bool = False) -> None:
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    from . import paths

    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        handler: logging.Handler = RotatingFileHandler(
            paths.log_file(), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(formatter)
        root.addHandler(handler)
    except OSError as exc:  # read-only profile: keep going without a log file
        print(f"Logging to file disabled: {exc}", file=sys.stderr)
    if sys.stderr is not None:  # None in windowed Windows builds
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.DEBUG if debug else logging.WARNING)
        console.setFormatter(formatter)
        root.addHandler(console)

    qt_log = logging.getLogger("qt")
    levels = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def on_qt_message(kind: QtMsgType, _context: object, message: str) -> None:
        level = levels.get(kind, logging.WARNING)
        # Qt's own warnings are mostly noise for users; keep them in the log file only.
        qt_log.log(min(level, logging.INFO) if level == logging.WARNING else level, message)

    qInstallMessageHandler(on_qt_message)
    log.info(
        "%s %s starting (Python %s, %s)",
        APP_NAME,
        __version__,
        sys.version.split()[0],
        sys.platform,
    )


def _excepthook(
    exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    log.critical("Unhandled error", exc_info=(exc_type, exc, tb))
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None or QThread.currentThread() is not app.thread() or _CrashState.showing:
        return
    from .ui.dialogs import CrashDialog

    _CrashState.showing = True
    try:
        details = "".join(traceback.format_exception(exc_type, exc, tb))
        parent = QApplication.activeWindow()
        CrashDialog(str(exc) or exc_type.__name__, details, parent).exec()
    finally:
        _CrashState.showing = False


def _thread_excepthook(args: threading.ExceptHookArgs) -> None:
    name = getattr(args.thread, "name", "?")
    if args.exc_value is not None:
        log.critical("Unhandled error in thread %s", name, exc_info=args.exc_value)
    else:
        log.critical("Unhandled error in thread %s: %s", name, args.exc_type.__name__)


def configure_multimedia() -> None:
    """Play through Qt's FFmpeg backend everywhere, and let FFmpeg open local files only.

    The player never streams, so a crafted file has no way to make FFmpeg follow a link to the
    network. Must run before the first file is opened; both variables can still be overridden.
    """
    os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
    os.environ.setdefault("QT_FFMPEG_PROTOCOL_WHITELIST", "file")


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = _parse_args(argv[1:])
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0
    if args.self_test:
        # Run against a throw-away profile so the self-test never touches real settings.
        import tempfile

        os.environ["MUSIC_TAG_EDITOR_HOME"] = tempfile.mkdtemp(prefix="mte-selftest-")

    configure_multimedia()
    _set_windows_app_id()

    from PySide6.QtCore import QEvent, QObject, QTimer
    from PySide6.QtGui import QFileOpenEvent
    from PySide6.QtWidgets import QApplication

    QApplication.setApplicationName("MusicTagEditor")
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    QApplication.setOrganizationDomain("shivathapaa.github.io")
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(argv[:1])

    setup_logging(args.debug)
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook

    from .settings import Settings
    from .ui import icons
    from .ui.theme import apply_theme, fit_style_to_scheme

    settings = Settings()
    apply_theme(settings.theme)
    app.styleHints().colorSchemeChanged.connect(lambda *_: fit_style_to_scheme(app))
    if sys.platform != "darwin":  # on macOS the Dock shows the app bundle's own icon
        app.setWindowIcon(icons.app_icon())

    if args.self_test:
        from .selftest import run_self_test

        try:
            return run_self_test(args.self_test, args.report)
        finally:
            logging.shutdown()  # close the log file first: Windows cannot delete open files
            shutil.rmtree(os.environ["MUSIC_TAG_EDITOR_HOME"], ignore_errors=True)

    from .ui.main_window import MainWindow

    window = MainWindow(settings)

    class _OpenFiles(QObject):
        """macOS delivers files dropped on the Dock icon as FileOpen events."""

        def eventFilter(self, watched: QObject, event: QEvent) -> bool:
            if event.type() == QEvent.Type.FileOpen and isinstance(event, QFileOpenEvent):
                path = event.file()
                if path and window.library.roots:
                    window.library.add([path])
                elif path:
                    window.open_paths([path])
                return True
            return super().eventFilter(watched, event)

    opener = _OpenFiles(app)
    app.installEventFilter(opener)

    window.show()
    paths_to_open = [os.path.abspath(p) for p in args.paths if os.path.exists(p)]
    QTimer.singleShot(0, lambda: window.start(paths_to_open))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
