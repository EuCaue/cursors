# SPDX-License-Identifier: GPL-3.0-or-later

import sys
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk

from .window import CursorsWindow

APP_ID = "io.github.eucaue.Cursors"


class CursorsApplication(Adw.Application):
    def __init__(self, version: str):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.set_resource_base_path("/io/github/eucaue/Cursors")
        for name, callback in (("quit", lambda *_: self.quit()), ("about", self._on_about)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])
        self.set_accels_for_action("win.search", ["<Ctrl>f"])

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name=_("Cursors"),
            application_icon=APP_ID,
            developer_name="caue",
            version=self.version,
            website="https://github.com/eucaue/cursors",
            issue_url="https://github.com/eucaue/cursors/issues",
            license_type=Gtk.License.GPL_3_0,
            copyright="© 2026 caue",
            # Translators: replace with your name, one per line
            translator_credits=_("translator-credits"),
        )
        about.present(self.props.active_window)

    def do_activate(self):
        win = self.props.active_window or CursorsWindow(application=self)
        win.present()


def main(version: str) -> int:
    return CursorsApplication(version).run(sys.argv)
