# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.cursor_cell import accessible_label
from cursors.xcursor import Frame


def test_accessible_label():
    f = Frame(32, 32, 32, 0, 0, 50, b"")
    assert accessible_label("Link", f, True) == "Link, 32×32, animated"
    assert accessible_label("Link", f, False) == "Link, 32×32"
    assert accessible_label("Link", None, False) == "Link, missing"


def test_cursor_for_non_native_size_with_hotspot_on_edge():
    from cursors.cursor_cell import cursor_for

    frame = Frame(24, 24, 24, 23, 23, 0, bytes(24 * 24 * 4))
    assert cursor_for(frame, 8) is not None
