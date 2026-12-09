# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Adw

from .themes import Theme


class ThemePage(Adw.NavigationPage):
    def __init__(self, theme: Theme, by_id: dict[str, Theme]):
        super().__init__(title=theme.name, child=Adw.ToolbarView(top_bar_style=0))
        self.get_child().add_top_bar(Adw.HeaderBar())
