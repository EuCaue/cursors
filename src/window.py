# SPDX-License-Identifier: GPL-3.0-or-later

import os
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from .current_theme import CurrentCursor, detect_current_theme, detect_gtk_cursor
from .favorites import load_favorites, save_favorites
from .onboarding import mark_welcome_seen, welcome_seen
from .themes import (
    Theme,
    compile_query,
    default_index_cache_path,
    find_theme,
    find_themes,
    home_icons_hidden,
    sample_frames,
    search_dirs,
    search_themes,
)
from .xcursor import Frame, scaled, to_texture

SAMPLES = ["default", "pointer", "text", "progress", "grab"]
SAMPLE_SIZE = 32


class ThemeItem(GObject.Object):
    def __init__(self, theme: Theme):
        super().__init__()
        self.theme = theme
        self.bound = False  # read by loader threads to skip cards scrolled away
        self.token = 0
        self.future: Future[None] | None = None
        self.sample_timer = 0


@Gtk.Template(resource_path="/io/github/eucaue/cursors/window.ui")
class CursorsWindow(Adw.ApplicationWindow):
    __gtype_name__ = "CursorsWindow"

    nav_view: Adw.NavigationView = Gtk.Template.Child()
    themes_page: Adw.NavigationPage = Gtk.Template.Child()
    search_bar: Gtk.SearchBar = Gtk.Template.Child()
    search_entry: Gtk.SearchEntry = Gtk.Template.Child()
    stack: Gtk.Stack = Gtk.Template.Child()
    search_button: Gtk.ToggleButton = Gtk.Template.Child()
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
        self._matching: set[str] = set()
        self._current: CurrentCursor | None = None
        self._current_theme: Theme | None = None
        self._tour_popover: Gtk.Popover | None = None
        self._tour_target: Gtk.Widget | None = None
        self._tour_timer = 0
        self._tour_steps: list[tuple[Gtk.Widget, str, str]] = []
        self._tour_index = 0
        self._favorites = load_favorites()
        self._favorites_only = False
        self._pool = ThreadPoolExecutor(max_workers=2)
        self._sample_cache: OrderedDict[str, tuple[Gdk.Texture, ...]] = OrderedDict()
        self._sample_cache_size = 512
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
        self._cancel_tour_timer()
        self._pool.shutdown(wait=False, cancel_futures=True)
        return False

    def _load(self) -> None:
        try:
            dirs = search_dirs()
            themes = find_themes(dirs, cache_path=default_index_cache_path())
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
        if current is None and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            try:
                current = detect_gtk_cursor()
            except Exception:
                current = None
        self._current = current
        self._current_theme = (
            find_theme(themes, current.theme) if current is not None and current.theme else None
        )
        self._update_matching()
        self._store.splice(0, 0, [ThemeItem(t) for t in themes])
        self._update_current_button()
        self._update_cards_current()
        self._update_stack()
        GLib.timeout_add(350, self._maybe_show_welcome)
        return GLib.SOURCE_REMOVE

    def _maybe_show_welcome(self) -> bool:
        on_gallery = self.nav_view.get_visible_page() is self.themes_page
        if not self._closing and on_gallery and not welcome_seen():
            self.start_welcome_tour()
        return GLib.SOURCE_REMOVE

    def _cancel_tour_timer(self) -> None:
        if self._tour_timer:
            GLib.source_remove(self._tour_timer)
            self._tour_timer = 0

    def _dismiss_tour_popover(self) -> None:
        if self._tour_popover is not None:
            old = self._tour_popover
            self._tour_popover = None
            old.popdown()
            old.unparent()

    def start_welcome_tour(self) -> None:
        self._cancel_tour_timer()
        self._dismiss_tour_popover()
        self._clear_tour_target()
        if self.nav_view.get_visible_page() is not self.themes_page:
            self.nav_view.pop_to_tag("themes")
            self._tour_timer = GLib.timeout_add(300, self._begin_welcome_tour)
            return
        self._begin_welcome_tour()

    def _begin_welcome_tour(self) -> bool:
        self._tour_timer = 0
        if self._closing or self.nav_view.get_visible_page() is not self.themes_page:
            return GLib.SOURCE_REMOVE
        self._tour_steps = [
            (
                self.search_button,
                _("Find a Cursor Theme"),
                _("Search by name or ID. Use !term to exclude themes and /pattern/ for regex."),
            ),
            (
                self.favorites_button,
                _("Keep Favorites"),
                _("Star themes and use Favorites to show only the ones you marked."),
            ),
            (
                self.current_button,
                _("Jump to the Current Theme"),
                _("Click the current theme indicator to select it in the gallery."),
            ),
        ]
        if self.stack.get_visible_child_name() == "grid" and self._filtered.get_n_items() > 0:
            card = self._first_visible_card()
            target = card if card is not None else self.grid
            self._tour_steps.append(
                (
                    target,
                    _("Preview and Apply"),
                    _("Open a theme to see every cursor, copy its name, or apply it."),
                )
            )
        self._tour_index = 0
        self._show_tour_step()
        return GLib.SOURCE_REMOVE

    def _mark_tour_seen(self) -> None:
        try:
            mark_welcome_seen()
        except OSError:
            pass

    def _first_visible_card(self) -> Gtk.Widget | None:
        for card in self._cards.values():
            if card.get_mapped() and card.get_width() > 0 and card.get_height() > 0:
                return card
        return None

    def _show_tour_step(self) -> None:
        self._dismiss_tour_popover()
        self._clear_tour_target()
        if not 0 <= self._tour_index < len(self._tour_steps):
            return
        target, title, body = self._tour_steps[self._tour_index]
        self._tour_target = target
        target.add_css_class("tour-highlight")
        content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            margin_top=12,
            margin_bottom=12,
            margin_start=12,
            margin_end=12,
        )
        heading = Gtk.Label(label=title, xalign=0)
        heading.add_css_class("heading")
        text = Gtk.Label(label=body, xalign=0, wrap=True, max_width_chars=36)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, halign=Gtk.Align.END)
        skip = Gtk.Button(label=_("_Skip"), use_underline=True)
        skip.add_css_class("flat")
        skip.connect("clicked", self._on_tour_skip)
        back = Gtk.Button(label=_("_Back"), use_underline=True)
        back.add_css_class("flat")
        back.set_sensitive(self._tour_index > 0)
        back.connect("clicked", self._on_tour_back)
        last = self._tour_index + 1 >= len(self._tour_steps)
        forward = Gtk.Button(label=_("_Done") if last else _("_Next"), use_underline=True)
        forward.add_css_class("suggested-action")
        forward.connect("clicked", self._on_tour_next)
        buttons.append(skip)
        buttons.append(back)
        buttons.append(forward)
        content.append(heading)
        content.append(text)
        content.append(buttons)
        popover = Gtk.Popover()
        popover.set_child(content)
        popover.update_property(
            [Gtk.AccessibleProperty.LABEL, Gtk.AccessibleProperty.DESCRIPTION],
            [title, body],
        )
        popover.connect("closed", self._on_tour_closed)
        popover.connect("map", self._on_tour_mapped)
        self._tour_popover = popover
        popover.set_parent(target)
        self.set_focus_visible(True)
        if isinstance(target, ThemeCard):
            self.grid.grab_focus()
        else:
            target.grab_focus()
        popover.popup()
        forward.grab_focus()

    def _clear_tour_target(self) -> None:
        if self._tour_target is not None:
            self._tour_target.remove_css_class("tour-highlight")
            self._tour_target = None

    def _close_tour_for_target(self, target: Gtk.Widget) -> None:
        if target is not self._tour_target:
            return
        self._clear_tour_target()
        if self._tour_popover is not None:
            self._tour_popover.popdown()

    def _on_tour_skip(self, *_args) -> None:
        if self._tour_popover is not None:
            self._tour_popover.popdown()

    def _on_tour_back(self, *_args) -> None:
        if self._tour_index > 0:
            self._tour_index -= 1
            self._show_tour_step()

    def _on_tour_next(self, *_args) -> None:
        if self._tour_index + 1 < len(self._tour_steps):
            self._tour_index += 1
            self._show_tour_step()
        elif self._tour_popover is not None:
            self._tour_popover.popdown()

    def _on_tour_mapped(self, popover: Gtk.Popover) -> None:
        if self._tour_popover is popover:
            self._mark_tour_seen()

    def _on_tour_closed(self, popover: Gtk.Popover) -> None:
        if self._tour_popover is not popover:
            return
        self._tour_popover = None
        self._clear_tour_target()
        popover.unparent()
        self._mark_tour_seen()

    def set_applied_theme(self, theme_id: str, size: int) -> None:
        if self._closing:
            return
        # KDE's environment and hyprland.conf keep the old theme until the next session.
        self._current = CurrentCursor(theme_id, size, "Applied")
        self._current_theme = self.by_id.get(theme_id)
        self._update_current_button()
        self._update_cards_current()

    def _update_cards_current(self) -> None:
        current_id = self._current_theme.id if self._current_theme is not None else None
        for theme_id, card in self._cards.items():
            card.set_current(theme_id == current_id)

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
        return item.theme.id in self._matching and (
            not self._favorites_only or item.theme.id in self._favorites
        )

    def _update_matching(self) -> None:
        query = compile_query(self.search_entry.get_text())
        self._matching = search_themes(query, self.by_id.values())

    def _on_search_changed(self, *_args) -> None:
        self._update_matching()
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
        self.toast_overlay.add_toast(Adw.Toast(title=message, use_markup=False))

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
            self._update_matching()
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
        card = ThemeCard(self._set_favorite)
        list_item.set_child(card)
        GLib.idle_add(self._apply_card_style, card)
        card.connect("map", self._card_mapped, list_item)
        card.connect("unmap", self._card_unmapped, list_item)

    @staticmethod
    def _apply_card_style(card: Gtk.Widget) -> bool:
        parent = card.get_parent()
        if parent is not None and not parent.has_css_class("card"):
            parent.add_css_class("card")
        return GLib.SOURCE_REMOVE

    def _card_mapped(self, card: Gtk.Widget, list_item: Gtk.ListItem) -> None:
        item = list_item.get_item()
        if isinstance(item, ThemeItem) and item.bound:
            if isinstance(card, ThemeCard):
                is_current = (
                    self._current_theme is not None and item.theme.id == self._current_theme.id
                )
                card.set_current(is_current)
            self._request_samples(list_item, item)

    def _card_unmapped(self, card: Gtk.Widget, list_item: Gtk.ListItem) -> None:
        self._close_tour_for_target(card)
        item = list_item.get_item()
        if isinstance(item, ThemeItem):
            self._reset_sample_state(item)

    def _bind_card(self, _factory, list_item: Gtk.ListItem) -> None:
        item = _item(list_item)
        card = _card(list_item)
        item.bound = True
        self._reset_sample_state(item)
        card.name.set_label(item.theme.name)
        card.name.set_tooltip_text(item.theme.name)
        card.set_theme(item.theme, item.theme.id in self._favorites)
        card.list_item = list_item
        is_current = self._current_theme is not None and item.theme.id == self._current_theme.id
        card.set_current(is_current)
        self._cards[item.theme.id] = card
        card.show_samples([])
        self._request_samples(list_item, item)

    def _unbind_card(self, _factory, list_item: Gtk.ListItem) -> None:
        item = _item(list_item)
        card = _card(list_item)
        self._close_tour_for_target(card)
        item.bound = False
        self._reset_sample_state(item)
        if self._cards.get(item.theme.id) is card:
            del self._cards[item.theme.id]
        card.list_item = None
        card.show_samples([])

    @staticmethod
    def _cancel_sample_task(item: ThemeItem) -> None:
        if item.future is not None:
            item.future.cancel()
            item.future = None

    @staticmethod
    def _cancel_sample_timer(item: ThemeItem) -> None:
        if item.sample_timer:
            GLib.source_remove(item.sample_timer)
            item.sample_timer = 0

    def _reset_sample_state(self, item: ThemeItem) -> None:
        item.token += 1
        self._cancel_sample_task(item)
        self._cancel_sample_timer(item)

    def _request_samples(self, list_item: Gtk.ListItem, item: ThemeItem) -> None:
        if self._closing or not item.bound:
            return
        card = list_item.get_child()
        if not isinstance(card, ThemeCard) or list_item.get_item() is not item:
            return
        cached = self._sample_cache.get(item.theme.id)
        if cached is not None:
            self._sample_cache.move_to_end(item.theme.id)
            card.show_samples(list(cached))
            return
        if not card.get_mapped():
            return
        if card.get_width() <= 0 or card.get_height() <= 0:
            if not item.sample_timer:
                item.sample_timer = GLib.timeout_add(
                    50, self._retry_samples, list_item, item, item.token
                )
            return
        if item.future is None or item.future.done():
            token = item.token
            item.future = self._pool.submit(self._load_samples, list_item, item, token)

    def _retry_samples(self, list_item: Gtk.ListItem, item: ThemeItem, token: int) -> bool:
        item.sample_timer = 0
        if self._closing or not item.bound or item.token != token:
            return GLib.SOURCE_REMOVE
        self._request_samples(list_item, item)
        return GLib.SOURCE_REMOVE

    def _load_samples(self, list_item: Gtk.ListItem, item: ThemeItem, token: int) -> None:
        if self._closing or not item.bound or item.token != token:
            return
        try:
            frames = sample_frames(
                item.theme,
                self.by_id,
                SAMPLES,
                SAMPLE_SIZE,
                should_continue=lambda: not self._closing and item.bound and item.token == token,
            )
        except Exception as e:
            print(f"cursors: {item.theme.id}: {e}", file=sys.stderr)
            return
        if not self._closing and item.bound and item.token == token:
            GLib.idle_add(self._samples_loaded, list_item, item, token, frames)

    def _samples_loaded(self, list_item: Gtk.ListItem, item: ThemeItem, token: int, frames) -> bool:
        if self._closing:
            return GLib.SOURCE_REMOVE
        if not item.bound or item.token != token or list_item.get_item() is not item:
            return GLib.SOURCE_REMOVE
        textures = tuple(to_texture(f, _sample_size(f)) for f in frames)
        self._sample_cache[item.theme.id] = textures
        self._sample_cache.move_to_end(item.theme.id)
        while len(self._sample_cache) > self._sample_cache_size:
            self._sample_cache.popitem(last=False)
        card = list_item.get_child()
        if isinstance(card, ThemeCard):
            card.show_samples(list(textures))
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
        super().__init__()
        self._on_favorite = on_favorite
        self._theme_id: str | None = None
        self._theme_name = ""
        self.list_item: Gtk.ListItem | None = None
        self._updating = False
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
        self.current_badge = Gtk.Image(
            icon_name="object-select-symbolic",
            halign=Gtk.Align.START,
            valign=Gtk.Align.START,
            margin_top=6,
            margin_start=6,
            visible=False,
            can_target=False,
        )
        self.current_badge.add_css_class("current-badge")
        self.current_badge.set_tooltip_text(_("Current Theme"))
        self.current_badge.update_property([Gtk.AccessibleProperty.LABEL], [_("Current Theme")])
        self.add_overlay(self.current_badge)

    def set_current(self, current: bool) -> None:
        self.current_badge.set_visible(current)
        if self.list_item is not None:
            self.list_item.set_accessible_label(
                _("{name}, current theme").format(name=self._theme_name)
                if current
                else self._theme_name
            )

    def set_theme(self, theme: Theme, favorite: bool) -> None:
        self._theme_id = theme.id
        self._theme_name = theme.name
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


def _sample_size(frame: Frame) -> int:
    """Size to draw a sample at; oversized images would stretch the gallery and the window."""
    width, height, _x, _y = scaled(frame, SAMPLE_SIZE)
    largest = max(width, height)
    return SAMPLE_SIZE if largest < SAMPLE_SIZE * 2 else SAMPLE_SIZE * SAMPLE_SIZE // largest


def _item(list_item: Gtk.ListItem) -> ThemeItem:
    item = list_item.get_item()
    assert isinstance(item, ThemeItem)
    return item


def _card(list_item: Gtk.ListItem) -> ThemeCard:
    card = list_item.get_child()
    assert isinstance(card, ThemeCard)
    return card
