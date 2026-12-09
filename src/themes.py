# SPDX-License-Identifier: GPL-3.0-or-later

import configparser
import os
from dataclasses import dataclass
from pathlib import Path

from .names import ALIASES, SECTIONS
from .xcursor import Frame, frames_for_size, read_frames, sizes

_MAX_DEPTH = 10


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    cursors_dir: Path
    inherits: tuple[str, ...]


@dataclass(frozen=True)
class Resolved:
    path: Path
    theme: Theme


def search_dirs() -> list[Path]:
    home = Path.home()
    dirs = [home / ".icons"]
    if Path("/.flatpak-info").exists():
        # XDG_DATA_HOME points into the sandbox, so use the real path the manifest exposes.
        dirs += [
            home / ".local/share/icons",
            Path("/run/host/usr/local/share/icons"),
            Path("/run/host/share/icons"),
            Path("/run/host/usr/share/icons"),
        ]
    else:
        data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
        data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
        dirs += [data_home / "icons", Path("/usr/local/share/icons"), Path("/usr/share/icons")]
        dirs += [Path(d) / "icons" for d in data_dirs.split(":") if d]
    return list(dict.fromkeys(dirs))


def _unquote(value: str) -> str:
    return value.strip().strip('"').strip()


def _read_index(theme_dir: Path) -> tuple[str, tuple[str, ...]]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(theme_dir / "index.theme", encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return theme_dir.name, ()
    section = parser["Icon Theme"] if parser.has_section("Icon Theme") else {}
    name = _unquote(section.get("Name", "")) or theme_dir.name
    inherits = tuple(_unquote(i) for i in section.get("Inherits", "").split(",") if _unquote(i))
    return name, inherits


def find_themes(dirs: list[Path]) -> list[Theme]:
    found: dict[str, Theme] = {}
    for base in dirs:
        try:
            entries = sorted(base.iterdir())
        except OSError:
            continue
        for theme_dir in entries:
            if theme_dir.name in found or not (theme_dir / "cursors").is_dir():
                continue
            name, inherits = _read_index(theme_dir)
            found[theme_dir.name] = Theme(theme_dir.name, name, theme_dir / "cursors", inherits)
    return sorted(found.values(), key=lambda t: t.name.casefold())


def _real(path: Path) -> Path | None:
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def resolve(theme: Theme, name: str, by_id: dict[str, Theme]) -> Resolved | None:
    seen: set[str] = set()

    def walk(t: Theme, depth: int) -> Resolved | None:
        if t.id in seen or depth > _MAX_DEPTH:
            return None
        seen.add(t.id)
        for candidate in [name, *ALIASES.get(name, [])]:
            path = t.cursors_dir / candidate
            real = _real(path)
            if real is not None and real.is_file():
                return Resolved(path, t)
        for parent_id in t.inherits:
            parent = by_id.get(parent_id)
            if parent is not None and (hit := walk(parent, depth + 1)):
                return hit
        return None

    return walk(theme, 0)


def _section_names() -> list[str]:
    return [n for _, names in SECTIONS for n in names]


def others(theme: Theme, by_id: dict[str, Theme]) -> list[Path]:
    shown = set()
    for name in _section_names():
        hit = resolve(theme, name, by_id)
        if hit is not None:
            shown.add(_real(hit.path))
    try:
        entries = sorted(theme.cursors_dir.iterdir())
    except OSError:
        return []
    result = []
    for path in entries:
        real = _real(path)
        if real is not None and real.is_file() and real not in shown:
            result.append(path)
    return result


def theme_sizes(theme: Theme, by_id: dict[str, Theme]) -> list[int]:
    found: set[int] = set()
    for name in _section_names():
        hit = resolve(theme, name, by_id)
        if hit is None:
            continue
        try:
            found.update(sizes(read_frames(hit.path)))
        except (OSError, ValueError):
            continue
    return sorted(found)


def default_size(available: list[int]) -> int:
    return min(available, key=lambda s: (abs(s - 32), -s))


def sample_frames(
    theme: Theme, by_id: dict[str, Theme], names: list[str], size: int
) -> list[Frame]:
    """First frame nearest `size` for each name the theme has. Safe off the main thread."""
    frames = []
    for name in names:
        hit = resolve(theme, name, by_id)
        if hit is None:
            continue
        try:
            frames.append(frames_for_size(read_frames(hit.path), size)[0])
        except (OSError, ValueError):
            continue
    return frames
