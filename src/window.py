# SPDX-License-Identifier: GPL-3.0-or-later

import threading
from gettext import gettext as _

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from .themes import Theme, find_themes, resolve, search_dirs
from .xcursor import frames_for_size, read_frames, to_texture

SAMPLES = ["default", "pointer", "text", "progress", "grab"]
SAMPLE_SIZE = 32


class ThemeItem(GObject.Object):
    def __init__(self, theme: Theme):
        super().__init__()
        self.theme = theme
        self.samples: list[Gdk.Texture] | None = None


@Gtk.Template(resource_path="/io/github/eucaue/Cursors/window.ui")
class CursorsWindow(Adw.ApplicationWindow):
    __gtype_name__ = "CursorsWindow"

    nav_view: Adw.NavigationView = Gtk.Template.Child()
    themes_page: Adw.NavigationPage = Gtk.Template.Child()
    search_bar: Gtk.SearchBar = Gtk.Template.Child()
    search_entry: Gtk.SearchEntry = Gtk.Template.Child()
    stack: Gtk.Stack = Gtk.Template.Child()
    empty_page: Adw.StatusPage = Gtk.Template.Child()
    grid: Gtk.GridView = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.by_id: dict[str, Theme] = {}
        self._ready = False
        self._store = Gio.ListStore(item_type=ThemeItem)
        self._filter = Gtk.CustomFilter.new(self._matches)
        self._filtered = Gtk.FilterListModel(model=self._store, filter=self._filter)
        self._filtered.connect("items-changed", lambda *_: self._update_stack())

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_card)
        factory.connect("bind", self._bind_card)
        self.grid.set_factory(factory)
        self.grid.set_model(Gtk.NoSelection(model=self._filtered))
        self.grid.connect("activate", self._on_activate)

        self.search_bar.connect_entry(self.search_entry)
        self.search_bar.set_key_capture_widget(self)
        self.search_entry.connect("search-changed", lambda *_: self._filter.changed(
            Gtk.FilterChange.DIFFERENT))
        self.nav_view.connect("notify::visible-page", self._on_page_changed)

        search = Gio.SimpleAction.new("search", None)
        search.connect("activate", self._on_search_action)
        self.add_action(search)

        self.stack.set_visible_child_name("loading")
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        dirs = search_dirs()
        themes = find_themes(dirs)
        GLib.idle_add(self._loaded, dirs, themes)

    def _loaded(self, dirs, themes: list[Theme]) -> bool:
        self.by_id = {t.id: t for t in themes}
        self._ready = True
        self.empty_page.set_description(
            _("Cursor themes are read from:") + "\n" + "\n".join(str(d) for d in dirs)
        )
        self._store.splice(0, 0, [ThemeItem(t) for t in themes])
        self._update_stack()
        return GLib.SOURCE_REMOVE

    def _update_stack(self) -> None:
        if not self._ready:
            return
        if self._store.get_n_items() == 0:
            self.stack.set_visible_child_name("empty")
        elif self._filtered.get_n_items() == 0:
            self.stack.set_visible_child_name("no-results")
        else:
            self.stack.set_visible_child_name("grid")

    def _matches(self, item: ThemeItem) -> bool:
        query = self.search_entry.get_text().strip().casefold()
        return not query or query in item.theme.name.casefold() or query in item.theme.id.casefold()

    def _setup_card(self, _factory, list_item: Gtk.ListItem) -> None:
        samples = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, height_request=SAMPLE_SIZE)
        for _i in SAMPLES:
            samples.append(Gtk.Picture(can_shrink=False, visible=False))
        name = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=20)
        name.add_css_class("heading")
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("top", "bottom", "start", "end"):
            getattr(card, f"set_margin_{side}")(18)
        card.append(samples)
        card.append(name)
        frame = Gtk.Box(margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        frame.add_css_class("card")
        frame.append(card)
        card.set_hexpand(True)
        list_item.set_child(frame)

    def _bind_card(self, _factory, list_item: Gtk.ListItem) -> None:
        item: ThemeItem = list_item.get_item()
        card = list_item.get_child().get_first_child()
        samples, name = card.get_first_child(), card.get_last_child()
        name.set_label(item.theme.name)
        name.set_tooltip_text(item.theme.name)
        list_item.set_accessible_label(item.theme.name)
        if item.samples is None:
            item.samples = self._load_samples(item.theme)
        pictures = list(_children(samples))
        for i, picture in enumerate(pictures):
            texture = item.samples[i] if i < len(item.samples) else None
            picture.set_paintable(texture)
            picture.set_visible(texture is not None)

    def _load_samples(self, theme: Theme) -> list[Gdk.Texture]:
        textures = []
        for name in SAMPLES:
            hit = resolve(theme, name, self.by_id)
            if hit is None:
                continue
            try:
                frame = frames_for_size(read_frames(hit.path), SAMPLE_SIZE)[0]
            except (OSError, ValueError):
                continue
            textures.append(to_texture(frame))
        return textures

    def _on_activate(self, _grid, position: int) -> None:
        self.open_theme(self._filtered.get_item(position).theme)

    def open_theme(self, theme: Theme) -> None:
        from .theme_page import ThemePage

        self.nav_view.push(ThemePage(theme, self.by_id))

    def _on_page_changed(self, *_args) -> None:
        on_gallery = self.nav_view.get_visible_page() is self.themes_page
        self.search_bar.set_key_capture_widget(self if on_gallery else None)

    def _on_search_action(self, *_args) -> None:
        if self.nav_view.get_visible_page() is self.themes_page:
            self.search_bar.set_search_mode(not self.search_bar.get_search_mode())


def _children(widget: Gtk.Widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        child = child.get_next_sibling()
