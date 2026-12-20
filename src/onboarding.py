# SPDX-License-Identifier: GPL-3.0-or-later

import os
from collections.abc import Mapping
from pathlib import Path


def default_welcome_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    config_home = Path(env["XDG_CONFIG_HOME"]) if env.get("XDG_CONFIG_HOME") else home / ".config"
    return config_home / "cursors" / "welcome"


def welcome_seen(path: Path | None = None) -> bool:
    target = default_welcome_path() if path is None else path
    return target.exists()


def mark_welcome_seen(path: Path | None = None) -> Path:
    target = default_welcome_path() if path is None else path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("1\n", encoding="utf-8")
    return target
