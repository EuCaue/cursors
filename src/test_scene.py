# SPDX-License-Identifier: GPL-3.0-or-later

from collections.abc import Callable
from gettext import gettext as _
from pathlib import Path

from gi.repository import Adw, Gdk, GLib, GObject, Gtk

from .cursor_cell import animations_enabled, cursor_for
from .names import LABELS
from .themes import Theme, resolve
from .xcursor import Frame

_BORDER = 12
_RESIZE_GRID = [
    ["nw-resize", "n-resize", "ne-resize"],
    ["w-resize", None, "e-resize"],
    ["sw-resize", "s-resize", "se-resize"],
]


class _Area:
    """A widget whose pointer becomes one theme cursor, animated while hovered."""

    def __init__(self, widget: Gtk.Widget, name: str, caption: Gtk.Label | None):
        self.widget = widget
        self.name = name
        self.caption = caption
        self.path: Path | None = None
        self.frames: list[Frame] | None = None
        self.size = 0
        self._cursors: dict[int, Gdk.Cursor] = {}  # built on hover: scaling costs CPU
        self.index = 0
        self.timer = 0
        self.hovered = False
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self.enter())
        motion.connect("leave", lambda *_: self.leave())
        widget.add_controller(motion)
        widget.connect("unmap", lambda *_: self.leave())

    def set_frames(self, frames: list[Frame] | None, size: int) -> None:
        self.stop()
        self.frames, self.size = frames, size
        self._cursors = {}
        self.index = 0
        self.widget.set_cursor(None)
        if self.caption is not None:
            label = _(LABELS[self.name])
            self.caption.set_label(label if frames else _("{name}, missing").format(name=label))
        if self.hovered:
            self.enter()

    def cursor(self, index: int) -> Gdk.Cursor | None:
        if not self.frames:
            return None
        if index not in self._cursors:
            self._cursors[index] = cursor_for(self.frames[index], self.size)
        return self._cursors[index]

    def enter(self) -> None:
        self.hovered = True
        self.widget.set_cursor(self.cursor(self.index))
        self.start()

    def leave(self) -> None:
        self.hovered = False
        self.stop()

    def start(self) -> None:
        if self.timer or not self.frames or len(self.frames) < 2 or not animations_enabled():
            return
        self.timer = GLib.timeout_add(max(self.frames[self.index].delay, 16), self._tick)

    def stop(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _tick(self) -> bool:
        assert self.frames
        self.index = (self.index + 1) % len(self.frames)
        self.widget.set_cursor(self.cursor(self.index))
        self.timer = 0
        self.start()
        return GLib.SOURCE_REMOVE


class TestScene(Gtk.Box):
    """Real widgets that switch the pointer to the theme's cursors."""

    __gtype_name__ = "CursorsTestScene"

    size = GObject.Property(type=int, default=32)

    def __init__(
        self,
        theme: Theme,
        by_id: dict[str, Theme],
        read: Callable[[Path, int], list[Frame] | Exception],
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._theme = theme
        self._by_id = by_id
        self._read = read
        self._areas: list[_Area] = []

        scene = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        for side in ("top", "bottom", "start", "end"):
            getattr(scene, f"set_margin_{side}")(24)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.append(scene)
        self._add(card, "default", None)

        scene.append(self._text_row())
        scene.append(self._controls_row())
        scene.append(self._window_row())

        clamp = Adw.Clamp(
            maximum_size=800,
            child=card,
            margin_top=18,
            margin_bottom=18,
            margin_start=12,
            margin_end=12,
        )
        scroller = Gtk.ScrolledWindow(
            child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER
        )
        self.append(scroller)
        self.connect("notify::size", lambda *_: self._apply())
        self._apply()

    def _add(self, widget: Gtk.Widget, name: str, caption: Gtk.Label | None) -> _Area:
        area = _Area(widget, name, caption)
        self._areas.append(area)
        return area

    def _captioned(self, widget: Gtk.Widget, name: str, label_widget: bool = True) -> Gtk.Box:
        caption = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        caption.add_css_class("caption")
        caption.add_css_class("dim-label")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        box.append(widget)
        box.append(caption)
        self._add(widget, name, caption)
        if label_widget:
            caption.connect(
                "notify::label",
                lambda c, _p: widget.update_property(
                    [Gtk.AccessibleProperty.LABEL], [c.get_label()]
                ),
            )
        return box

    def _text_row(self) -> Gtk.Widget:
        text = Gtk.Label(
            label=_(
                "Hover over an item to try its cursor. Select this text to try the text cursor"
            ),
            wrap=True,
            selectable=True,
            focusable=False,
            xalign=0,
        )
        # A selectable label selects all of itself when it first takes focus.
        text.connect("map", lambda label: GLib.idle_add(label.select_region, 0, 0))
        return self._captioned(text, "text", False)

    def _controls_row(self) -> Gtk.Widget:
        link = Gtk.LinkButton(label=_("Example Link"), uri="https://example.org")
        link.connect("activate-link", lambda *_: True)
        disabled = Gtk.Button(label=_("Disabled"), sensitive=False)
        # Insensitive widgets get no pointer events, so the cursor goes on a wrapper.
        disabled_box = Gtk.Box(halign=Gtk.Align.CENTER)
        disabled_box.append(disabled)
        help_icon = Gtk.Image(icon_name="help-about-symbolic", pixel_size=32)
        if hasattr(Adw, "Spinner"):
            spinner: Gtk.Widget = Adw.Spinner(width_request=32, height_request=32)
        else:
            fallback = Gtk.Spinner(width_request=32, height_request=32)
            fallback.start()
            spinner = fallback
        cell_box = Gtk.Box(width_request=64, height_request=32)
        cell_box.add_css_class("card")
        cross = Gtk.Image(icon_name="find-location-symbolic", pixel_size=32)

        row = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
            max_children_per_line=6,
            row_spacing=18,
            column_spacing=18,
        )

        row.add_css_class("plain")
        for widget, name, label_widget in [
            (link, "pointer", False),
            (disabled_box, "not-allowed", False),
            (help_icon, "help", True),
            (spinner, "progress", True),
            (cell_box, "cell", True),
            (cross, "crosshair", True),
        ]:
            row.append(self._captioned(widget, name, label_widget))
        for child in _children(row):
            child.set_focusable(False)
        return row

    def _window_row(self) -> Gtk.Widget:
        grid = Gtk.Grid(hexpand=True)
        # Edges are compass directions, so they stay put in right-to-left languages.
        grid.set_direction(Gtk.TextDirection.LTR)
        grid.add_css_class("card")
        for r, names in enumerate(_RESIZE_GRID):
            for c, name in enumerate(names):
                if name is None:
                    inner = Gtk.Label(
                        label=_("Hover over the edges and corners"),
                        wrap=True,
                        justify=Gtk.Justification.CENTER,
                        hexpand=True,
                        vexpand=True,
                        height_request=120,
                    )
                    inner.add_css_class("dim-label")
                    grid.attach(inner, c, r, 1, 1)
                    continue
                edge = Gtk.Box(width_request=_BORDER, height_request=_BORDER)
                grid.attach(edge, c, r, 1, 1)
                self._add(edge, name, None)
        caption = Gtk.Label(label=_("Resize"))
        caption.add_css_class("caption")
        caption.add_css_class("dim-label")
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        frame.append(grid)
        frame.append(caption)

        handle = Gtk.Image(icon_name="list-drag-handle-symbolic", pixel_size=32)
        handle_box = self._captioned(handle, "grab")
        grab_area = self._areas[-1]
        grabbing = self._add(Gtk.Box(), "grabbing", None)
        press = Gtk.GestureClick()

        def pressed(*_args):
            grab_area.stop()
            handle.set_cursor(grabbing.cursor(0))

        def restore(*_args):
            if grab_area.hovered:
                grab_area.enter()

        press.connect("pressed", pressed)
        press.connect("released", restore)
        press.connect("cancel", restore)
        handle.add_controller(press)

        row = Gtk.Box(spacing=24)
        row.append(frame)
        row.append(handle_box)
        frame.set_hexpand(True)
        return row

    def show_frames(self, path: Path, frames: list[Frame]) -> None:
        for area in self._areas:
            if area.path == path:
                area.set_frames(frames, self.size)

    def release(self) -> None:
        """Drop the images; the page is gone but GTK may keep its widgets."""
        for area in self._areas:
            area.set_frames(None, self.size)
        self._areas = []

    def _apply(self) -> None:
        for area in self._areas:
            frames = None
            hit = resolve(self._theme, area.name, self._by_id)
            area.path = hit.path if hit is not None else None
            if hit is not None:
                read = self._read(hit.path, self.size)
                if not isinstance(read, Exception):
                    frames = read
            area.set_frames(frames, self.size)


def _children(widget: Gtk.Widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()
