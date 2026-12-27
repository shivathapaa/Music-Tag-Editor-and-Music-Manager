"""The update notifier: which GitHub releases count as an update, how often to ask, and the
checker itself, fed from a local file (never the network)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from PySide6.QtCore import QUrl

from music_tag_editor.core.version import is_newer, parse_version
from music_tag_editor.ui.update_check import (
    CHECK_INTERVAL,
    UpdateChecker,
    UpdateInfo,
    due,
    parse_release,
)

if TYPE_CHECKING:
    from pytestqt.qtbot import QtBot

#: The real method: the ``ui`` sandbox replaces it with one that fails the test.
REAL_CHECK = UpdateChecker.check
PAGE = "https://github.com/owner/repo/releases/tag/v2.1.0"


def release(**fields: Any) -> bytes:
    data: dict[str, Any] = {
        "tag_name": "v2.1.0",
        "html_url": PAGE,
        "body": "What's new",
        "draft": False,
        "prerelease": False,
    }
    data.update(fields)
    return json.dumps(data).encode()


def test_a_newer_release_is_offered() -> None:
    assert parse_release(release(), current="2.0.0") == UpdateInfo("2.1.0", PAGE, "What's new")
    assert parse_release(release(tag_name="v2.0.1", body=None), current="2.0.0") == UpdateInfo(
        "2.0.1", PAGE, ""
    )
    # Numbers compare as numbers, and a final release replaces a pre-release of itself.
    assert parse_release(release(tag_name="v10.0.0"), current="9.9.9") is not None
    assert parse_release(release(tag_name="2.1.0"), current="2.1.0-rc.1") is not None


@pytest.mark.parametrize(
    ("fields", "current"),
    [
        ({}, "2.1.0"),  # the same version
        ({"tag_name": "v2.1"}, "2.1.0"),  # the same, written shorter
        ({}, "2.2.0"),  # older than what is running
        ({"tag_name": "v2.0.10"}, "2.1.0"),
        ({"draft": True}, "2.0.0"),
        ({"prerelease": True}, "2.0.0"),
        ({"tag_name": "v2.2.0-beta.1"}, "2.0.0"),  # flagged as a pre-release by its name
        ({"tag_name": ""}, "2.0.0"),
        ({"tag_name": None}, "2.0.0"),
        ({"tag_name": "latest"}, "2.0.0"),
        ({"html_url": "http://github.com/owner/repo/releases/tag/v2.1.0"}, "2.0.0"),
        ({"html_url": "https://github.com.example.net/owner/repo"}, "2.0.0"),
        ({"html_url": "https://example.net/https://github.com/"}, "2.0.0"),
        ({"html_url": None}, "2.0.0"),
    ],
)
def test_other_releases_are_ignored(fields: dict[str, Any], current: str) -> None:
    assert parse_release(release(**fields), current=current) is None


@pytest.mark.parametrize(
    "payload",
    [b"", b"not json", b"\xff\xfe\x00", b"[]", b'"v9.0.0"', b"null", b'{"message": "Not Found"}'],
)
def test_unexpected_responses_are_ignored(payload: bytes) -> None:
    assert parse_release(payload, current="2.0.0") is None


def test_version_parsing() -> None:
    assert parse_version("v2.1.0") == ((2, 1, 0), False)
    assert parse_version("2.1") == ((2, 1, 0), False)
    assert parse_version("2.1.0-rc.1") == ((2, 1, 0), True)
    assert parse_version("2.1.0+build.5") == ((2, 1, 0), False)
    assert parse_version("two") is None
    assert not is_newer("garbage", "2.0.0")
    assert not is_newer("3.0.0", "garbage")


def test_a_check_is_due_once_a_day() -> None:
    now = 1_800_000_000.0
    assert due(0, now)  # never checked
    assert not due(now - 60, now)
    assert not due(now - CHECK_INTERVAL + 60, now)
    assert due(now - CHECK_INTERVAL - 60, now)
    assert due(now + 3600, now)  # the clock went back: don't wait for a day
    assert due(0)  # with the real clock


# ------------------------------------------------------------------- the checker
@pytest.mark.ui
def test_the_checker_reports_a_newer_release(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(UpdateChecker, "check", REAL_CHECK)
    response = tmp_path / "latest.json"
    response.write_bytes(release(tag_name="v99.0.0"))
    url = QUrl.fromLocalFile(str(response))
    assert url.isLocalFile()  # never the network
    checker = UpdateChecker(url=url.toString())

    with qtbot.waitSignal(checker.finished, timeout=5000) as result:
        checker.check()
        checker.check()  # a second request while one runs is ignored
    assert result.args == [UpdateInfo("99.0.0", PAGE, "What's new")]

    response.write_bytes(release(tag_name="v0.1.0"))
    with qtbot.waitSignal(checker.finished, timeout=5000) as result:
        checker.check()
    assert result.args == [None]  # up to date


@pytest.mark.ui
def test_the_checker_reports_failures(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(UpdateChecker, "check", REAL_CHECK)
    url = QUrl.fromLocalFile(str(tmp_path / "missing.json"))
    checker = UpdateChecker(url=url.toString())
    with qtbot.assertNotEmitted(checker.finished), qtbot.waitSignal(checker.failed) as failed:
        checker.check()
    assert failed.args is not None and failed.args[0]
