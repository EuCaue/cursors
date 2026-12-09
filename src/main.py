# SPDX-License-Identifier: GPL-3.0-or-later

import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio

from .window import CursorsWindow

APP_ID = "io.github.eucaue.Cursors"


class CursorsApplication(Adw.Application):
    def __init__(self, version: str):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.set_resource_base_path("/io/github/eucaue/Cursors")
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])

    def do_activate(self):
        win = self.props.active_window or CursorsWindow(application=self)
        win.present()


def main(version: str) -> int:
    return CursorsApplication(version).run(sys.argv)
