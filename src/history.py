# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
from collections.abc import Mapping
from pathlib import Path

from .storage import write_atomic

LIMIT = 20
# applied: [theme ID, size, unix time]; viewed: theme ID; searches: query text
KINDS = ("applied", "viewed", "searches")

History = dict[str, list]


def default_history_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    state_home = Path(env["XDG_STATE_HOME"]) if env.get("XDG_STATE_HOME") else home / ".local/state"
    return state_home / "cursors" / "history.json"


def _valid(kind: str, entry: object) -> bool:
    if kind == "applied":
        return (
            isinstance(entry, list)
            and len(entry) == 3
            and isinstance(entry[0], str)
            and bool(entry[0])
            and type(entry[1]) is int
            and type(entry[2]) in (int, float)
        )
    return isinstance(entry, str) and bool(entry)


def load_history(path: Path | None = None) -> History:
    path = default_history_path() if path is None else path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    history: History = {}
    for kind in KINDS:
        entries = data.get(kind)
        entries = entries if isinstance(entries, list) else []
        history[kind] = [e for e in entries if _valid(kind, e)][:LIMIT]
    return history


def record(history: History, kind: str, entry: list | str) -> None:
    """Put the entry first, replacing an older one for the same theme and size or text."""
    key = entry[:2] if kind == "applied" else entry
    rest = [e for e in history[kind] if (e[:2] if kind == "applied" else e) != key]
    history[kind] = [entry, *rest][:LIMIT]


def save_history(history: History, path: Path | None = None) -> Path:
    path = default_history_path() if path is None else path
    write_atomic(path, json.dumps(history, indent=2) + "\n")
    return path
