# SPDX-License-Identifier: GPL-3.0-or-later

import os
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from .current_theme import CurrentCursor, detect_current_theme, detect_gtk_cursor
from .favorites import load_favorites, save_favorites
from .themes import (
    Theme,
    compile_query,
    find_theme,
    find_themes,
    home_icons_hidden,
    matches_query,
    sample_frames,
    search_dirs,
)
from .xcursor import to_texture

SAMPLES = ["default", "pointer", "text", "progress", "grab"]
SAMPLE_SIZE = 32


class ThemeItem(GObject.Object):
    def __init__(self, theme: Theme):
        super().__init__()
        self.theme = theme
        self.bound = False  # read by loader threads to skip cards scrolled away


@Gtk.Template(resource_path="/io/github/eucaue/cursors/window.ui")
class CursorsWindow(Adw.ApplicationWindow):
    __gtype_name__ = "CursorsWindow"

    nav_view: Adw.NavigationView = Gtk.Template.Child()
    themes_page: Adw.NavigationPage = Gtk.Template.Child()
    search_bar: Gtk.SearchBar = Gtk.Template.Child()
    search_entry: Gtk.SearchEntry = Gtk.Template.Child()
    stack: Gtk.Stack = Gtk.Template.Child()
    empty_page: Adw.StatusPage = Gtk.Template.Child()
    no_results_page: Adw.StatusPage = Gtk.Template.Child()
    disable_favorites_button: Gtk.Button = Gtk.Template.Child()
    grid: Gtk.GridView = Gtk.Template.Child()
    count_label: Gtk.Label = Gtk.Template.Child()
    current_button: Gtk.Button = Gtk.Template.Child()
    favorites_button: Gtk.ToggleButton = Gtk.Template.Child()
    current_label: Gtk.Label = Gtk.Template.Child()
    toast_overlay: Adw.ToastOverlay = Gtk.Template.Child()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.by_id: dict[str, Theme] = {}
        self._cards: dict[str, ThemeCard] = {}
        self._ready = False
        self._closing = False
        self._query = compile_query("")
        self._current: CurrentCursor | None = None
        self._current_theme: Theme | None = None
        self._favorites = load_favorites()
        self._favorites_only = False
        self._pool = ThreadPoolExecutor(max_workers=2)
        self._store = Gio.ListStore(item_type=ThemeItem)
        self._filter = Gtk.CustomFilter.new(self._matches)
        self._filtered = Gtk.FilterListModel(model=self._store, filter=self._filter)
        self._filtered.connect("items-changed", lambda *_: self._update_stack())
        self._selection = Gtk.SingleSelection(
            model=self._filtered, autoselect=False, can_unselect=True
        )

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_card)
        factory.connect("bind", self._bind_card)
        factory.connect("unbind", self._unbind_card)
        self.grid.set_factory(factory)
        self.grid.set_model(self._selection)
        self.grid.connect("activate", self._on_activate)

        self.search_bar.connect_entry(self.search_entry)
        self.search_bar.set_key_capture_widget(self)
        self.search_bar.connect("notify::search-mode-enabled", self._on_search_mode_changed)
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.current_button.connect("clicked", self._on_current_clicked)
        self.favorites_button.connect("toggled", self._on_favorites_toggled)
        self.disable_favorites_button.connect("clicked", self._on_disable_favorites)
        self.nav_view.connect("notify::visible-page", self._on_page_changed)
        self.connect("close-request", self._on_close_request)

        search = Gio.SimpleAction.new("search", None)
        search.connect("activate", self._on_search_action)
        self.add_action(search)

        self.stack.set_visible_child_name("loading")
        threading.Thread(target=self._load, daemon=True).start()

    def _on_close_request(self, *_args) -> bool:
        self._closing = True
        self._pool.shutdown(wait=False, cancel_futures=True)
        return False

    def _load(self) -> None:
        try:
            dirs = search_dirs()
            themes = find_themes(dirs)
        except Exception as e:
            print(f"cursors: {e}", file=sys.stderr)
            GLib.idle_add(self._failed, e)
            return
        try:
            current = detect_current_theme(include_gtk=False)
        except Exception:
            current = None
        GLib.idle_add(self._loaded, dirs, themes, current)

    def _failed(self, error: Exception) -> bool:
        if self._closing:
            return GLib.SOURCE_REMOVE
        self._ready = True
        self.empty_page.set_description(_("Could not load cursor themes"))
        self.stack.set_visible_child_name("empty")
        return GLib.SOURCE_REMOVE

    def _loaded(self, dirs, themes: list[Theme], current: CurrentCursor | None) -> bool:
        if self._closing:
            return GLib.SOURCE_REMOVE
        self.by_id = {t.id: t for t in themes}
        self._ready = True
        self.empty_page.set_description(
            "\n".join([_("Install cursor themes in one of these folders:"), *map(str, dirs)])
            + (
                "\n\n" + _("Themes in ~/.icons need permission. See Preferences")
                if home_icons_hidden()
                else ""
            )
        )
        self._store.splice(0, 0, [ThemeItem(t) for t in themes])
        if current is None and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            try:
                current = detect_gtk_cursor()
            except Exception:
                current = None
        self._current = current
        self._current_theme = (
            find_theme(themes, current.theme) if current is not None and current.theme else None
        )
        self._update_current_button()
        self._update_stack()
        return GLib.SOURCE_REMOVE

    def refresh_current_theme(self) -> None:
        try:
            current = detect_current_theme()
        except Exception:
            current = None
        self._current = current
        self._current_theme = (
            find_theme(list(self.by_id.values()), current.theme)
            if current is not None and current.theme
            else None
        )
        self._update_current_button()

    def _update_stack(self) -> None:
        if not self._ready:
            return
        total = self._store.get_n_items()
        shown = self._filtered.get_n_items()
        if shown == total:
            label = ngettext("{count} cursor theme", "{count} cursor themes", total).format(
                count=total
            )
        else:
            label = ngettext(
                "{shown} of {total} cursor theme", "{shown} of {total} cursor themes", total
            ).format(shown=shown, total=total)
        self.count_label.set_label(label)
        if total == 0:
            self.stack.set_visible_child_name("empty")
        elif shown == 0:
            self.disable_favorites_button.set_visible(self._favorites_only)
            if self._favorites_only and not self.search_entry.get_text().strip():
                title = _("No Favorites")
                description = _("Turn off Favorites to add themes")
                icon = "non-starred-symbolic"
            elif self._favorites_only:
                title = _("No Results")
                description = _("Try a different search or turn off Favorites")
                icon = "edit-find-symbolic"
            else:
                title = _("No Results")
                description = _("Try a different search")
                icon = "edit-find-symbolic"
            self.no_results_page.set_title(title)
            self.no_results_page.set_description(description)
            self.no_results_page.set_property("icon-name", icon)
            self.stack.set_visible_child_name("no-results")
        else:
            self.stack.set_visible_child_name("grid")

    def _matches(self, item: GObject.Object) -> bool:
        assert isinstance(item, ThemeItem)
        return matches_query(self._query, item.theme) and (
            not self._favorites_only or item.theme.id in self._favorites
        )

    def _on_search_changed(self, *_args) -> None:
        self._query = compile_query(self.search_entry.get_text())
        self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_stack()

    def _on_favorites_toggled(self, button: Gtk.ToggleButton) -> None:
        self._favorites_only = button.get_active()
        self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_stack()

    def _on_disable_favorites(self, *_args) -> None:
        self.favorites_button.set_active(False)

    def _set_favorite(self, theme_id: str, favorite: bool) -> None:
        if favorite:
            self._favorites.add(theme_id)
        else:
            self._favorites.discard(theme_id)
        try:
            save_favorites(self._favorites)
        except OSError:
            self.show_toast(_("Could not save favorites"))
        theme = self.by_id.get(theme_id)
        card = self._cards.get(theme_id)
        if theme is not None and card is not None:
            card.set_theme(theme, favorite)
        if self._favorites_only:
            self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_stack()

    def show_toast(self, message: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast.new(message))

    def _update_current_button(self) -> None:
        current = self._current
        if current is not None and current.theme:
            if current.size:
                label = _("{theme} · {size} px").format(theme=current.theme, size=current.size)
                tooltip = _("Current Cursor Theme: {theme}, {size} px").format(
                    theme=current.theme, size=current.size
                )
            else:
                label = current.theme
                tooltip = _("Current Cursor Theme: {theme}").format(theme=current.theme)
        else:
            label = _("Unknown")
            tooltip = _("Current cursor theme not detected")
        self.current_label.set_label(label)
        self.current_button.set_tooltip_text(tooltip)
        self.current_button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        self.current_button.set_sensitive(True)

    def _current_position(self, theme: Theme) -> int:
        for index in range(self._filtered.get_n_items()):
            item = self._filtered.get_item(index)
            if isinstance(item, ThemeItem) and item.theme.id == theme.id:
                return index
        return -1

    def _on_current_clicked(self, *_args) -> None:
        current = self._current
        if current is None or not current.theme:
            self.show_toast(_("Current cursor theme not detected"))
            return
        if self._current_theme is None:
            self.show_toast(
                _('Current theme "{theme}" is not installed').format(theme=current.theme)
            )
            return
        if self.favorites_button.get_active():
            self.favorites_button.set_active(False)
        if self.search_entry.get_text():
            self.search_entry.set_text("")
            self._query = compile_query("")
            self._filter.changed(Gtk.FilterChange.DIFFERENT)
        if self.nav_view.get_visible_page() is not self.themes_page:
            self.nav_view.pop_to_tag("themes")
        pos = self._current_position(self._current_theme)
        if pos < 0:
            self.show_toast(_("Current theme not found in the gallery"))
            return
        self._selection.set_selected(pos)
        self.grid.scroll_to(
            pos,
            Gtk.ListScrollFlags.FOCUS | Gtk.ListScrollFlags.SELECT,
            None,
        )
        self.grid.grab_focus()

    def _setup_card(self, _factory, list_item: Gtk.ListItem) -> None:
        list_item.set_child(ThemeCard(self._set_favorite))

    def _bind_card(self, _factory, list_item: Gtk.ListItem) -> None:
        item = _item(list_item)
        card = _card(list_item)
        item.bound = True
        card.name.set_label(item.theme.name)
        card.name.set_tooltip_text(item.theme.name)
        card.set_theme(item.theme, item.theme.id in self._favorites)
        self._cards[item.theme.id] = card
        list_item.set_accessible_label(item.theme.name)
        card.show_samples([])
        self._pool.submit(self._load_samples, list_item, item)

    def _unbind_card(self, _factory, list_item: Gtk.ListItem) -> None:
        item = _item(list_item)
        card = _card(list_item)
        item.bound = False
        if self._cards.get(item.theme.id) is card:
            del self._cards[item.theme.id]
        card.show_samples([])

    def _load_samples(self, list_item: Gtk.ListItem, item: ThemeItem) -> None:
        if self._closing or not item.bound:
            return
        try:
            frames = sample_frames(item.theme, self.by_id, SAMPLES, SAMPLE_SIZE)
        except Exception as e:
            print(f"cursors: {item.theme.id}: {e}", file=sys.stderr)
            return
        if not self._closing:
            GLib.idle_add(self._samples_loaded, list_item, item, frames)

    def _samples_loaded(self, list_item: Gtk.ListItem, item: ThemeItem, frames) -> bool:
        if self._closing:
            return GLib.SOURCE_REMOVE
        if item.bound and list_item.get_item() is item:
            _card(list_item).show_samples([to_texture(f, SAMPLE_SIZE) for f in frames])
        return GLib.SOURCE_REMOVE

    def _on_activate(self, _grid, position: int) -> None:
        item = self._filtered.get_item(position)
        if isinstance(item, ThemeItem):
            self.open_theme(item.theme)

    def open_theme(self, theme: Theme) -> None:
        from .theme_page import ThemePage

        self.nav_view.push(
            ThemePage(
                theme,
                self.by_id,
                is_favorite=theme.id in self._favorites,
                on_favorite_changed=self._set_favorite,
            )
        )

    def _on_page_changed(self, *_args) -> None:
        on_gallery = self.nav_view.get_visible_page() is self.themes_page
        self.search_bar.set_key_capture_widget(self if on_gallery else None)

    def _on_search_action(self, *_args) -> None:
        if self.nav_view.get_visible_page() is self.themes_page:
            self.search_bar.set_search_mode(not self.search_bar.get_search_mode())

    def _on_search_mode_changed(self, bar: Gtk.SearchBar, _pspec) -> None:
        if not bar.get_search_mode():
            self.search_entry.set_text("")


