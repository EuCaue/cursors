# SPDX-License-Identifier: GPL-3.0-or-later

import importlib.util
import struct
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if "cursors" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "cursors", _SRC_DIR / "__init__.py", submodule_search_locations=[str(_SRC_DIR)]
    )
    sys.modules["cursors"] = importlib.util.module_from_spec(_spec)

_IMAGE = 0xFFFD0002


def make_xcursor(path: Path, images: list[tuple[int, int, int, int, int, int]]) -> Path:
    """Write an Xcursor file; each image is (size, width, height, xhot, yhot, delay)."""
    header, toc = 16, 12 * len(images)
    pos = header + toc
    out = bytearray(b"Xcur" + struct.pack("<III", header, 0x10000, len(images)))
    chunks = bytearray()
    for size, w, h, xhot, yhot, delay in images:
        out += struct.pack("<III", _IMAGE, size, pos + len(chunks))
        chunks += struct.pack("<9I", 36, _IMAGE, size, 1, w, h, xhot, yhot, delay)
        chunks += b"\xff" * (w * h * 4)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out + chunks))
    return path
