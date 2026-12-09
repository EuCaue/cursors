# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Adw, Gtk


@Gtk.Template(resource_path="/io/github/eucaue/Cursors/window.ui")
class CursorsWindow(Adw.ApplicationWindow):
    __gtype_name__ = "CursorsWindow"

    nav_view: Adw.NavigationView = Gtk.Template.Child()
