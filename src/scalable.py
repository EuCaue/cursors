# SPDX-License-Identifier: GPL-3.0-or-later

import json
import math
import re
import stat
import sys
import tomllib
import zipfile
import zlib
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum, IntEnum
from gettext import gettext as _
from pathlib import Path
from typing import Any, cast

import gi
from gi.repository import GLib

from .names import ALIASES, SECTIONS
from .themes import Theme, resolve
from .xcursor import Frame

try:
    gi.require_version("Rsvg", "2.0")
    gi.require_foreign("cairo")
    import cairo
    from gi.repository import Rsvg

    AVAILABLE = True
except (ImportError, ValueError):
    AVAILABLE = False
    cairo = Rsvg = cast(Any, None)

MAX_METADATA_BYTES = 1024 * 1024
MAX_SVG_BYTES = 4 * 1024 * 1024
MAX_FRAMES = 512
MAX_SIDE = 4096
MAX_DELAY = 60_000
MAX_ANIMATION_BYTES = 64 * 1024 * 1024

_IMAGE = re.compile(rb"<(?:\w+:)?image[\s/>]")
_BAD_THEME = (
    OSError,
    ValueError,
    OverflowError,
    KeyError,
    TypeError,
    RecursionError,
    NotImplementedError,
    RuntimeError,  # encrypted archive member
    zipfile.BadZipFile,
    zipfile.LargeZipFile,
    zlib.error,
    GLib.Error,
)


class Format(Enum):
    DESKTOP = "desktop"  # cursors_scalable: GNOME 51 and Plasma 6.2
    HYPRLAND = "hyprland"  # hyprcursors


class Status(IntEnum):
    BITMAP = 0
    PARTLY = 1
    SCALABLE = 2


@dataclass(frozen=True)
class SvgFrame:
    data: bytes
    width: float
    height: float
    nominal_size: float
    xhot: float
    yhot: float
    delay: int


Shape = tuple[SvgFrame, ...]


def _plain_name(name: object) -> str:
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or "\0" in name:
        raise ValueError(f"unsafe file name {name!r}")
    return name


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"not a number: {value!r}")
    return value


def _delay(value: float) -> int:
    return int(min(max(value, 0), MAX_DELAY))


def _read(path: Path, limit: int) -> bytes:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError(f"{path} is not a file of at most {limit} bytes")
    return path.read_bytes()


def _read_member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > limit:
        raise ValueError(f"{name} is larger than {limit} bytes")
    return archive.read(info)


def _check_vector(data: bytes) -> bytes:
    if _IMAGE.search(data):
        raise ValueError("the SVG holds a bitmap")
    return data


def _desktop_shape(folder: Path) -> Shape:
    entries = json.loads(_read(folder / "metadata.json", MAX_METADATA_BYTES))
    if not isinstance(entries, list) or not 0 < len(entries) <= MAX_FRAMES:
        raise ValueError(f"bad metadata in {folder}")
    frames = []
    for entry in entries:
        nominal = _number(entry["nominal_size"])
        if nominal <= 0:
            raise ValueError(f"bad nominal size in {folder}")
        data = _check_vector(_read(folder / _plain_name(entry["filename"]), MAX_SVG_BYTES))
        known, width, height = Rsvg.Handle.new_from_data(data).get_intrinsic_size_in_pixels()
        if not known or width <= 0 or height <= 0:
            raise ValueError(f"no canvas size in {folder}")
        xhot = _number(entry.get("hotspot_x", 0))
        yhot = _number(entry.get("hotspot_y", 0))
        delay = _delay(_number(entry.get("delay", 0)))
        frames.append(SvgFrame(data, width, height, nominal, xhot, yhot, delay))
    return tuple(frames)


def _parse_hypr(text: str, toml: bool) -> dict[str, list[str]]:
    """Every value of each key; TOML joins repeated keys with semicolons."""
    values: dict[str, list[str]] = {}
    if toml:
        general = tomllib.loads(text)["General"]
        if not isinstance(general, dict):
            raise ValueError("General is not a table")
        for key, value in general.items():
            values[key] = [part.strip() for part in str(value).split(";") if part.strip()]
        return values
    for line in text.splitlines():
        key, equals, value = line.partition("#")[0].partition("=")
        if equals:
            values.setdefault(key.strip(), []).append(value.strip())
    return values


