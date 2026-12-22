# SPDX-License-Identifier: GPL-3.0-or-later

import os
import tempfile
from pathlib import Path


def write_atomic(path: Path, content: str) -> None:
    """Replace the file in one step, so a crash never leaves it half written."""
    path = Path(os.path.realpath(path))  # keep symlinked config files as links
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as tmp:
            tmp_path = tmp.name
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise
