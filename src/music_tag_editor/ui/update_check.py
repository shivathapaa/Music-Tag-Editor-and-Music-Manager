"""Checks GitHub for a newer release (at most once a day, can be turned off in Settings).

Only a plain HTTPS GET of the public ``releases/latest`` endpoint is made; the request
carries no data about the user or their library – just a ``MusicTagEditor/<version>`` agent.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .. import REPO_SLUG, __version__
from ..core.version import is_newer

log = logging.getLogger(__name__)

API_URL = f"https://api.github.com/repos/{REPO_SLUG}/releases/latest"
CHECK_INTERVAL = 24 * 60 * 60  # seconds


@dataclass(frozen=True, slots=True)
class UpdateInfo:
    version: str
    url: str  # release page
    notes: str


def parse_release(payload: bytes, current: str = __version__) -> UpdateInfo | None:
    """The release described by a GitHub API response, if it is newer than *current*."""
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name") or "")
    url = str(data.get("html_url") or "")
    if not tag or not url.startswith("https://github.com/") or not is_newer(tag, current):
        return None
    return UpdateInfo(tag.lstrip("vV"), url, str(data.get("body") or ""))


def due(last_check: float, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return not (0 < now - last_check < CHECK_INTERVAL)


class UpdateChecker(QObject):
    #: ``UpdateInfo`` when a newer version exists, ``None`` when up to date.
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None, url: str = API_URL) -> None:
        super().__init__(parent)
        self._url = url
        self._nam = QNetworkAccessManager(self)
        self._reply: QNetworkReply | None = None

    def check(self) -> None:
        if self._reply is not None:
            return  # already running
        request = QNetworkRequest(QUrl(self._url))
        request.setHeader(
            QNetworkRequest.KnownHeaders.UserAgentHeader, f"MusicTagEditor/{__version__}"
        )
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setTransferTimeout(15_000)
        self._reply = self._nam.get(request)
        self._reply.finished.connect(self._on_finished)

    def _on_finished(self) -> None:
        reply, self._reply = self._reply, None
        if reply is None:
            return
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                message = reply.errorString()
                log.info("Update check failed: %s", message)
                self.failed.emit(message)
                return
            self.finished.emit(parse_release(bytes(reply.readAll().data())))
        finally:
            reply.deleteLater()
