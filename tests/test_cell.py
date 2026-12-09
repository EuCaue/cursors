# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.cursor_cell import accessible_label
from cursors.xcursor import Frame


def test_accessible_label():
    f = Frame(32, 32, 32, 0, 0, 50, b"")
    assert accessible_label("Link", f, True) == "Link, 32×32, animated"
    assert accessible_label("Link", f, False) == "Link, 32×32"
    assert accessible_label("Link", None, False) == "Link, missing"