class ThemeCard(Gtk.Overlay):
    def __init__(self, on_favorite: Callable[[str, bool], None]):
        super().__init__(margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        self._on_favorite = on_favorite
        self._theme_id: str | None = None
        self._updating = False
        self.add_css_class("card")
        self.add_css_class("activatable")
        self.pictures = [
            Gtk.Picture(
                can_shrink=False, visible=False, accessible_role=Gtk.AccessibleRole.PRESENTATION
            )
            for _name in SAMPLES
        ]
        samples = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, height_request=SAMPLE_SIZE)
        for picture in self.pictures:
            samples.append(picture)
        self.name = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=20)
        self.name.add_css_class("heading")
        body = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            hexpand=True,
            margin_top=18,
            margin_bottom=18,
            margin_start=18,
            margin_end=18,
        )
        body.append(samples)
        body.append(self.name)
        self.set_child(body)
        self.favorite_button = Gtk.ToggleButton(
            icon_name="non-starred-symbolic",
            valign=Gtk.Align.START,
            halign=Gtk.Align.END,
            margin_top=6,
            margin_end=6,
            tooltip_text=_("Add to Favorites"),
        )
        self.favorite_button.add_css_class("flat")
        self.favorite_button.add_css_class("circular")
        self.favorite_button.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Add to Favorites")]
        )
        self.favorite_button.connect("toggled", self._on_favorite_toggled)
        self.add_overlay(self.favorite_button)

    def set_theme(self, theme: Theme, favorite: bool) -> None:
        self._theme_id = theme.id
        self._updating = True
        try:
            self.favorite_button.set_active(favorite)
        finally:
            self._updating = False
        self._update_favorite_button()

    def _update_favorite_button(self) -> None:
        active = self.favorite_button.get_active()
        self.favorite_button.set_property(
            "icon-name", "starred-symbolic" if active else "non-starred-symbolic"
        )
        text = _("Remove from Favorites") if active else _("Add to Favorites")
        self.favorite_button.set_tooltip_text(text)
        self.favorite_button.update_property([Gtk.AccessibleProperty.LABEL], [text])

    def _on_favorite_toggled(self, button: Gtk.ToggleButton) -> None:
        self._update_favorite_button()
        if not self._updating and self._theme_id is not None:
            self._on_favorite(self._theme_id, button.get_active())

    def show_samples(self, textures: list[Gdk.Texture]) -> None:
        for i, picture in enumerate(self.pictures):
            texture = textures[i] if i < len(textures) else None
            picture.set_paintable(texture)
            picture.set_visible(texture is not None)


def _item(list_item: Gtk.ListItem) -> ThemeItem:
    item = list_item.get_item()
    assert isinstance(item, ThemeItem)
    return item


def _card(list_item: Gtk.ListItem) -> ThemeCard:
    card = list_item.get_child()
    assert isinstance(card, ThemeCard)
    return card