def _hypr_folder(theme_dir: Path) -> Path:
    for name in ("manifest.hl", "manifest.toml"):
        path = theme_dir / name
        if path.is_file():
            text = _read(path, MAX_METADATA_BYTES).decode(errors="replace")
            folder = _parse_hypr(text, path.suffix == ".toml")["cursors_directory"][-1]
            return theme_dir / _plain_name(folder)
    raise FileNotFoundError(f"no Hyprcursor manifest in {theme_dir}")


def _hypr_meta(archive: zipfile.ZipFile) -> dict[str, list[str]]:
    toml = "meta.hl" not in archive.namelist()
    name = "meta.toml" if toml else "meta.hl"
    text = _read_member(archive, name, MAX_METADATA_BYTES).decode(errors="replace")
    return _parse_hypr(text, toml)


def _hypr_shape(path: Path) -> Shape:
    frames = []
    with zipfile.ZipFile(path) as archive:
        meta = _hypr_meta(archive)
        xhot = _number(float(meta.get("hotspot_x", ["0"])[-1]))
        yhot = _number(float(meta.get("hotspot_y", ["0"])[-1]))
        sizes = meta["define_size"]
        if not 0 < len(sizes) <= MAX_FRAMES:
            raise ValueError(f"bad frame count in {path}")
        for value in sizes:
            _size, name, *delay = (part.strip() for part in value.split(","))
            if not name.lower().endswith(".svg"):
                raise ValueError(f"{path} holds bitmaps")
            data = _check_vector(_read_member(archive, _plain_name(name), MAX_SVG_BYTES))
            Rsvg.Handle.new_from_data(data)
            # Hyprcursor images are square and always drawn at the cursor size.
            milliseconds = _delay(_number(float(delay[0]))) if delay else 0
            frames.append(SvgFrame(data, 1, 1, 1, xhot, yhot, milliseconds))
    return tuple(frames)


class ThemeSvgs:
    """The scalable cursors in one theme folder. Broken ones count as missing."""

    def __init__(self, theme_dir: Path):
        self._dir = theme_dir
        self._hypr_paths: dict[str, Path] | None = None

    def _hypr_index(self) -> dict[str, Path]:
        if self._hypr_paths is not None:
            return self._hypr_paths
        stems: dict[str, Path] = {}
        overrides: dict[str, Path] = {}
        try:
            paths = sorted(_hypr_folder(self._dir).glob("*.hlc"))
        except _BAD_THEME:
            paths = []
        for path in paths:
            if not path.is_file():
                continue
            stems[path.stem] = path
            try:
                with zipfile.ZipFile(path) as archive:
                    for name in _hypr_meta(archive).get("define_override", []):
                        overrides.setdefault(name, path)
            except _BAD_THEME:
                continue
        self._hypr_paths = overrides | stems
        return self._hypr_paths

    def shape(self, fmt: Format, names: Sequence[str]) -> Shape | None:
        """The first of `names` the theme has, or None if it is not a vector cursor."""
        if not AVAILABLE:
            return None
        try:
            for name in names:
                if fmt is Format.HYPRLAND:
                    path = self._hypr_index().get(name)
                    if path is not None:
                        return _hypr_shape(path)
                else:
                    folder = self._dir / "cursors_scalable" / _plain_name(name)
                    if folder.is_dir():
                        return _desktop_shape(folder)
        except _BAD_THEME:
            return None
        return None


