# SPDX-License-Identifier: GPL-3.0-or-later

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .names import ALIASES, SECTIONS
from .xcursor import Frame, read_frames, read_sizes

_MAX_DEPTH = 10


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    cursors_dir: Path
    inherits: tuple[str, ...]


@dataclass(frozen=True)
class SearchTerm:
    text: str
    negate: bool
    pattern: re.Pattern[str] | None


Query = tuple[SearchTerm, ...]


@dataclass(frozen=True)
class Resolved:
    path: Path
    theme: Theme


def search_dirs() -> list[Path]:
    home = Path.home()
    if Path("/.flatpak-info").exists():
        # XDG_DATA_HOME points into the sandbox, so use the real path the manifest exposes.
        # ~/.icons is only visible after `flatpak override --filesystem=~/.icons:ro`.
        return [
            home / ".icons",
            home / ".local/share/icons",
            Path("/run/host/usr/local/share/icons"),
            Path("/run/host/share/icons"),
            Path("/run/host/usr/share/icons"),
        ]
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [home / ".icons", data_home / "icons"]
    dirs += [Path(d) / "icons" for d in data_dirs.split(":") if d]
    return list(dict.fromkeys(dirs))


def home_icons_allowed(flatpak_info: str) -> bool:
    """Whether the sandbox described by /.flatpak-info can read ~/.icons."""
    in_context = False
    grants: set[str] = set()
    for line in flatpak_info.splitlines():
        line = line.strip()
        if line.startswith("["):
            if in_context:
                break
            in_context = line == "[Context]"
        elif in_context and line.startswith("filesystems="):
            grants.update(
                entry.split(":")[0].rstrip("/") for entry in line.split("=", 1)[1].split(";")
            )
    return bool(grants & {"~/.icons", "~", "home", "host"})


def home_icons_hidden() -> bool:
    """True inside a Flatpak that was not given access to ~/.icons."""
    try:
        return not home_icons_allowed(Path("/.flatpak-info").read_text(errors="replace"))
    except OSError:
        return False


def _unquote(value: str) -> str:
    return value.strip().strip('"').strip()


def _read_index(theme_dir: Path) -> tuple[str, tuple[str, ...]]:
    # A hand parser: configparser was 90% of startup with ~11k themes.
    try:
        text = (theme_dir / "index.theme").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return theme_dir.name, ()
    name, inherits, in_section = "", "", False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            in_section = line == "[Icon Theme]"
        elif in_section and "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            if key == "Name":
                name = value
            elif key == "Inherits":
                inherits = value
    parents = tuple(p for p in (_unquote(i) for i in inherits.split(",")) if p)
    name = _unquote(name)
    if "\ufffd" in name:
        name = ""
    return name or theme_dir.name, parents


def find_themes(dirs: list[Path]) -> list[Theme]:
    found: dict[str, Theme] = {}
    for base in dirs:
        try:
            entries = sorted(os.scandir(base), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            if entry.name in found or not os.path.isdir(os.path.join(entry.path, "cursors")):
                continue
            theme_dir = Path(entry.path)
            name, inherits = _read_index(theme_dir)
            found[entry.name] = Theme(entry.name, name, theme_dir / "cursors", inherits)
    return sorted(found.values(), key=lambda t: t.name.casefold())


def _is_subsequence(term: str, field: str) -> bool:
    chars = iter(field)
    return all(c in chars for c in term)


def compile_query(query: str) -> Query:
    terms = []
    for token in query.split():
        if token in ("-", "!"):
            continue
        negate = len(token) > 1 and token[0] in ("-", "!")
        if negate:
            token = token[1:]
        pattern = None
        if len(token) >= 2 and token.startswith("/") and token.endswith("/"):
            text = source = token[1:-1]
        elif any(c in ".*+?[](){}|^$\\" for c in token):
            text = source = token
        else:
            text = token
            source = None
        if source is not None:
            try:
                pattern = re.compile(source, re.IGNORECASE)
            except re.error:
                pattern = None
        terms.append(SearchTerm(text, negate, pattern))
    return tuple(terms)


def matches_query(query: Query, theme: Theme) -> bool:
    fields = (theme.name, theme.id)
    folded = tuple(field.casefold() for field in fields)
    for term in query:
        if term.pattern is not None:
            matched = any(term.pattern.search(field) for field in fields)
        else:
            matched = any(_is_subsequence(term.text.casefold(), field) for field in folded)
        if matched == term.negate:
            return False
    return True


def matches_theme(query: str, theme: Theme) -> bool:
    return matches_query(compile_query(query), theme)


def find_theme(themes: Iterable[Theme], identifier: str) -> Theme | None:
    target = identifier.casefold()
    for theme in themes:
        if theme.id.casefold() == target or theme.name.casefold() == target:
            return theme
    return None


def _real(path: Path) -> Path | None:
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def resolve(theme: Theme, name: str, by_id: dict[str, Theme]) -> Resolved | None:
    seen: dict[str, int] = {}

    def walk(t: Theme, depth: int) -> Resolved | None:
        if depth > _MAX_DEPTH or seen.get(t.id, depth + 1) <= depth:
            return None
        seen[t.id] = depth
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
    alias_names = {alias for aliases in ALIASES.values() for alias in aliases}
    try:
        entries = sorted(theme.cursors_dir.iterdir())
    except OSError:
        return []
    result = []
    for path in entries:
        real = _real(path)
        if (
            path.name not in alias_names
            and real is not None
            and real.is_file()
            and real not in shown
        ):
            result.append(path)
    return result


def theme_sizes(theme: Theme, by_id: dict[str, Theme]) -> list[int]:
    found: set[int] = set()
    for name in _section_names():
        hit = resolve(theme, name, by_id)
        if hit is None:
            continue
        try:
            found.update(read_sizes(hit.path))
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
            frames.append(read_frames(hit.path, size)[0])
        except (OSError, ValueError):
            continue
    return frames
