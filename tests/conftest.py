"""Shared fixtures. Audio fixtures are tiny silent files made by scripts/make_fixtures.sh."""

from __future__ import annotations

import os
import shutil
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FIXTURES = Path(__file__).parent / "fixtures"

#: Every fixture file, one per supported container/codec.
AUDIO_FIXTURES = sorted(p.name for p in FIXTURES.iterdir() if p.name.startswith("silence"))

#: A 4x4 red JPEG.
JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010101006400640000ffdb00430006040506050406060506070706080a100a0a0909"
    "0a140e0f0c1017141818171416161a1d251f1a1b231c1616202c20232627292a29191f2d302d283025282928ff"
    "db0043010707070a080a130a0a13281a161a2828282828282828282828282828282828282828282828282828"
    "282828282828282828282828282828282828282828ffc00011080004000403012200021101031101ffc4001f00"
    "00010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504"
    "040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a"
    "161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a7374"
    "75767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4"
    "c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffc4001f010003010101"
    "0101010101010000000000000102030405060708090a0bffc400b511000201020404030407050404000102770001"
    "02031104052131061241510761711322328108144291a1b1c109233352f0156272d10a162434e125f1171819"
    "1a262728292a35363738393a434445464748494a535455565758595a636465666768696a737475767778797a"
    "82838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9"
    "cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9eaf2f3f4f5f6f7f8f9faffda000c03010002110311003f00e0a8a2"
    "8af10fd80fffd9"
)


def make_png(width: int = 2, height: int = 2, rgb: tuple[int, int, int] = (0, 128, 255)) -> bytes:
    """A valid, uncompressed-ish PNG without any image library."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def jpeg() -> bytes:
    return JPEG


@pytest.fixture
def png() -> bytes:
    return make_png()


@pytest.fixture
def copy_fixture(tmp_path: Path) -> Callable[..., str]:
    """Copy a fixture into the temp dir (optionally under another name/sub-folder)."""

    def _copy(name: str, dest: str | None = None) -> str:
        target = tmp_path / (dest or name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / name, target)
        return str(target)

    return _copy
