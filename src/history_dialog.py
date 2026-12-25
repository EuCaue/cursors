# SPDX-License-Identifier: GPL-3.0-or-later

from collections.abc import Callable
from gettext import gettext as _

from gi.repository import Adw, GLib, Gtk

from .history import History
from .themes import Theme


class HistoryDialog(Adw.Dialog):
    def __init__(
        self,
        history: History,
        by_id: dict[str, Theme],
        on_theme: Callable[[Theme, int | None], None],
        on_search: Callable[[str], None],
        on_clear: Callable[[], None],
    ):
        super().__init__(title=_("History"), content_width=480, content_height=600)
        self._by_id = by_id
        self._on_theme = on_theme
        self._on_search = on_search
        self._on_clear = on_clear
        header = Adw.HeaderBar()
        self._clear = Gtk.Button(label=_("_Clear"), use_underline=True)
        self._clear.set_tooltip_text(_("Clear History"))
        self._clear.connect("clicked", self._on_clear_clicked)
        header.pack_start(self._clear)
        self._view = Adw.ToolbarView()
        self._view.add_top_bar(header)
        self.set_child(self._view)
        self._fill(history)

    def _fill(self, history: History) -> None:
        self._clear.set_sensitive(any(history.values()))
        if not any(history.values()):
            self._view.set_content(
                Adw.StatusPage(
                    icon_name="document-open-recent-symbolic",
                    title=_("No History"),
                    description=_("Themes you apply or open and your searches appear here"),
                )
            )
            return
        page = Adw.PreferencesPage()
        if history["applied"]:
            group = Adw.PreferencesGroup(
                title=_("Applied Themes"), description=_("Open a theme at the size it was applied")
            )
            for theme_id, size, time in history["applied"]:
                when = GLib.DateTime.new_from_unix_local(int(time))
                subtitle = _("{size} px · {date}").format(
                    size=size, date=when.format("%x") if when is not None else ""
                )
                group.add(self._theme_row(theme_id, subtitle, size))
            page.add(group)
        if history["viewed"]:
            group = Adw.PreferencesGroup(title=_("Recently Viewed"))
            for theme_id in history["viewed"]:
                group.add(self._theme_row(theme_id, "", None))
            page.add(group)
        if history["searches"]:
            group = Adw.PreferencesGroup(title=_("Recent Searches"))
            for text in history["searches"]:
                row = Adw.ActionRow(title=text, use_markup=False, activatable=True)
                row.add_suffix(Gtk.Image(icon_name="system-search-symbolic"))
                row.connect("activated", self._search_activated, text)
                group.add(row)
            page.add(group)
        self._view.set_content(page)

    def _theme_row(self, theme_id: str, subtitle: str, size: int | None) -> Adw.ActionRow:
        theme = self._by_id.get(theme_id)
        row = Adw.ActionRow(
            title=theme.name if theme is not None else theme_id,
            subtitle=subtitle if theme is not None else _("Not installed"),
            use_markup=False,
            activatable=theme is not None,
            sensitive=theme is not None,
        )
        if theme is not None:
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", self._theme_activated, theme, size)
        return row

    def _theme_activated(self, _row, theme: Theme, size: int | None) -> None:
        self.close()
        self._on_theme(theme, size)

    def _search_activated(self, _row, text: str) -> None:
        self.close()
        self._on_search(text)

    def _on_clear_clicked(self, *_args) -> None:
        self._on_clear()
        self._fill({"applied": [], "viewed": [], "searches": []})
