# SPDX-License-Identifier: GPL-3.0-or-later

import sys
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk

from .themes import home_icons_hidden
from .window import CursorsWindow

APP_ID = "io.github.eucaue.cursors"
OVERRIDE_COMMAND = f"flatpak override --user --filesystem=~/.icons:ro {APP_ID}"


class CursorsApplication(Adw.Application):
    def __init__(self, version: str):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.set_resource_base_path("/io/github/eucaue/cursors")
        for name, callback in (
            ("quit", lambda *_: self.quit()),
            ("shortcuts", self._on_shortcuts),
            ("about", self._on_about),
            ("preferences", self._on_preferences),
            ("home-icons", self._on_home_icons),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        home_icons = self.lookup_action("home-icons")
        assert isinstance(home_icons, Gio.SimpleAction)
        home_icons.set_enabled(home_icons_hidden())
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])
        self.set_accels_for_action("app.shortcuts", ["<Ctrl>question"])
        self.set_accels_for_action("app.preferences", ["<Ctrl>comma"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])
        self.set_accels_for_action("win.search", ["<Ctrl>f"])

    def _on_shortcuts(self, *_args) -> None:
        builder = Gtk.Builder.new_from_resource("/io/github/eucaue/cursors/shortcuts-dialog.ui")
        dialog = builder.get_object("shortcuts_dialog")
        assert isinstance(dialog, Adw.ShortcutsDialog)
        self._shortcuts_dialog = dialog
        dialog.present(self.props.active_window)

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name="Cursors",
            application_icon=APP_ID,
            developer_name="EuCaue",
            version=self.version,
            comments=_("A GNOME app to view every cursor of your installed cursor themes."),
            website="https://github.com/eucaue/cursors",
            issue_url="https://github.com/eucaue/cursors/issues",
            license_type=Gtk.License.GPL_3_0,
            # Translators: replace with your name, one per line
            translator_credits=_("translator-credits"),
            developers=["EuCaue https://github.com/eucaue"],
            copyright="© 2026 EuCaue",
        )
        about.add_link(_("Donate"), "https://github.com/sponsors/eucaue")
        about.add_link(_("Flexa"), "https://github.com/eucaue/flexa")
        about.add_link(_("Quick Lofi"), "https://github.com/eucaue/quick-lofi")
        about.present(self.props.active_window)

    def _on_preferences(self, *_args) -> None:
        from .preferences import ApplyPreferencesDialog

        dialog = ApplyPreferencesDialog()
        self._preferences_dialog = dialog
        dialog.present(self.props.active_window)

    def _on_home_icons(self, *_args) -> None:
        dialog = Adw.AlertDialog(
            heading=_("Themes in ~/.icons"),
            body=_(
                "Cursors can't read this folder yet. Copy the command, run it in a "
                "terminal, then restart Cursors."
            ),
            close_response="close",
            default_response="copy",
        )
        dialog.add_response("close", _("_Close"))
        dialog.add_response("copy", _("C_opy Command"))
        dialog.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", self._on_home_icons_response)
        dialog.present(self.props.active_window)

    def _on_home_icons_response(self, _dialog, response: str) -> None:
        window = self.props.active_window
        if response == "copy" and window is not None:
            window.get_clipboard().set(OVERRIDE_COMMAND)

    def do_activate(self):
        win = self.props.active_window or CursorsWindow(application=self)
        win.present()


def main(version: str) -> int:
    return CursorsApplication(version).run(sys.argv)