def draw(frame: SvgFrame, size: int) -> Frame:
    """The frame at nominal `size`, as premultiplied BGRA like an Xcursor image."""
    scale = size / frame.nominal_size
    if max(frame.width, frame.height) * scale > MAX_SIDE:
        raise ValueError(f"cursor image is larger than {MAX_SIDE} px")
    width = max(1, round(frame.width * scale))
    height = max(1, round(frame.height * scale))
    xhot = round(min(max(0, frame.xhot * scale), width - 1))
    yhot = round(min(max(0, frame.yhot * scale), height - 1))
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    viewport = Rsvg.Rectangle()
    viewport.x, viewport.y, viewport.width, viewport.height = 0, 0, width, height
    try:
        handle = Rsvg.Handle.new_from_data(frame.data)
        handle.render_document(cairo.Context(surface), viewport)
    except GLib.Error as e:
        raise ValueError(e.message) from e
    surface.flush()
    return Frame(
        size,
        width,
        height,
        xhot,
        yhot,
        frame.delay,
        bytes(surface.get_data()),
        vector=True,
    )


def draw_shape(shape: Shape, size: int, scale: int) -> list[Frame]:
    """Every frame for a screen with `scale` device pixels per pixel."""
    if len(shape) > 1:
        area = sum(f.width * f.height * (size / f.nominal_size) ** 2 for f in shape)
        if area * 4 > MAX_ANIMATION_BYTES:
            raise ValueError("the animation is too large")
        if area * 4 * scale**2 > MAX_ANIMATION_BYTES:
            scale = 1
    return [draw(frame, size * scale) for frame in shape]


def draw_all(
    shapes: Iterable[tuple[Path, Shape]],
    size: int,
    scale: int,
    should_continue: Callable[[], bool],
) -> Iterator[tuple[Path, list[Frame]]]:
    for path, shape in shapes:
        if not should_continue():
            return
        try:
            frames = draw_shape(shape, size, scale)
        except (ValueError, OverflowError, MemoryError, cairo.Error) as e:
            print(f"cursors: {path}: {e}", file=sys.stderr)
            continue
        yield path, frames


def shape_names(path: Path, name: str) -> list[str]:
    """Names the SVG version of the cursor file `path`, shown as `name`, may have."""
    return list(dict.fromkeys([path.name, name, *ALIASES.get(name, []), path.resolve().name]))


def theme_status(theme: Theme, by_id: dict[str, Theme], svgs: ThemeSvgs) -> dict[Format, Status]:
    """How much of the theme's own cursors each format draws from vectors."""
    own = []
    for _title, names in SECTIONS:
        for name in names:
            hit = resolve(theme, name, by_id)
            if hit is not None and hit.theme.id == theme.id:
                own.append(shape_names(hit.path, name))
    status = {}
    for fmt in Format:
        vector = [svgs.shape(fmt, names) is not None for names in own]
        if not any(vector):
            status[fmt] = Status.BITMAP
        else:
            status[fmt] = Status.SCALABLE if all(vector) else Status.PARTLY
    return status


def subtitle(status: dict[Format, Status]) -> str:
    best = max(status.values(), default=Status.BITMAP)
    if best is Status.SCALABLE:
        return _("Scalable")
    return _("Partly Scalable") if best is Status.PARTLY else ""


def size_hint(status: dict[Format, Status], largest: int | None, home_icons: bool) -> str:
    """What to expect at large sizes. GNOME does not look for SVGs in ~/.icons."""
    best = max(status.values(), default=Status.BITMAP)
    if best is Status.BITMAP:
        if largest is None:
            return ""
        return _("Largest image: {size} px. Larger sizes are blurry").format(size=largest)
    formats = {fmt for fmt, value in status.items() if value is best}
    if formats == {Format.HYPRLAND}:
        desktops = _("Hyprland")
    elif formats == {Format.DESKTOP}:
        desktops = _("Plasma 6.2 or later") if home_icons else _("GNOME 51 and Plasma 6.2 or later")
    elif home_icons:
        desktops = _("Plasma 6.2 or later and Hyprland")
    else:
        desktops = _("GNOME 51, Plasma 6.2 or later, and Hyprland")
    if best is Status.SCALABLE:
        return _("Sharp at any size on {desktops}").format(desktops=desktops)
    return _("Some cursors are sharp at any size on {desktops}").format(desktops=desktops)
