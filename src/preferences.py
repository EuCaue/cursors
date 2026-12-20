# SPDX-License-Identifier: GPL-3.0-or-later

import os
from gettext import gettext as _
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk

from .apply_theme import (
    MODES,
    ApplySettings,
    default_settings_path,
    load_settings,
    save_settings,
)


class ApplyPreferencesDialog(Adw.PreferencesDialog):
    def __init__(self, settings_path: Path | None = None):
        super().__init__()
        self.set_title(_("Preferences"))
        self.set_content_width(620)
        self.set_content_height(480)
        self._settings_path = settings_path or default_settings_path()
        self._settings = load_settings(self._settings_path)

        labels = [
            _("Automatic"),
            _("GNOME"),
            _("Cinnamon"),
            _("MATE"),
            _("KDE Plasma"),
            _("Xfce"),
            _("Hyprland"),
            _("Custom command"),
            _("Custom script"),
        ]

        page = Adw.PreferencesPage()
        self._mode_group = Adw.PreferencesGroup(title=_("Applying Cursor Themes"))
        self._mode_row = Adw.ComboRow(
            title=_("Method"),
            model=Gtk.StringList.new(labels),
        )
        self._mode_row.set_selected(MODES.index(self._settings.mode))
        self._mode_row.connect("notify::selected", self._on_mode_changed)
        self._mode_group.add(self._mode_row)
        page.add(self._mode_group)

        self._command_description = _(
            "Use {theme} and {size} placeholders. The command runs in a shell."
        )
        self._command_group = Adw.PreferencesGroup(
            title=_("Custom Command"),
            description=self._command_description,
        )
        self._command_row = Adw.EntryRow(
            title=_("Command"),
            show_apply_button=True,
        )
        self._command_row.set_text(self._settings.command)
        self._command_row.connect("changed", self._validate)
        self._command_row.connect("apply", self._save_fields)
        self._command_row.connect("notify::has-focus", self._on_focus_changed)
        self._command_group.add(self._command_row)
        page.add(self._command_group)

        self._script_description = _("The script receives the theme name and size as arguments.")
        self._script_group = Adw.PreferencesGroup(
            title=_("Custom Script"),
            description=self._script_description,
        )
        self._script_row = Adw.EntryRow(
            title=_("Script Path"),
            show_apply_button=True,
        )
        self._script_row.set_text(self._settings.script)
        self._script_row.connect("changed", self._validate)
        self._script_row.connect("apply", self._save_fields)
        self._script_row.connect("notify::has-focus", self._on_focus_changed)
        self._script_group.add(self._script_row)
        self._browse_row = Adw.ButtonRow(
            title=_("Select Script…"),
            end_icon_name="document-open-symbolic",
        )
        self._browse_row.connect("activated", self._on_browse)
        self._script_group.add(self._browse_row)
        page.add(self._script_group)

        self.add(page)
        self._update_visibility()
        self._validate()

    def _selected_mode(self) -> str:
        index = self._mode_row.get_selected()
        if 0 <= index < len(MODES):
            return MODES[index]
        return self._settings.mode

    def _on_mode_changed(self, *_args) -> None:
        index = self._mode_row.get_selected()
        if not 0 <= index < len(MODES):
            return
        mode = MODES[index]
        self._save(mode)
        self._update_visibility()
        self._validate()

    def _save(self, mode: str) -> None:
        self._settings = ApplySettings(
            mode,
            self._command_row.get_text(),
            self._script_row.get_text(),
        )
        try:
            save_settings(self._settings, self._settings_path)
        except OSError:
            pass

    def _save_fields(self, *_args) -> None:
        self._save(self._selected_mode())

    def _on_focus_changed(self, row, _pspec) -> None:
        if not row.props.has_focus:
            self._save_fields()

    def _on_browse(self, *_args) -> None:
        dialog = Gtk.FileDialog(title=_("Select Script"), modal=True)
        parent = self.get_root()
        dialog.open(
            parent if isinstance(parent, Gtk.Window) else None, None, self._on_browse_finish
        )

    def _on_browse_finish(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        path = file.get_path() if file is not None else None
        if path:
            self._script_row.set_text(path)
            self._validate()
            self._save_fields()

    def _update_visibility(self) -> None:
        mode = self._selected_mode()
        self._command_group.set_visible(mode == "command")
        self._script_group.set_visible(mode == "script")

    def _validate(self, *_args) -> None:
        mode = self._selected_mode()
        if mode == "command" and not self._command_row.get_text().strip():
            self._command_group.set_description(_("Enter a command using {theme} and {size}."))
        else:
            self._command_group.set_description(self._command_description)
        if mode == "script":
            raw = self._script_row.get_text().strip()
            if not raw:
                message = _("Choose an existing script file.")
            elif Path("/.flatpak-info").exists():
                message = self._script_description
            else:
                path = Path(raw).expanduser()
                if not path.is_file():
                    message = _("Choose an existing script file.")
                elif not os.access(path, os.X_OK):
                    message = _("Choose an executable script.")
                else:
                    message = self._script_description
            self._script_group.set_description(message)
        else:
            self._script_group.set_description(self._script_description)
