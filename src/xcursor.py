# SPDX-License-Identifier: GPL-3.0-or-later

import os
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
    vector: bool = False  # drawn from an SVG at this size


def _toc(data: bytes, name: str) -> list[tuple[int, int]]:
    """(nominal size, chunk position) of every image chunk, in file order."""
    if data[:4] != b"Xcur" or len(data) < 16:
        raise ValueError(f"{name} is not an Xcursor file")
    try:
        header_size, _version, ntoc = struct.unpack_from("<III", data, 4)
        if header_size < 16 or header_size > len(data) or ntoc > (len(data) - header_size) // 12:
            raise ValueError(f"truncated Xcursor file {name}")
        entries = [struct.unpack_from("<III", data, header_size + i * 12) for i in range(ntoc)]
    except struct.error as e:
        raise ValueError(f"truncated Xcursor file {name}") from e
    images = [(size, pos) for kind, size, pos in entries if kind == _IMAGE_TYPE]
    if not images:
        raise ValueError(f"{name} has no images")
    if any(size <= 0 for size, _pos in images):
        raise ValueError(f"bad image size in {name}")
    return images


def closest_size(available, size: int) -> int:
    return min(available, key=lambda s: (abs(s - size), -s))


def _read_toc(f, name: str) -> list[tuple[int, int]]:
    f.seek(0, os.SEEK_END)
    total = f.tell()
    f.seek(0)
    head = f.read(16)
    if head[:4] == b"Xcur" and len(head) == 16:
        header_size, _v, ntoc = struct.unpack_from("<III", head, 4)
        if header_size < 16 or header_size > total or ntoc > (total - header_size) // 12:
            raise ValueError(f"truncated Xcursor file {name}")
        head += f.read(header_size - 16 + ntoc * 12)
    return _toc(head, name)


def read_sizes(path: Path) -> list[int]:
    """Nominal sizes from the table of contents, without reading the images."""
    with path.open("rb") as f:
        return sorted({size for size, _pos in _read_toc(f, path.name)})


def read_frames(path: Path, size: int | None = None) -> list[Frame]:
    """All frames, or only those of the nominal size closest to `size`.

    Reads only the chunks it needs: files that ship every size can be megabytes.
    """
    frames = []
    with path.open("rb") as f:
        file_size = os.fstat(f.fileno()).st_size
        toc = _read_toc(f, path.name)
        if size is not None:
            best = closest_size({s for s, _p in toc}, size)
            toc = [(s, p) for s, p in toc if s == best]
        for toc_size, pos in toc:
            f.seek(pos)
            header = f.read(36)
            if len(header) < 36:
                raise ValueError(f"truncated Xcursor file {path.name}")
            _h, _t, nominal, _v, width, height, xhot, yhot, delay = struct.unpack("<9I", header)
            if _h != 36 or _t != _IMAGE_TYPE:
                raise ValueError(f"bad image chunk in {path.name}")
            if nominal <= 0 or nominal != toc_size:
                raise ValueError(f"bad image size in {path.name}")
            if not width or not height or width > 0x7FFF or height > 0x7FFF:
                raise ValueError(f"bad image size in {path.name}")
            nbytes = width * height * 4
            if nbytes > file_size - (pos + 36):
                raise ValueError(f"truncated image in {path.name}")
            pixels = f.read(nbytes)
            if len(pixels) != nbytes:
                raise ValueError(f"truncated image in {path.name}")
            if xhot > width or yhot > height:
                raise ValueError(f"hotspot outside the image in {path.name}")
            # GDK rejects a hotspot on the far edge; libXcursor allows it.
            xhot, yhot = min(xhot, width - 1), min(yhot, height - 1)
            frames.append(Frame(nominal, width, height, xhot, yhot, delay, pixels))
    return frames


def sizes(frames: list[Frame]) -> list[int]:
    return sorted({f.size for f in frames})


def frames_for_size(frames: list[Frame], size: int) -> list[Frame]:
    best = closest_size(sizes(frames), size)
    return [f for f in frames if f.size == best]


def scaled(frame: Frame, size: int) -> tuple[int, int, int, int]:
    """Width, height and hotspot of `frame` drawn at nominal `size`."""
    if frame.size <= 0:
        raise ValueError("cursor image has no nominal size")
    # Some themes declare a nominal size of 1; use the image size for those.
    base = frame.size if frame.size >= 8 else max(frame.width, frame.height)
    if size == base:
        return frame.width, frame.height, frame.xhot, frame.yhot
    factor = size / base
    width = max(1, round(frame.width * factor))
    height = max(1, round(frame.height * factor))
    return (
        width,
        height,
        min(round(frame.xhot * factor), width - 1),
        min(round(frame.yhot * factor), height - 1),
    )


def to_texture(frame: Frame, size: int | None = None):
    """GPU texture of the frame, resampled when `size` differs from its own."""
    from gi.repository import Gdk, GdkPixbuf, GLib

    texture = Gdk.MemoryTexture.new(
        frame.width,
        frame.height,
        Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
        GLib.Bytes.new(frame.pixels),
        frame.width * 4,
    )
    if size is None:
        return texture
    width, height, _x, _y = scaled(frame, size)
    if width == frame.width and height == frame.height:
        return texture
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED)
    data, stride = downloader.download_bytes()
    pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
        data, GdkPixbuf.Colorspace.RGB, True, 8, frame.width, frame.height, stride
    )
    resized = pixbuf.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    if resized is None:
        raise MemoryError("could not scale cursor image")
    return Gdk.MemoryTexture.new(
        width,
        height,
        Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED,
        resized.read_pixel_bytes(),
        resized.get_rowstride(),
    )
