"""Human-readable numbers in the UI (plain Python: no QApplication needed)."""

from __future__ import annotations

import pytest

from music_tag_editor.ui import formatting


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0:00"),
        (-3, "0:00"),
        (0.4, "0:00"),
        (9.6, "0:10"),
        (185, "3:05"),
        (3599.6, "1:00:00"),
        (3723, "1:02:03"),
        (36_000, "10:00:00"),
    ],
)
def test_duration(seconds: float, expected: str) -> None:
    assert formatting.duration(seconds) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (-1, "0 s"),
        (45, "45 s"),
        (59.4, "59 s"),
        (59.6, "1 min"),
        (42 * 60, "42 min"),
        (3599, "1 h"),
        (5 * 3600 + 12 * 60, "5 h 12 min"),
        (24 * 3600, "1 day"),
        (28 * 3600, "1 day 4 h"),
        (3 * 86400 + 4 * 3600 + 20 * 60, "3 days 4 h"),
        (2 * 86400, "2 days"),
    ],
)
def test_long_duration(seconds: float, expected: str) -> None:
    assert formatting.long_duration(seconds) == expected


@pytest.mark.parametrize(
    ("num_bytes", "expected"),
    [
        (-5, "0 bytes"),
        (0, "0 bytes"),
        (999, "999 bytes"),
        (1000, "1.00 KB"),
        (12_345, "12.3 KB"),
        (850_000, "850 KB"),
        (4_500_000, "4.50 MB"),
        (1_210_000_000, "1.21 GB"),
        (3 * 10**12, "3.00 TB"),
        (5 * 10**15, "5000 TB"),
    ],
)
def test_size(num_bytes: int, expected: str) -> None:
    assert formatting.size(num_bytes) == expected


def test_audio_properties() -> None:
    assert formatting.bitrate(320_000) == "320 kbps"
    assert formatting.bitrate(127_600) == "128 kbps"
    assert formatting.bitrate(0) == ""
    assert formatting.sample_rate(44_100) == "44.1 kHz"
    assert formatting.sample_rate(48_000) == "48 kHz"
    assert formatting.sample_rate(0) == ""
    assert formatting.bit_depth(24) == "24-bit"
    assert formatting.bit_depth(0) == ""
    assert [formatting.channels(n) for n in (0, 1, 2, 3, 6, 8)] == [
        "",
        "Mono",
        "Stereo",
        "3 channels",
        "5.1",
        "7.1",
    ]


def test_count() -> None:
    assert formatting.count(0, "file") == "0 files"
    assert formatting.count(1, "file") == "1 file"
    assert formatting.count(1234, "file") == "1,234 files"
    assert formatting.count(1, "copy", "copies") == "1 copy"
    assert formatting.count(2, "copy", "copies") == "2 copies"
