"""Version parsing for the update notifier."""

from __future__ import annotations

import re

_VERSION_RE = re.compile(r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?(?:[-.]?([0-9A-Za-z.-]+))?(?:\+.*)?\s*$")


def parse_version(text: str) -> tuple[tuple[int, int, int], bool] | None:
    """``"v2.1.0"`` → ``((2, 1, 0), False)``; pre-releases (``2.1.0-rc.1``) flag ``True``."""
    m = _VERSION_RE.match(text)
    if not m:
        return None
    numbers = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
    return numbers, bool(m.group(4))


def is_newer(candidate: str, current: str) -> bool:
    """True when *candidate* is a final release newer than *current*."""
    cand = parse_version(candidate)
    cur = parse_version(current)
    if cand is None or cur is None or cand[1]:
        return False
    if cand[0] != cur[0]:
        return cand[0] > cur[0]
    return cur[1]  # same numbers: a final release supersedes a pre-release
