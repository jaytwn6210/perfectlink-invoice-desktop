"""Verify the approved ICO images are embedded in both Windows executables."""

from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

import pefile


def icon_hashes(path: Path) -> set[str]:
    data = path.read_bytes()
    if data[:4] != b"\0\0\1\0":
        raise ValueError(f"Not an ICO: {path}")
    count = struct.unpack_from("<H", data, 4)[0]
    return {
        hashlib.sha256(data[offset : offset + size]).hexdigest()
        for i in range(count)
        for size, offset in [struct.unpack_from("<II", data, 6 + 16 * i + 8)]
    }


def exe_icon_hashes(path: Path) -> set[str]:
    pe = pefile.PE(str(path))
    try:
        icons = next(
            entry for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries if entry.id == 3
        )
        return {
            hashlib.sha256(
                pe.get_data(lang.data.struct.OffsetToData, lang.data.struct.Size)
            ).hexdigest()
            for item in icons.directory.entries
            for lang in item.directory.entries
        }
    finally:
        pe.close()


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("Usage: check_icon.py <app.exe> <setup.exe>")
    expected = icon_hashes(Path("assets/app.ico"))
    if len(expected) != 7:
        raise RuntimeError(f"Expected 7 icon sizes, found {len(expected)}")
    for name in sys.argv[1:]:
        if exe_icon_hashes(Path(name)) != expected:
            raise RuntimeError(f"Embedded icon differs from approved artwork: {name}")
        print(f"Icon verified: {name}")


if __name__ == "__main__":
    main()
