# SPDX-License-Identifier: GPL-3.0-or-later

import os
import threading
from collections.abc import Callable
from gettext import gettext as _
from pathlib import Path

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from .apply_theme import load_settings, run_apply
from .cursor_cell import CursorCell
from .names import LABELS, OTHERS_TITLE, SECTIONS
from .themes import Theme, default_size, others, resolve, theme_sizes
from .xcursor import Frame, closest_size, read_frames, read_sizes

MIN_SIZE = 8
MAX_SIZE = 256


@Gtk.Template(resource_path="/io/github/eucaue/cursors/theme-page.ui")
class ThemePage(Adw.NavigationPage):
    __gtype_name__ = "ThemePage"

    size = GObject.Property(type=int, default=32)

    view_stack: Adw.ViewStack = Gtk.Template.Child()
    favorite_button: Gtk.ToggleButton = Gtk.Template.Child()
    size_button: Gtk.MenuButton = Gtk.Template.Child()
    theme_menu_button: Gtk.MenuButton = Gtk.Template.Child()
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
        # (cell, path, note); path None means missing
        self._cells: list[tuple[CursorCell, Path | None, str | None]] = []

        self._sizes = [s for s in theme_sizes(theme, by_id) if s >= MIN_SIZE]
        self._build_size_picker()
        self._apply_action = Gio.SimpleAction.new("apply", None)
        self._apply_action.connect("activate", self._on_apply_clicked)
        self.favorite_button.set_active(is_favorite)
        self.favorite_button.connect("toggled", self._on_favorite_toggled)
        self._update_favorite_button()
        copy_name = Gio.SimpleAction.new("copy-name", None)
        copy_name.connect("activate", lambda *_args: self._copy_name())
        copy_id = Gio.SimpleAction.new("copy-id", None)
        copy_id.connect("activate", lambda *_args: self._copy_id())
        actions = Gio.SimpleActionGroup()
        actions.add_action(self._apply_action)
        actions.add_action(copy_name)
        actions.add_action(copy_id)
        self.insert_action_group("theme", actions)
        menu = Gio.Menu()
        menu.append(_("Apply Cursor Theme"), "theme.apply")
        menu.append(_("Copy Theme Name"), "theme.copy-name")
        menu.append(_("Copy Theme ID"), "theme.copy-id")
        self.theme_menu_button.set_menu_model(menu)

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

        from .test_scene import TestScene

        scene = TestScene(theme, by_id, self._read)
        self.bind_property("size", scene, "size", GObject.BindingFlags.SYNC_CREATE)
        self.test_bin.set_child(scene)

    def _on_apply_clicked(self, *_args) -> None:
        if self._applying:
            return
        self._applying = True
        if self._apply_action is not None:
            self._apply_action.set_enabled(False)
        settings = load_settings()
        theme_id = self.theme.id
        size = self.size
        threading.Thread(
            target=self._apply_worker, args=(settings, theme_id, size), daemon=True
        ).start()

    def _apply_worker(self, settings, theme_id: str, size: int) -> None:
        try:
            result = run_apply(
                settings,
                theme_id,
                size,
                desktop=os.environ.get("XDG_CURRENT_DESKTOP", ""),
            )
        except Exception as e:
            GLib.idle_add(self._apply_finished, False, str(e))
            return
        ok = result.returncode == 0
        message = ""
        if not ok:
            output = result.stderr or result.stdout or ""
            message = next(
                (line.strip() for line in output.splitlines() if line.strip()),
                _("Exit code {code}").format(code=result.returncode),
            )
        GLib.idle_add(self._apply_finished, ok, message)

    def _apply_finished(self, ok: bool, message: str) -> bool:
        self._applying = False
        if self._apply_action is not None:
            self._apply_action.set_enabled(True)
        root = self.get_root()
        if root is not None:
            if ok:
                self._show_toast(_("Theme applied"))
            else:
                self._show_toast(_("Could not apply theme: {error}").format(error=message))
            if ok:
                refresh_current = getattr(root, "refresh_current_theme", None)
                if callable(refresh_current):
                    refresh_current()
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

    def _copy_id(self) -> None:
        self.get_clipboard().set(self.theme.id)
        self._show_toast(_("Theme ID copied"))

    def set_size(self, size: int) -> None:
        self._adjustment.set_value(size)
        if self._pending:
            GLib.source_remove(self._pending)
            self._commit_size()

    def _build_size_picker(self) -> None:
        if self._sizes:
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
        hint = Gtk.Label(
            label=_("Theme sizes; other sizes are scaled"),
            wrap=True,
            max_width_chars=34,
            xalign=0,
        )
        hint.add_css_class("caption")
        hint.add_css_class("dim-label")
        natives = Adw.ToggleGroup(halign=Gtk.Align.CENTER, visible=bool(self._sizes))
        natives.update_property([Gtk.AccessibleProperty.LABEL], [_("Theme sizes")])
        for native in self._sizes:
            natives.add(
                Adw.Toggle(
                    name=str(native), label=str(native), tooltip=_("{size} px").format(size=native)
                )
            )
        self._natives = natives
        natives.connect("notify::active-name", self._on_native)
        hint.set_visible(bool(self._sizes))
        for widget in (scale, spin, natives, hint):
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

    def _on_native(self, group: Adw.ToggleGroup, _pspec) -> None:
        name = group.get_active_name()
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
        box.append(cell)
        self._cells.append((cell, path, note))

    def _read(self, path: Path, size: int) -> list[Frame] | Exception:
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
