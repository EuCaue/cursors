# SPDX-License-Identifier: GPL-3.0-or-later

import os
import threading
from collections.abc import Callable
from dataclasses import replace
from gettext import gettext as _
from pathlib import Path

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk

from . import cursor_cell
from .apply_theme import load_settings, run_apply, save_settings
from .cursor_cell import CursorCell
from .names import LABELS, OTHERS_TITLE, SECTIONS
from .scalable import (
    AVAILABLE,
    Format,
    Shape,
    Status,
    ThemeSvgs,
    draw_all,
    shape_names,
    size_hint,
    subtitle,
    theme_status,
)
from .themes import Theme, default_size, others, resolve, theme_sizes
from .xcursor import Frame, closest_size, read_frames, read_sizes

MIN_SIZE = 8
MAX_SIZE = 256


_THEME_PAGE_UI = (
    "theme-page.ui"
    if hasattr(Adw, "MultiLayoutView") and hasattr(Adw, "InlineViewSwitcher")
    else "theme-page-legacy.ui"
)


class _NativeSizes(Gtk.Box):
    """Linked toggle buttons replacing Adw.ToggleGroup on libadwaita < 1.7."""

    def __init__(self, sizes: list[int], on_active: Callable[[str], None]):
        super().__init__(
            spacing=0,
            halign=Gtk.Align.CENTER,
            visible=bool(sizes),
            accessible_role=Gtk.AccessibleRole.RADIO_GROUP,
        )
        self.add_css_class("linked")
        self._on_active = on_active
        self._names = [str(size) for size in sizes]
        self._buttons: dict[str, Gtk.ToggleButton] = {}
        self._active: str | None = None
        self._updating = False
        for size in sizes:
            name = str(size)
            button = Gtk.ToggleButton(
                label=name,
                tooltip_text=_("{size} px").format(size=size),
                accessible_role=Gtk.AccessibleRole.RADIO,
            )
            button.connect("toggled", self._on_toggled, name)
            key = Gtk.EventControllerKey()
            key.connect("key-pressed", self._on_key)
            button.add_controller(key)
            self.append(button)
            self._buttons[name] = button
        self._sync_focusable()
        self._sync_states()

    def get_active_name(self) -> str | None:
        return self._active

    def set_active_name(self, name: str | None) -> None:
        if name == self._active:
            return
        self._active = name
        self._updating = True
        for key, button in self._buttons.items():
            button.set_active(key == name)
        self._updating = False
        self._sync_focusable()
        self._sync_states()

    def _sync_focusable(self) -> None:
        target = self._active if self._active in self._buttons else next(iter(self._buttons), None)
        for key, button in self._buttons.items():
            button.set_focusable(key == target)

    def _sync_states(self) -> None:
        for key, button in self._buttons.items():
            button.update_state([Gtk.AccessibleState.CHECKED], [int(key == self._active)])

    def _on_toggled(self, button: Gtk.ToggleButton, name: str) -> None:
        if self._updating:
            return
        if button.get_active():
            self._active = name
            self._updating = True
            for key, other in self._buttons.items():
                if key != name:
                    other.set_active(False)
            self._updating = False
            self._sync_focusable()
            self._sync_states()
            if button.get_mapped():
                button.grab_focus()
            self._on_active(name)
        elif self._active == name:
            self._updating = True
            button.set_active(True)
            self._updating = False

    def _on_key(self, _controller, keyval: int, _keycode: int, state) -> bool:
        if not self._names or state & (
            Gdk.ModifierType.ALT_MASK
            | Gdk.ModifierType.CONTROL_MASK
            | Gdk.ModifierType.SUPER_MASK
            | Gdk.ModifierType.META_MASK
        ):
            return False
        if self._active in self._buttons:
            index = self._names.index(self._active)
        else:
            index = 0
        rtl = self.get_direction() == Gtk.TextDirection.RTL
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
            forward = (keyval == Gdk.KEY_Right) != rtl
            index = (index + (1 if forward else -1)) % len(self._names)
        elif keyval == Gdk.KEY_Home:
            index = 0
        elif keyval == Gdk.KEY_End:
            index = len(self._names) - 1
        else:
            return False
        name = self._names[index]
        self.set_active_name(name)
        self._buttons[name].grab_focus()
        self._on_active(name)
        return True


