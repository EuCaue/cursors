# SPDX-License-Identifier: GPL-3.0-or-later

import struct
import sys
import types
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if "cursors" not in sys.modules:
    _pkg = types.ModuleType("cursors")
    _pkg.__path__ = [str(_SRC_DIR)]
    sys.modules["cursors"] = _pkg
