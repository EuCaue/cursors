# SPDX-License-Identifier: GPL-3.0-or-later

import sys
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk

from .themes import home_icons_hidden
from .window import CursorsWindow

APP_ID = "io.github.eucaue.Cursors"
FLATSEAL_URL = "https://flathub.org/apps/com.github.tchx84.Flatseal"
OVERRIDE_COMMAND = f"flatpak override --user --filesystem=~/.icons:ro {APP_ID}"


class CursorsApplication(Adw.Application):
    def __init__(self, version: str):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.set_resource_base_path("/io/github/eucaue/Cursors")
        for name, callback in (
            ("quit", lambda *_: self.quit()),
            ("about", self._on_about),
            ("home-icons", self._on_home_icons),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        home_icons = self.lookup_action("home-icons")
        assert isinstance(home_icons, Gio.SimpleAction)
        home_icons.set_enabled(home_icons_hidden())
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

    def _on_home_icons(self, *_args) -> None:
        dialog = Adw.AlertDialog(
            heading=_("Themes in ~/.icons"),
            body=_(
                "Cursors can't read this folder yet. In Flatseal, add ~/.icons:ro to "
                "Filesystem › Other files, or run the command in a terminal. "
                "Then restart Cursors."
            ),
            close_response="close",
            default_response="flatseal",
        )
        dialog.add_response("close", _("_Close"))
        dialog.add_response("copy", _("C_opy Command"))
        dialog.add_response("flatseal", _("_Get Flatseal"))
        dialog.set_response_appearance("flatseal", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", self._on_home_icons_response)
        dialog.present(self.props.active_window)

    def _on_home_icons_response(self, _dialog, response: str) -> None:
        window = self.props.active_window
        if response == "flatseal":
            Gtk.UriLauncher.new(FLATSEAL_URL).launch(window, None, None)
        elif response == "copy" and window is not None:
            window.get_clipboard().set(OVERRIDE_COMMAND)

    def do_activate(self):
        win = self.props.active_window or CursorsWindow(application=self)
        win.present()


def main(version: str) -> int:
    return CursorsApplication(version).run(sys.argv)
