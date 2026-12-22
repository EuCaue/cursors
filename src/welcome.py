# SPDX-License-Identifier: GPL-3.0-or-later

from gettext import gettext as _

from gi.repository import Adw

from .names import N_
from .onboarding import mark_welcome_seen

TIPS: list[tuple[str, str, str]] = [
    (
        "system-search-symbolic",
        N_("Find a Cursor Theme"),
        N_(
            "Search by name or ID. Use !term to exclude themes and /pattern/ for regular "
            "expressions"
        ),
    ),
    (
        "starred-symbolic",
        N_("Keep Favorites"),
        N_("Star themes, then use Favorites to show only those"),
    ),
    (
        "input-mouse-symbolic",
        N_("Jump to the Current Theme"),
        N_("The current theme button selects it in the gallery"),
    ),
    (
        "view-grid-symbolic",
        N_("Preview and Apply"),
        N_("Open a theme to see every cursor, copy its name or apply it"),
    ),
]


class WelcomeDialog(Adw.Dialog):
    def __init__(self):
        super().__init__(title=_("Welcome to Cursors"), content_width=480)
        group = Adw.PreferencesGroup()
        for icon, title, body in TIPS:
            row = Adw.ActionRow(title=_(title), subtitle=_(body), icon_name=icon)
            group.add(row)
        page = Adw.PreferencesPage()
        page.add(group)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("map", self._on_map)

    def _on_map(self, *_args) -> None:
        try:
            mark_welcome_seen()
        except OSError:
            pass