@Gtk.Template(resource_path=f"/io/github/eucaue/cursors/{_THEME_PAGE_UI}")
class ThemePage(Adw.NavigationPage):
    __gtype_name__ = "ThemePage"

    size = GObject.Property(type=int, default=32)

    view_stack: Adw.ViewStack = Gtk.Template.Child()
    favorite_button: Gtk.ToggleButton = Gtk.Template.Child()
    size_button: Gtk.MenuButton = Gtk.Template.Child()
    size_box: Gtk.Box = Gtk.Template.Child()
    sections_box: Gtk.Box = Gtk.Template.Child()
    page_title: Adw.WindowTitle = Gtk.Template.Child()
    test_bin: Adw.Bin = Gtk.Template.Child()

    def __init__(
        self,
        theme: Theme,
        by_id: dict[str, Theme],
        *,
        is_favorite: bool = False,
        on_favorite_changed: Callable[[str, bool], None] | None = None,
    ):
        super().__init__(title=theme.name)
        self.theme = theme
        self.by_id = by_id
        self._on_favorite_changed = on_favorite_changed
        self._updating_favorite = False
        self._applying = False
        self.page_title.set_title(theme.name)
        # Frames of one nominal size per file; other sizes are dropped when the size changes.
        self._frames: dict[tuple[Path, int], list[Frame] | Exception] = {}
        self._native: dict[Path, list[int] | Exception] = {}
        self._shapes: dict[Path, Shape] = {}
        # The last frames drawn from SVGs; shown scaled until the ones for a new size arrive.
        self._vector: dict[Path, list[Frame]] = {}
        self._draw_token = 0
        # (cell, path, note); path None means missing
        self._cells: list[tuple[CursorCell, Path | None, str | None]] = []

        settings = load_settings()
        cursor_cell.animate = settings.animate
        self._sizes = [s for s in theme_sizes(theme, by_id) if s >= MIN_SIZE]
        self._build_size_picker(settings.default_size)
        self._apply_action = Gio.SimpleAction.new("apply", None)
        self._apply_action.connect("activate", self._on_apply_clicked)
        self.favorite_button.set_active(is_favorite)
        self.favorite_button.connect("toggled", self._on_favorite_toggled)
        self._update_favorite_button()
        copy_name = Gio.SimpleAction.new("copy-name", None)
        copy_name.connect("activate", lambda *_args: self._copy_name())
        self._show_hotspot = settings.show_hotspot
        self._hotspot_action = Gio.SimpleAction.new_stateful(
            "hotspot", None, GLib.Variant.new_boolean(settings.show_hotspot)
        )
        self._hotspot_action.connect("change-state", self._on_hotspot_changed)
        actions = Gio.SimpleActionGroup()
        actions.add_action(self._apply_action)
        actions.add_action(copy_name)
        actions.add_action(self._hotspot_action)
        self.insert_action_group("theme", actions)

        for title, names in SECTIONS:
            box = self._add_section(_(title))
            for name in names:
                hit = resolve(theme, name, by_id)
                note = None
                if hit is not None and hit.theme.id != theme.id:
                    note = _("From {theme}").format(theme=hit.theme.name)
                self._add_cell(box, _(LABELS[name]), name, hit.path if hit else None, note)
        extra = others(theme, by_id)
        if extra:
            box = self._add_section(_(OTHERS_TITLE))
            for path in extra:
                self._add_cell(box, path.name, path.name, path, None)

        self._apply_size()
        self.connect("notify::size", lambda *_: self._apply_size())
        self.connect("unmap", self._cancel_pending)
        self.connect("unmap", self._cancel_drawing)
        self.connect("map", self._redraw)
        self.connect("hidden", self._release)
        self.connect("notify::scale-factor", self._redraw)

        from .test_scene import TestScene

        self._scene = TestScene(theme, by_id, self._read)
        self.bind_property("size", self._scene, "size", GObject.BindingFlags.SYNC_CREATE)
        self.test_bin.set_child(self._scene)
        if AVAILABLE:
            names = {
                path: cell.cursor_name for cell, path, _note in self._cells if path is not None
            }
            threading.Thread(target=self._load_shapes, args=(names,), daemon=True).start()

    def _on_hotspot_changed(self, action: Gio.SimpleAction, state: GLib.Variant) -> None:
        action.set_state(state)
        self._show_hotspot = state.get_boolean()
        for cell, _path, _note in self._cells:
            cell.set_hotspot(self._show_hotspot)
        try:
            save_settings(replace(load_settings(), show_hotspot=self._show_hotspot))
        except OSError:
            self._show_toast(_("Could not save settings"))

    def reload_preferences(self) -> None:
        settings = load_settings()
        cursor_cell.animate = settings.animate
        self._show_hotspot = settings.show_hotspot
        self._hotspot_action.set_state(GLib.Variant.new_boolean(settings.show_hotspot))
        for cell, _path, _note in self._cells:
            cell.set_hotspot(settings.show_hotspot)
        self._apply_size()  # restarts or stops the animations

    def _load_shapes(self, names: dict[Path, str]) -> None:
        themes: dict[Path, ThemeSvgs] = {}
        shapes: dict[Path, Shape] = {}
        for path, name in names.items():
            svgs = themes.setdefault(path.parent.parent, ThemeSvgs(path.parent.parent))
            for fmt in Format:
                shape = svgs.shape(fmt, shape_names(path, name))
                if shape is not None:
                    shapes[path] = shape
                    break
        folder = self.theme.cursors_dir.parent
        status = theme_status(self.theme, self.by_id, themes.get(folder, ThemeSvgs(folder)))
        GLib.idle_add(self._shapes_loaded, shapes, status)

    def _shapes_loaded(self, shapes: dict[Path, Shape], status: dict[Format, Status]) -> bool:
        if not self._cells:  # released
            return GLib.SOURCE_REMOVE
        # Long animations take a second or more to draw, so they go last.
        self._shapes = dict(sorted(shapes.items(), key=lambda item: len(item[1])))
        self.page_title.set_subtitle(subtitle(status))
        self._update_hint(status)
        self._redraw()
        return GLib.SOURCE_REMOVE

    def _update_hint(self, status: dict[Format, Status]) -> None:
        home_icons = self.theme.cursors_dir.parent.parent == Path.home() / ".icons"
        text = size_hint(status, max(self._sizes, default=None), home_icons)
        self._hint.set_label(text)
        self._hint.set_visible(bool(text))

    def _cancel_drawing(self, *_args) -> None:
        self._draw_token += 1

    def _redraw(self, *_args) -> None:
        self._cancel_drawing()
        if self._shapes and self.get_mapped():
            threading.Thread(
                target=self._draw_worker,
                args=(self._draw_token, self.size, self.get_scale_factor()),
                daemon=True,
            ).start()

    def _draw_worker(self, token: int, size: int, scale: int) -> None:
        shapes = list(self._shapes.items())
        for path, frames in draw_all(shapes, size, scale, lambda: self._draw_token == token):
            GLib.idle_add(self._drawn, token, path, frames)

    def _drawn(self, token: int, path: Path, frames: list[Frame]) -> bool:
        if token == self._draw_token:
            self._vector[path] = frames
            for cell, cell_path, note in self._cells:
                if cell_path == path:
                    cell.set_frames(frames, self.size, note)
            self._scene.show_frames(path, frames)
        return GLib.SOURCE_REMOVE

    def _release(self, *_args) -> None:
        """Drop the images; the page is gone but GTK may keep its widgets."""
        self._cancel_drawing()
        self._cancel_pending()
        for cell, _path, _note in self._cells:
            cell.set_missing()
        self._cells = []
        self._scene.release()
        for images in (self._frames, self._shapes, self._vector):
            images.clear()

    def _on_apply_clicked(self, *_args) -> None:
        if self._applying:
            return
        self._applying = True
        if self._apply_action is not None:
            self._apply_action.set_enabled(False)
        settings = load_settings()
        theme_id = self.theme.id
        size = self.size
        # The page may be popped before the command ends; the window still reports the result.
        window = self.get_root()
        threading.Thread(
            target=self._apply_worker, args=(window, settings, theme_id, size), daemon=True
        ).start()

    def _apply_worker(self, window, settings, theme_id: str, size: int) -> None:
        try:
            result = run_apply(
                settings,
                theme_id,
                size,
                desktop=os.environ.get("XDG_CURRENT_DESKTOP", ""),
            )
        except Exception as e:
            GLib.idle_add(self._apply_finished, window, theme_id, size, False, str(e))
            return
        ok = result.returncode == 0
        message = ""
        if not ok:
            output = result.stderr or result.stdout or ""
            message = next(
                (line.strip() for line in output.splitlines() if line.strip()),
                _("Exit code {code}").format(code=result.returncode),
            )
        GLib.idle_add(self._apply_finished, window, theme_id, size, ok, message)

    def _apply_finished(self, window, theme_id: str, size: int, ok: bool, message: str) -> bool:
        self._applying = False
        if self._apply_action is not None:
            self._apply_action.set_enabled(True)
        if window is not None:
            if ok:
                window.show_toast(_("Theme applied"))
                window.set_applied_theme(theme_id, size)
            else:
                window.show_toast(_("Could not apply theme: {error}").format(error=message))
        return GLib.SOURCE_REMOVE

    def _show_toast(self, message: str) -> None:
        root = self.get_root()
        if root is None:
            return
        show_toast = getattr(root, "show_toast", None)
        if callable(show_toast):
            show_toast(message)

    def _on_favorite_toggled(self, *_args) -> None:
        if self._updating_favorite:
            return
        self._update_favorite_button()
        if self._on_favorite_changed is not None:
            self._on_favorite_changed(self.theme.id, self.favorite_button.get_active())

    def _update_favorite_button(self) -> None:
        active = self.favorite_button.get_active()
        icon = "starred-symbolic" if active else "non-starred-symbolic"
        label = _("Remove from Favorites") if active else _("Add to Favorites")
        self.favorite_button.set_icon_name(icon)
        self.favorite_button.set_tooltip_text(label)
        self.favorite_button.update_property([Gtk.AccessibleProperty.LABEL], [label])

    def _copy_name(self) -> None:
        self.get_clipboard().set(self.theme.name)
        self._show_toast(_("Theme name copied"))

    def set_size(self, size: int) -> None:
        self._adjustment.set_value(size)
        if self._pending:
            GLib.source_remove(self._pending)
            self._commit_size()

    def _build_size_picker(self, preferred: int) -> None:
        if preferred:
            self.size = preferred
        elif self._sizes:
            self.size = default_size(self._sizes)
        self._adjustment = Gtk.Adjustment(
            value=self.size,
            lower=MIN_SIZE,
            upper=max(MAX_SIZE, *self._sizes, 0),
            step_increment=1,
            page_increment=8,
        )
        scale = Gtk.Scale(
            adjustment=self._adjustment, digits=0, draw_value=False, width_request=280
        )
        for native in self._sizes:
            scale.add_mark(native, Gtk.PositionType.BOTTOM, None)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [_("Cursor size")])
        spin = Gtk.SpinButton(adjustment=self._adjustment, numeric=True, halign=Gtk.Align.CENTER)
        spin.update_property([Gtk.AccessibleProperty.LABEL], [_("Cursor size")])
        self._hint = Gtk.Label(
            wrap=True,
            max_width_chars=34,
            xalign=0,
        )
        self._hint.add_css_class("caption")
        self._hint.add_css_class("dim-label")
        if hasattr(Adw, "ToggleGroup"):
            natives = Adw.ToggleGroup(halign=Gtk.Align.CENTER, visible=bool(self._sizes))
            natives.update_property([Gtk.AccessibleProperty.LABEL], [_("Theme sizes")])
            for native in self._sizes:
                natives.add(
                    Adw.Toggle(
                        name=str(native),
                        label=str(native),
                        tooltip=_("{size} px").format(size=native),
                    )
                )
            natives.connect("notify::active-name", self._on_native)
        else:
            natives = _NativeSizes(self._sizes, self._on_native_name)
            natives.update_property([Gtk.AccessibleProperty.LABEL], [_("Theme sizes")])
        self._natives = natives
        self._update_hint({})
        for widget in (scale, spin, natives, self._hint):
            self.size_box.append(widget)
        self._pending = 0
        self._adjustment.connect("value-changed", self._on_size_changed)
        self._update_size_label()

    def _cancel_pending(self, *_args) -> None:
        if self._pending:
            GLib.source_remove(self._pending)
            self._pending = 0

    def _on_size_changed(self, adjustment: Gtk.Adjustment) -> None:
        self._update_size_label()
        self._cancel_pending()
        # Reloading every cell on each slider step makes dragging stutter.
        self._pending = GLib.timeout_add(120, self._commit_size)

    def _commit_size(self) -> bool:
        self._pending = 0
        self.size = self._current_size()
        return GLib.SOURCE_REMOVE

    def _current_size(self) -> int:
        return int(round(self._adjustment.get_value()))

    def _update_size_label(self) -> None:
        size = self._current_size()
        label = _("{size} px").format(size=size)
        self.size_button.set_label(label)
        self.size_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Cursor size, {size}").format(size=label)]
        )
        name = str(size) if size in self._sizes else None
        if self._natives.get_active_name() != name:
            self._natives.set_active_name(name)

    def _on_native(self, group, _pspec) -> None:
        self._on_native_name(group.get_active_name())

    def _on_native_name(self, name: str | None) -> None:
        if name is not None:
            self._adjustment.set_value(int(name))

    def _add_section(self, title: str) -> Gtk.FlowBox:
        label = Gtk.Label(label=title, xalign=0, margin_top=12)
        label.add_css_class("heading")
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
            max_children_per_line=12,
            row_spacing=6,
            column_spacing=6,
        )
        flow.add_css_class("plain")
        flow.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self.sections_box.append(label)
        self.sections_box.append(flow)
        return flow

    def _add_cell(self, box: Gtk.FlowBox, label: str, tooltip: str, path, note) -> None:
        cell = CursorCell(label, tooltip)
        cell.set_hotspot(self._show_hotspot)
        box.append(cell)
        self._cells.append((cell, path, note))

    def _read(self, path: Path, size: int) -> list[Frame] | Exception:
        if path in self._vector:
            return self._vector[path]
        if path not in self._native:
            try:
                self._native[path] = read_sizes(path)
            except (OSError, ValueError) as e:
                self._native[path] = e
        native = self._native[path]
        if isinstance(native, Exception):
            return native
        key = (path, closest_size(native, size))
        if key not in self._frames:
            try:
                self._frames[key] = read_frames(path, size)
            except (OSError, ValueError) as e:
                self._frames[key] = e
        return self._frames[key]

    def _apply_size(self) -> None:
        self._frames = {
            (path, nominal): frames
            for (path, nominal), frames in self._frames.items()
            if nominal == closest_size(self._native[path], self.size)
        }
        for cell, path, note in self._cells:
            if path is None:
                cell.set_missing()
                continue
            frames = self._read(path, self.size)
            if isinstance(frames, Exception):
                cell.set_unreadable(frames)
            else:
                cell.set_frames(frames, self.size, note)
        self._redraw()
