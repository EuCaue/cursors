# SPDX-License-Identifier: GPL-3.0-or-later

import struct
from dataclasses import dataclass
from pathlib import Path

_IMAGE_TYPE = 0xFFFD0002


@dataclass(frozen=True)
class Frame:
    size: int
    width: int
    height: int
    xhot: int
    yhot: int
    delay: int
    pixels: bytes  # premultiplied BGRA


def read_frames(path: Path) -> list[Frame]:
    data = path.read_bytes()
    if data[:4] != b"Xcur" or len(data) < 16:
        raise ValueError(f"{path.name} is not an Xcursor file")
    try:
        header_size, _version, ntoc = struct.unpack_from("<III", data, 4)
        frames = []
        for i in range(ntoc):
            chunk_type, _subtype, pos = struct.unpack_from("<III", data, header_size + i * 12)
            if chunk_type != _IMAGE_TYPE:
                continue
            _h, _t, size, _v, width, height, xhot, yhot, delay = struct.unpack_from(
                "<9I", data, pos
            )
            pixels = data[pos + 36 : pos + 36 + width * height * 4]
            if not width or not height or len(pixels) != width * height * 4:
                raise ValueError(f"truncated image in {path.name}")
            if xhot > width or yhot > height:
                raise ValueError(f"hotspot outside the image in {path.name}")
            # GDK rejects a hotspot on the far edge; libXcursor allows it.
            xhot, yhot = min(xhot, width - 1), min(yhot, height - 1)
            frames.append(Frame(size, width, height, xhot, yhot, delay, pixels))
    except struct.error as e:
        raise ValueError(f"truncated Xcursor file {path.name}") from e
    if not frames:
        raise ValueError(f"{path.name} has no images")
    return frames


def sizes(frames: list[Frame]) -> list[int]:
    return sorted({f.size for f in frames})


def frames_for_size(frames: list[Frame], size: int) -> list[Frame]:
    best = min(sizes(frames), key=lambda s: (abs(s - size), -s))
    return [f for f in frames if f.size == best]


def to_texture(frame: Frame):
    from gi.repository import Gdk, GLib

    return Gdk.MemoryTexture.new(
        frame.width,
        frame.height,
        Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
        GLib.Bytes.new(frame.pixels),
        frame.width * 4,
    )
