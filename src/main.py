# SPDX-License-Identifier: GPL-3.0-or-later

import sys
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk

from .window import CursorsWindow

APP_ID = "io.github.eucaue.cursors"


class CursorsApplication(Adw.Application):
    def __init__(self, version: str):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.set_resource_base_path("/io/github/eucaue/cursors")
        for name, callback in (
            ("quit", lambda *_: self.quit()),
            ("shortcuts", self._on_shortcuts),
            ("welcome", self._on_welcome),
            ("about", self._on_about),
            ("preferences", self._on_preferences),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        self.set_accels_for_action("app.quit", ["<Ctrl>q"])
        self.set_accels_for_action("app.shortcuts", ["<Ctrl>question"])
        self.set_accels_for_action("app.preferences", ["<Ctrl>comma"])
        self.set_accels_for_action("window.close", ["<Ctrl>w"])
        self.set_accels_for_action("win.search", ["<Ctrl>f"])
        self.set_accels_for_action("win.history", ["<Ctrl>h"])

    def _on_shortcuts(self, *_args) -> None:
        if hasattr(Adw, "ShortcutsDialog"):
            builder = Gtk.Builder.new_from_resource("/io/github/eucaue/cursors/shortcuts-dialog.ui")
            dialog = builder.get_object("shortcuts_dialog")
            assert isinstance(dialog, Adw.ShortcutsDialog)
            self._shortcuts_dialog = dialog
            dialog.present(self.props.active_window)
            return
        builder = Gtk.Builder.new_from_resource(
            "/io/github/eucaue/cursors/shortcuts-dialog-legacy.ui"
        )
        dialog = builder.get_object("shortcuts_dialog")
        assert isinstance(dialog, Gtk.ShortcutsWindow)
        self._shortcuts_dialog = dialog
        parent = self.props.active_window
        if parent is not None:
            dialog.set_transient_for(parent)
        dialog.present()

    def _on_about(self, *_args) -> None:
        about = Adw.AboutDialog(
            application_name="Cursors",
            application_icon=APP_ID,
            developer_name="EuCaue",
            version=self.version,
            comments=_("View every cursor in installed cursor themes"),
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

        win = self.props.active_window
        if isinstance(win, CursorsWindow) and isinstance(
            win.get_visible_dialog(), ApplyPreferencesDialog
        ):
            return
        dialog = ApplyPreferencesDialog()
        self._preferences_dialog = dialog
        if isinstance(win, CursorsWindow):
            dialog.connect("closed", lambda *_: win.preferences_changed())
        dialog.present(self.props.active_window)

    def _on_welcome(self, *_args) -> None:
        win = self.props.active_window
        if isinstance(win, CursorsWindow):
            win.show_welcome()

    def do_activate(self):
        win = self.props.active_window or CursorsWindow(application=self)
        win.present()


def main(version: str) -> int:
    return CursorsApplication(version).run(sys.argv)
