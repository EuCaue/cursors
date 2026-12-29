# SPDX-License-Identifier: GPL-3.0-or-later

import os
from dataclasses import replace
from gettext import gettext as _
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk

from .apply_theme import (
    MODES,
    ApplySettings,
    command_preview,
    default_settings_path,
    flatpak_host_permission_missing,
    load_settings,
    save_settings,
)
from .themes import home_icons_hidden

OVERRIDE_COMMAND = "flatpak override --user --filesystem=~/.icons:ro io.github.eucaue.cursors"
HOST_PERMISSION_COMMAND = (
    "flatpak override --user --talk-name=org.freedesktop.Flatpak io.github.eucaue.cursors"
)


class ApplyPreferencesDialog(Adw.PreferencesDialog):
    def __init__(self, settings_path: Path | None = None):
        super().__init__()
        self.set_title(_("Preferences"))
        self.set_content_width(640)
        self.set_content_height(640)
        self._settings_path = settings_path or default_settings_path()
        self._settings = load_settings(self._settings_path)
        self._is_flatpak = Path("/.flatpak-info").exists()

        page = Adw.PreferencesPage(title=_("General"), icon_name="preferences-system-symbolic")

        appearance = Adw.PreferencesGroup(
            title=_("Theme Pages"), description=_("How a theme's cursors are shown")
        )
        self._hotspot_row = Adw.SwitchRow(
            title=_("Show Click _Points"),
            subtitle=_("A dot marks where each cursor clicks"),
            use_underline=True,
            active=self._settings.show_hotspot,
        )
        self._animate_row = Adw.SwitchRow(
            title=_("_Animate Cursors"),
            use_underline=True,
            active=self._settings.animate,
        )
        self._size_row = Adw.ExpanderRow(
            title=_("Custom Default Si_ze"),
            subtitle=_("Otherwise each theme opens at its own default size"),
            use_underline=True,
            show_enable_switch=True,
            enable_expansion=bool(self._settings.default_size),
            expanded=bool(self._settings.default_size),
        )
        self._size_spin = Adw.SpinRow.new_with_range(8, 256, 1)
        self._size_spin.set_title(_("Size in Pixels"))
        self._size_spin.set_value(self._settings.default_size or 32)
        self._size_row.add_row(self._size_spin)
        for row, signal in (
            (self._hotspot_row, "notify::active"),
            (self._animate_row, "notify::active"),
            (self._size_row, "notify::enable-expansion"),
            (self._size_spin, "notify::value"),
        ):
            row.connect(signal, self._save_fields)
        for row in (self._hotspot_row, self._animate_row, self._size_row):
            appearance.add(row)
        page.add(appearance)

        self._mode_group = Adw.PreferencesGroup(
            title=_("Applying Cursor Themes"),
            description=_("Choose how Cursors applies a theme"),
        )
        labels = [
            _("Automatic"),
            _("Custom command"),
            _("Custom script"),
        ]
        self._mode_row = Adw.ComboRow(
            title=_("_Method"),
            use_underline=True,
            model=Gtk.StringList.new(labels),
        )
        self._mode_row.set_selected(MODES.index(self._settings.mode))
        self._mode_row.connect("notify::selected", self._on_mode_changed)
        self._mode_group.add(self._mode_row)
        page.add(self._mode_group)

        self._command_example = "my-cursor-theme {theme} {size}"
        self._command_description = _("Use {{theme}} and {{size}}. Example: {command}").format(
            command=self._command_example
        )
        self._command_group = Adw.PreferencesGroup(
            title=_("Custom Command"),
            description=self._command_description,
        )
        self._command_row = Adw.EntryRow(
            title=_("_Command"),
            use_underline=True,
            show_apply_button=True,
        )
        self._command_row.set_text(self._settings.command)
        self._command_row.connect("changed", self._validate)
        self._command_row.connect("apply", self._save_fields)
        self._save_on_focus_leave(self._command_row)
        self._command_group.add(self._command_row)
        page.add(self._command_group)

        self._script_description = _(
            "Runs an executable script with the theme ID and cursor size as arguments"
        )
        self._script_group = Adw.PreferencesGroup(
            title=_("Custom Script"),
            description=self._script_description,
        )
        self._script_row = Adw.EntryRow(
            title=_("_Script Path"),
            use_underline=True,
            show_apply_button=True,
        )
        self._script_row.set_text(self._settings.script)
        self._script_row.connect("changed", self._validate)
        self._script_row.connect("apply", self._save_fields)
        self._save_on_focus_leave(self._script_row)
        self._script_group.add(self._script_row)
        self._browse_row = self._button_row(
            _("_Select Script…"), "document-open-symbolic", self._on_browse
        )
        self._script_group.add(self._browse_row)
        self._script_guide_row = self._script_guide()
        self._script_group.add(self._script_guide_row)
        page.add(self._script_group)

        self._preview_group = Adw.PreferencesGroup(
            title=_("Current Command"),
            description=_("Filled in when you apply a theme"),
        )
        self._preview_row = Adw.ActionRow(
            title=_("Command"),
            subtitle_selectable=True,
            use_markup=False,
        )
        if hasattr(self._preview_row, "set_subtitle_lines"):
            self._preview_row.set_subtitle_lines(4)
        self._preview_group.add(self._preview_row)
        page.add(self._preview_group)

        self.add(page)

        if flatpak_host_permission_missing() or home_icons_hidden():
            flatpak_page = Adw.PreferencesPage(
                title=_("Flatpak"), icon_name="application-x-executable-symbolic"
            )
            if flatpak_host_permission_missing():
                host_permission_group = Adw.PreferencesGroup(
                    title=_("Host Commands"),
                    description=_(
                        "Applying a theme runs a command on the host for Automatic, Custom "
                        "command and Custom script. Copy the command, run it in a terminal, "
                        "then restart Cursors. Grant it only if you trust Cursors and the "
                        "command you configure."
                    ),
                )
                copy_permission_row = self._button_row(
                    _("Copy _Permission Command"),
                    "edit-copy-symbolic",
                    self._on_copy_host_permission,
                )
                host_permission_group.add(copy_permission_row)
                flatpak_page.add(host_permission_group)

            if home_icons_hidden():
                home_icons_group = Adw.PreferencesGroup(
                    title=_("Themes in ~/.icons"),
                    description=_("Copy the command, run it in a terminal, then restart Cursors"),
                )
                copy_row = self._button_row(
                    _("Copy _Command"), "edit-copy-symbolic", self._on_copy_command
                )
                home_icons_group.add(copy_row)
                flatpak_page.add(home_icons_group)

            self.add(flatpak_page)
        self._update_visibility()
        self._validate()
        self.connect("unmap", self._save_fields)

    @staticmethod
    def _button_row(title: str, icon_name: str, callback) -> Gtk.Widget:
        if hasattr(Adw, "ButtonRow"):
            row = Adw.ButtonRow(title=title, use_underline=True, start_icon_name=icon_name)
        else:
            row = Adw.ActionRow(title=title, use_underline=True, activatable=True)
            row.add_prefix(Gtk.Image(icon_name=icon_name))
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        row.connect("activated", callback)
        return row

    def _script_guide(self) -> Adw.ExpanderRow:
        guide = Adw.ExpanderRow(
            title=_("Script Guide"),
            subtitle=_("Arguments, environment and examples"),
        )
        arguments = Adw.ActionRow(
            title=_("Arguments"),
            subtitle=_("Theme ID ($1) and cursor size ($2)"),
        )
        environment = Adw.ActionRow(
            title=_("Environment"),
            subtitle="CURSORS_THEME, CURSORS_SIZE",
            subtitle_selectable=True,
        )
        example = Adw.ActionRow(
            title=_("Example"),
            subtitle="/path/to/script my-cursor-theme 24",
            subtitle_selectable=True,
        )
        guide.add_row(arguments)
        guide.add_row(environment)
        guide.add_row(example)
        if self._is_flatpak:
            host_path = Adw.ActionRow(
                title=_("Flatpak Path"),
                subtitle=_("Use a path on the host"),
            )
            guide.add_row(host_path)
        return guide

    def _selected_mode(self) -> str:
        index = self._mode_row.get_selected()
        if 0 <= index < len(MODES):
            return MODES[index]
        return self._settings.mode

    def _selected_settings(self) -> ApplySettings:
        return self._settings_for(self._selected_mode())

    def _settings_for(self, mode: str) -> ApplySettings:
        return replace(
            self._settings,
            mode=mode,
            command=self._command_row.get_text(),
            script=self._script_row.get_text(),
            show_hotspot=self._hotspot_row.get_active(),
            animate=self._animate_row.get_active(),
            default_size=(
                int(self._size_spin.get_value()) if self._size_row.get_enable_expansion() else 0
            ),
        )

    def _update_preview(self) -> None:
        self._preview_row.set_subtitle(
            command_preview(self._selected_settings(), os.environ.get("XDG_CURRENT_DESKTOP", ""))
        )

    def _on_mode_changed(self, *_args) -> None:
        index = self._mode_row.get_selected()
        if not 0 <= index < len(MODES):
            return
        mode = MODES[index]
        self._save(mode)
        self._update_visibility()
        self._validate()

    def _save(self, mode: str) -> None:
        settings = self._settings_for(mode)
        if settings == self._settings:
            return
        try:
            save_settings(settings, self._settings_path)
            self._settings = settings
        except OSError:
            self.add_toast(Adw.Toast.new(_("Could not save settings")))

    def _save_fields(self, *_args) -> None:
        self._save(self._selected_mode())

    def _save_on_focus_leave(self, row: Adw.EntryRow) -> None:
        # The focus sits on the text inside the row, so the row's has-focus never changes.
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", self._save_fields)
        row.add_controller(focus)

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
        self._update_preview()

    def _on_copy_command(self, *_args) -> None:
        self.get_clipboard().set(OVERRIDE_COMMAND)
        self.add_toast(Adw.Toast.new(_("Command copied")))

    def _on_copy_host_permission(self, *_args) -> None:
        self.get_clipboard().set(HOST_PERMISSION_COMMAND)
        self.add_toast(Adw.Toast.new(_("Command copied")))

    def _validate(self, *_args) -> None:
        self._update_preview()
        mode = self._selected_mode()
        if mode == "command" and not self._command_row.get_text().strip():
            self._command_group.set_description(
                _("Enter a command. Example: {command}").format(command=self._command_example)
            )
        else:
            self._command_group.set_description(self._command_description)
        if mode == "script":
            raw = self._script_row.get_text().strip()
            if not raw:
                message = _(
                    "Choose an executable script. It receives the theme ID and cursor size as "
                    "arguments"
                )
            elif self._is_flatpak:
                message = _("Runs the host script with the theme ID and cursor size as arguments")
            else:
                path = Path(raw).expanduser()
                if not path.is_file():
                    message = _("Script not found: {path}").format(path=path)
                elif not os.access(path, os.X_OK):
                    message = _("Script is not executable. Make it executable with chmod +x")
                else:
                    message = self._script_description
            self._script_group.set_description(GLib.markup_escape_text(message))
        else:
            self._script_group.set_description(self._script_description)
