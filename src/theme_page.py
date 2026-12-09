# SPDX-License-Identifier: GPL-3.0-or-later

from gettext import gettext as _
from pathlib import Path

from gi.repository import Adw, GObject, Gtk

from .cursor_cell import CursorCell
from .names import LABELS, OTHERS_TITLE, SECTIONS
from .themes import Theme, default_size, others, resolve, theme_sizes
from .xcursor import Frame, read_frames


@Gtk.Template(resource_path="/io/github/eucaue/Cursors/theme-page.ui")
class ThemePage(Adw.NavigationPage):
    __gtype_name__ = "ThemePage"

    size = GObject.Property(type=int, default=32)

    view_stack: Adw.ViewStack = Gtk.Template.Child()
    size_dropdown: Gtk.DropDown = Gtk.Template.Child()
    sections_box: Gtk.Box = Gtk.Template.Child()
    narrow_title: Adw.WindowTitle = Gtk.Template.Child()
    test_bin: Adw.Bin = Gtk.Template.Child()

    def __init__(self, theme: Theme, by_id: dict[str, Theme]):
        super().__init__(title=theme.name)
        self.theme = theme
        self.by_id = by_id
        self.narrow_title.set_title(theme.name)
        self._frames: dict[Path, list[Frame] | Exception] = {}
        # (cell, path, note); path None means missing
        self._cells: list[tuple[CursorCell, Path | None, str | None]] = []

        self._sizes = theme_sizes(theme, by_id)
        if self._sizes:
            self.size = default_size(self._sizes)
            self.size_dropdown.set_model(
                Gtk.StringList.new([_("{size} px").format(size=s) for s in self._sizes])
            )
            self.size_dropdown.set_selected(self._sizes.index(self.size))
            self.size_dropdown.connect("notify::selected", self._on_size_selected)
        else:
            self.size_dropdown.set_sensitive(False)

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

        from .test_scene import TestScene

        scene = TestScene(theme, by_id, self._read)
        self.bind_property("size", scene, "size", GObject.BindingFlags.SYNC_CREATE)
        self.test_bin.set_child(scene)

    def set_size(self, size: int) -> None:
        if size in self._sizes:
            self.size_dropdown.set_selected(self._sizes.index(size))

    def _on_size_selected(self, dropdown: Gtk.DropDown, _pspec) -> None:
        self.size = self._sizes[dropdown.get_selected()]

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
        flow.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self.sections_box.append(label)
        self.sections_box.append(flow)
        return flow

    def _add_cell(self, box: Gtk.FlowBox, label: str, tooltip: str, path, note) -> None:
        cell = CursorCell(label, tooltip)
        box.append(cell)
        self._cells.append((cell, path, note))

    def _read(self, path: Path) -> list[Frame] | Exception:
        if path not in self._frames:
            try:
                self._frames[path] = read_frames(path)
            except (OSError, ValueError) as e:
                self._frames[path] = e
        return self._frames[path]

    def _apply_size(self) -> None:
        for cell, path, note in self._cells:
            if path is None:
                cell.set_missing()
                continue
            frames = self._read(path)
            if isinstance(frames, Exception):
                cell.set_unreadable(frames)
            else:
                cell.set_frames(frames, self.size, note)
