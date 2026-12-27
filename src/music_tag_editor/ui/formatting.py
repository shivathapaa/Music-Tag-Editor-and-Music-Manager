"""Human-readable numbers for the UI (kept free of Qt so it is trivially testable)."""

from __future__ import annotations


def duration(seconds: float) -> str:
    """``3:05`` or ``1:02:03``."""
    total = round(max(0.0, seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02}:{secs:02}"
    return f"{minutes}:{secs:02}"


def long_duration(seconds: float) -> str:
    """Totals for the status bar: ``45 s``, ``42 min``, ``5 h 12 min``, ``3 days 4 h``."""
    seconds = max(0.0, seconds)
    if round(seconds) < 60:
        return f"{round(seconds)} s"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    days, hours = divmod(hours, 24)
    unit = "day" if days == 1 else "days"
    return f"{days} {unit} {hours} h" if hours else f"{days} {unit}"


def size(num_bytes: int) -> str:
    """``850 KB``, ``4.50 MB``, ``1.21 GB``: three significant digits, in decimal units (as in
    the macOS Finder and most apps)."""
    value = float(max(0, num_bytes))
    if value < 1000:
        return f"{int(value)} bytes"
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1000
        # Decide on the rounded value, so 999,999 bytes reads "1.00 MB", not "1000 KB".
        decimals = 0 if value >= 99.95 else 1 if value >= 9.995 else 2
        text = f"{value:.{decimals}f}"
        if float(text) < 1000 or unit == "TB":
            return f"{text} {unit}"
    raise AssertionError("unreachable")


def bitrate(bps: int) -> str:
    return f"{round(bps / 1000)} kbps" if bps > 0 else ""


def sample_rate(hz: int) -> str:
    if hz <= 0:
        return ""
    khz = hz / 1000
    return f"{khz:g} kHz"


def bit_depth(bits: int) -> str:
    return f"{bits}-bit" if bits > 0 else ""


def channels(count: int) -> str:
    return {0: "", 1: "Mono", 2: "Stereo", 6: "5.1", 8: "7.1"}.get(count, f"{count} channels")


def count(n: int, singular: str, plural: str | None = None) -> str:
    """``1 file``, ``1,234 files``."""
    word = singular if n == 1 else (plural or f"{singular}s")
    return f"{n:,} {word}"
