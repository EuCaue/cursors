# SPDX-License-Identifier: GPL-3.0-or-later

import pytest
from gi.repository import Gdk, Gtk

from cursors.cursor_cell import accessible_label
from cursors.xcursor import Frame

# init_check() succeeds without a display, and a widget made then crashes.
needs_display = pytest.mark.skipif(
    not Gtk.init_check() or Gdk.Display.get_default() is None, reason="needs a display"
)


def test_accessible_label():
    f = Frame(32, 32, 32, 0, 0, 50, b"")
    assert accessible_label("Link", f, True) == "Link, 32×32, animated"
    assert accessible_label("Link", f, False) == "Link, 32×32"
    assert accessible_label("Link", None, False) == "Link, missing"


def test_cursor_for_non_native_size_with_hotspot_on_edge():
    from cursors.cursor_cell import cursor_for

    frame = Frame(24, 24, 24, 23, 23, 0, bytes(24 * 24 * 4))
    assert cursor_for(frame, 8) is not None


@needs_display
def test_vector_frame_has_no_scaled_tooltip():
    from cursors.cursor_cell import CursorCell

    cell = CursorCell("Default", "default")
    pixels = bytes(48 * 48 * 4)
    cell.set_frames([Frame(48, 48, 48, 0, 0, 0, pixels)], 24)
    assert cell.get_tooltip_text() == "default · Scaled from 48 px"
    cell.set_frames([Frame(48, 48, 48, 0, 0, 0, pixels, vector=True)], 24)
    assert cell.get_tooltip_text() == "default"


@needs_display
def test_hotspot_dot_is_not_mirrored_in_right_to_left():
    from cursors.cursor_cell import CursorCell

    Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)
    try:
        cell = CursorCell("Default", "default")
        cell.set_frames([Frame(48, 48, 48, 4, 4, 0, bytes(48 * 48 * 4))], 48)
        window = Gtk.Window(child=cell)
        width = window.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        height = window.measure(Gtk.Orientation.VERTICAL, width)[1]
        window.allocate(width, height, -1, None)
        ok, bounds = cell._dot.compute_bounds(cell._picture)
        assert ok and bounds.get_x() == 2
    finally:
        Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)
