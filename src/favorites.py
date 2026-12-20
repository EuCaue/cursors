# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
from collections.abc import Iterable, Mapping
from pathlib import Path


def default_favorites_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    config_home = Path(env["XDG_CONFIG_HOME"]) if env.get("XDG_CONFIG_HOME") else home / ".config"
    return config_home / "cursors" / "favorites.json"


def load_favorites(path: Path | None = None) -> set[str]:
    path = default_favorites_path() if path is None else path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(data, list):
        return set()
    return {item for item in data if isinstance(item, str) and item}


def save_favorites(favorites: Iterable[str], path: Path | None = None) -> Path:
    path = default_favorites_path() if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = sorted({item for item in favorites if isinstance(item, str) and item})
    path.write_text(json.dumps(cleaned, indent=2) + "\n", encoding="utf-8")
    return path
