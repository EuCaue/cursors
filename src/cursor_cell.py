# SPDX-License-Identifier: GPL-3.0-or-later

import sys
from gettext import gettext as _

from gi.repository import Gdk, GLib, Gtk

from .xcursor import Frame, scaled, to_texture

_DOT = 4
animate = True  # the Animate Cursors preference; set by the theme page


def accessible_label(label: str, frame: Frame | None, animated: bool, size: int = 0) -> str:
    if frame is None:
        return _("{name}, missing").format(name=label)
    width, height, _x, _y = scaled(frame, size or frame.size)
    text = _("{label}, {width}×{height}").format(label=label, width=width, height=height)
    return _("{text}, animated").format(text=text) if animated else text


def animations_enabled() -> bool:
    settings = Gtk.Settings.get_default()
    return animate and (settings is None or settings.props.gtk_enable_animations)


def cursor_for(frame: Frame, size: int) -> Gdk.Cursor:
    _w, _h, xhot, yhot = scaled(frame, size)
    return Gdk.Cursor.new_from_texture(to_texture(frame, size), xhot, yhot, None)


class CursorCell(Gtk.Box):
    """One cursor: its image at the chosen size, a dot on the click point and its name."""

    def __init__(self, label: str, tooltip: str):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=6, accessible_role=Gtk.AccessibleRole.IMG
        )
        self.set_size_request(96, -1)
        self.set_margin_top(6)
        self.set_margin_bottom(6)
        self._label = label
        self.cursor_name = tooltip
        self._frames: list[Frame] = []
        self._textures: list[Gdk.Texture] = []
        self._cursors: dict[int, Gdk.Cursor] = {}  # built on hover: scaling costs CPU
        self._size = 0
        self._hovered = False
        self._hotspot = True
        self._index = 0
        self._timer = 0

        self._picture = Gtk.Picture(content_fit=Gtk.ContentFit.FILL, halign=Gtk.Align.CENTER)
        self._dot = Gtk.Box(halign=Gtk.Align.START, valign=Gtk.Align.START, can_target=False)
        self._dot.set_size_request(_DOT, _DOT)
        # The image is not mirrored in right-to-left languages, so its click point must not be.
        self._dot.set_direction(Gtk.TextDirection.LTR)
        self._dot.add_css_class("hotspot")
        overlay = Gtk.Overlay(child=self._picture, halign=Gtk.Align.CENTER)
        overlay.add_overlay(self._dot)
        self._stage = Gtk.Box(halign=Gtk.Align.CENTER)
        self._stage.append(overlay)

        self._name = Gtk.Label(
            label=label, wrap=True, justify=Gtk.Justification.CENTER, valign=Gtk.Align.START
        )
        self._name.set_max_width_chars(14)
        self._name.add_css_class("caption")
        self._note = Gtk.Label(visible=False, wrap=True, justify=Gtk.Justification.CENTER)
        self._note.set_max_width_chars(14)
        self._note.add_css_class("caption")
        self._note.add_css_class("dim-label")

        self.append(self._stage)
        self.append(self._name)
        self.append(self._note)
        self._note.set_vexpand(True)
        self._note.set_valign(Gtk.Align.START)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._on_enter)
        motion.connect("leave", self._on_leave)
        self.add_controller(motion)
        self.connect("map", lambda *_: self._start())
        self.connect("unmap", lambda *_: self._stop())

    def set_frames(self, frames: list[Frame], size: int, note: str | None = None) -> None:
        if not frames:
            self.set_missing()
            return
        self._stop()
        self._frames = frames
        self._size = size
        self._textures = [to_texture(f) for f in frames]  # the GPU scales these for display
        self._cursors = {}
        self._index = 0
        self.remove_css_class("dim-label")
        self._set_note(note)
        first = self._frames[0]
        tip = self.cursor_name
        if first.size != size and not first.vector:
            tip = _("{name} · Scaled from {size} px").format(name=tip, size=first.size)
        self.set_tooltip_text(tip)
        animated = len(self._frames) > 1
        self.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [accessible_label(self._label, first, animated, size), note or tip],
        )
        self._show(0)
        if self.get_mapped():
            self._start()

    def set_hotspot(self, visible: bool) -> None:
        self._hotspot = visible
        self._dot.set_visible(visible and bool(self._frames))

    def set_missing(self) -> None:
        self._clear(_("Missing"))
        self.update_property(
            [Gtk.AccessibleProperty.LABEL], [accessible_label(self._label, None, False)]
        )

    def set_unreadable(self, error: Exception) -> None:
        print(f"cursors: {self.cursor_name}: {error}", file=sys.stderr)
        note = _("Unreadable")
        self._clear(note)
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            [_("{label}, {note}").format(label=self._label, note=note)],
        )

    def _clear(self, note: str) -> None:
        self._stop()
        self._frames, self._textures, self._cursors = [], [], {}
        self._picture.set_paintable(None)
        self._dot.set_visible(False)
        self.set_cursor(None)
        self.set_tooltip_text(self.cursor_name)
        self.add_css_class("dim-label")
        self._set_note(note)
        self.update_property([Gtk.AccessibleProperty.DESCRIPTION], [note])

    def _set_note(self, note: str | None) -> None:
        self._note.set_label(note or "")
        self._note.set_visible(bool(note))

    def _show(self, index: int) -> None:
        width, height, xhot, yhot = scaled(self._frames[index], self._size)
        self._picture.set_paintable(self._textures[index])
        self._picture.set_size_request(width, height)
        self._dot.set_visible(self._hotspot)
        self._dot.set_margin_start(max(0, xhot - _DOT // 2))
        self._dot.set_margin_top(max(0, yhot - _DOT // 2))
        if self._hovered:
            self._apply_cursor()

    def _apply_cursor(self) -> None:
        if not self._frames:
            return
        if self._index not in self._cursors:
            self._cursors[self._index] = cursor_for(self._frames[self._index], self._size)
        self.set_cursor(self._cursors[self._index])

    def _on_enter(self, *_args) -> None:
        self._hovered = True
        self._apply_cursor()

    def _on_leave(self, *_args) -> None:
        self._hovered = False

    def _start(self) -> None:
        if self._timer or len(self._frames) < 2 or not animations_enabled():
            return
        self._timer = GLib.timeout_add(max(self._frames[self._index].delay, 16), self._tick)

    def _stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self) -> bool:
        self._index = (self._index + 1) % len(self._frames)
        self._show(self._index)
        self._timer = 0
        self._start()
        return GLib.SOURCE_REMOVE
