# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
import re
import signal
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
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
    folded_id: str = field(init=False, repr=False, compare=False)
    folded_name: str = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "folded_id", self.id.casefold())
        object.__setattr__(self, "folded_name", self.name.casefold())


@dataclass(frozen=True)
class SearchTerm:
    text: str
    negate: bool
    pattern: re.Pattern[str] | None
    folded: str = ""
    error: str = ""  # why a /regex/ term did not compile; it then matches as plain text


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


def default_index_cache_path(
    env: Mapping[str, str] | None = None, home: Path | None = None
) -> Path:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    cache_home = Path(env["XDG_CACHE_HOME"]) if env.get("XDG_CACHE_HOME") else home / ".cache"
    return cache_home / "cursors" / "index.json"


def _parse_index(text: str, fallback_name: str) -> tuple[str, tuple[str, ...]]:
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
    return name or fallback_name, parents


def _read_index_file(index_path: str, fallback_name: str) -> tuple[str, tuple[str, ...]] | None:
    try:
        with open(index_path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    return _parse_index(text, fallback_name)


def _load_index_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_index_cache(path: Path, data: dict) -> None:
    tmp_path: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as tmp:
            tmp_path = tmp.name
            json.dump(data, tmp, separators=(",", ":"))
        os.replace(tmp_path, path)
    except OSError:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def find_themes(dirs: list[Path], cache_path: Path | None = None) -> list[Theme]:
    cache = _load_index_cache(cache_path) if cache_path is not None else {}
    updated: dict[str, list] = {}
    dirty = False
    found: dict[str, Theme] = {}
    for base in dirs:
        try:
            entries = os.scandir(base)
        except OSError:
            continue
        with entries:
            for entry in entries:
                if entry.name in found:
                    continue
                cursors = os.path.join(entry.path, "cursors")
                if not os.path.isdir(cursors):
                    continue
                index_path = os.path.join(entry.path, "index.theme")
                name, parents = entry.name, ()
                try:
                    st = os.stat(index_path)
                except OSError:
                    pass
                else:
                    sig = [st.st_mtime_ns, st.st_size, st.st_ctime_ns, st.st_ino]
                    cached = cache.get(entry.path)
                    if (
                        isinstance(cached, list)
                        and len(cached) == 6
                        and cached[:4] == sig
                        and isinstance(cached[4], str)
                        and isinstance(cached[5], list)
                    ):
                        name = cached[4]
                        parents = tuple(p for p in cached[5] if isinstance(p, str))
                        entry_value = [*sig, name, list(parents)]
                    else:
                        parsed = _read_index_file(index_path, entry.name)
                        if parsed is None:
                            entry_value = None
                        else:
                            name, parents = parsed
                            entry_value = [*sig, name, list(parents)]
                            dirty = True
                    if entry_value is not None:
                        updated[entry.path] = entry_value
                        if cache.get(entry.path) != entry_value:
                            dirty = True
                found[entry.name] = Theme(entry.name, name, Path(cursors), parents)
    if cache_path is not None and (dirty or len(updated) != len(cache)):
        _save_index_cache(cache_path, updated)
    return sorted(found.values(), key=lambda t: (t.name.casefold(), t.id.casefold()))


def _is_subsequence(term: str, field: str) -> bool:
    chars = iter(field)
    return all(c in chars for c in term)


def compile_query(query: str) -> Query:
    terms = []
    for token in query.split():
        if token == "!":
            continue
        negate = len(token) > 1 and token[0] == "!"
        if negate:
            token = token[1:]
        pattern = None
        error = ""
        if len(token) >= 2 and token.startswith("/") and token.endswith("/"):
            text = token[1:-1]
            try:
                pattern = re.compile(text, re.IGNORECASE)
            except re.error as e:
                error = str(e)
        else:
            text = token
        folded = text.casefold() if pattern is None else ""
        terms.append(SearchTerm(text, negate, pattern, folded, error))
    return tuple(terms)


def matches_query(query: Query, theme: Theme) -> bool:
    fields = (theme.name, theme.id)
    for term in query:
        if term.pattern is not None:
            matched = any(term.pattern.search(field) for field in fields)
        else:
            matched = any(
                _is_subsequence(term.folded, field)
                for field in (theme.folded_name, theme.folded_id)
            )
        if matched == term.negate:
            return False
    return True


def _search_timed_out(*_args) -> None:
    raise TimeoutError


def search_themes(query: Query, themes: Iterable[Theme], timeout: float = 1.0) -> set[str]:
    """IDs of the matching themes; none if a regex takes too long. Main thread only."""
    if all(term.pattern is None for term in query):
        return {t.id for t in themes if matches_query(query, t)}
    # Python's regex engine has no timeout, but it does stop when a signal handler raises.
    previous = signal.signal(signal.SIGALRM, _search_timed_out)
    try:
        signal.setitimer(signal.ITIMER_REAL, timeout)
        try:
            return {t.id for t in themes if matches_query(query, t)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    except TimeoutError:
        return set()
    finally:
        signal.signal(signal.SIGALRM, previous)


def matches_theme(query: str, theme: Theme) -> bool:
    return matches_query(compile_query(query), theme)


def find_theme(themes: Iterable[Theme], identifier: str) -> Theme | None:
    target = identifier.casefold()
    matches = [t for t in themes if target in (t.folded_id, t.folded_name)]
    # Forks often keep the original display name, so an ID match wins.
    return min(matches, key=lambda t: (t.id != identifier, t.folded_id != target), default=None)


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
    theme: Theme,
    by_id: dict[str, Theme],
    names: list[str],
    size: int,
    should_continue: Callable[[], bool] | None = None,
) -> list[Frame]:
    """First frame nearest `size` for each name the theme has. Safe off the main thread."""
    frames = []
    for name in names:
        if should_continue is not None and not should_continue():
            break
        hit = resolve(theme, name, by_id)
        if hit is None:
            continue
        try:
            frames.append(read_frames(hit.path, size)[0])
        except (OSError, ValueError):
            continue
    return frames
