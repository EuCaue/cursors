# SPDX-License-Identifier: GPL-3.0-or-later

import configparser
import os
import shlex
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CurrentCursor:
    theme: str | None
    size: int | None
    source: str


def _unquote(value: str | None) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    return text


def _positive_int(value: object) -> int | None:
    if value is None:
        return None
    text = _unquote(str(value))
    if not text:
        return None
    try:
        number = int(text)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _parse_ini(
    text: str,
    section: str,
    theme_key: str,
    size_key: str,
) -> tuple[str | None, int | None]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
    except Exception:
        return None, None
    if not parser.has_section(section):
        return None, None
    theme = _unquote(parser.get(section, theme_key, fallback="")) or None
    size = _positive_int(parser.get(section, size_key, fallback=""))
    return theme, size


def parse_kde_inputrc(text: str) -> tuple[str | None, int | None]:
    return _parse_ini(text, "Mouse", "cursorTheme", "cursorSize")


def parse_lxqt_session(text: str) -> tuple[str | None, int | None]:
    return _parse_ini(text, "Mouse", "cursor_theme", "cursor_size")


def parse_xfconf_xsettings(text: str) -> tuple[str | None, int | None]:
    try:
        root = ET.fromstring(text)
    except Exception:
        return None, None
    theme_raw: str | None = None
    size_raw: str | None = None
    for element in root.iter():
        tag = str(element.tag).rsplit("}", 1)[-1]
        if tag != "property":
            continue
        name = element.get("name")
        value = element.get("value")
        if name == "/Gtk/CursorThemeName":
            theme_raw = value
        elif name == "/Gtk/CursorThemeSize":
            size_raw = value
    theme = _unquote(theme_raw) or None
    size = _positive_int(size_raw)
    return theme, size


def parse_hyprland_config(text: str) -> tuple[str | None, int | None]:
    hypr_theme: str | None = None
    hypr_size: int | None = None
    xcursor_theme: str | None = None
    xcursor_size: int | None = None
    set_theme: str | None = None
    set_size: int | None = None

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        directive = key.strip().casefold()
        value = value.strip()

        if directive == "env":
            if "," not in value:
                continue
            env_key, env_value = value.split(",", 1)
            env_key = env_key.strip()
            env_value = _unquote(env_value)
            if env_key == "HYPRCURSOR_THEME":
                hypr_theme = env_value or None
            elif env_key == "HYPRCURSOR_SIZE":
                hypr_size = _positive_int(env_value)
            elif env_key == "XCURSOR_THEME":
                xcursor_theme = env_value or None
            elif env_key == "XCURSOR_SIZE":
                xcursor_size = _positive_int(env_value)
        elif directive == "exec-once":
            try:
                tokens = shlex.split(value)
            except ValueError:
                continue
            for index in range(len(tokens) - 2):
                if tokens[index] == "hyprctl" and tokens[index + 1] == "setcursor":
                    set_theme = _unquote(tokens[index + 2]) or None
                    if index + 3 < len(tokens):
                        set_size = _positive_int(tokens[index + 3])
                    else:
                        set_size = None
                    break

    theme = hypr_theme or xcursor_theme or set_theme
    size = hypr_size or xcursor_size or set_size
    return theme, size


def parse_sway_config(text: str) -> tuple[str | None, int | None]:
    theme: str | None = None
    size: int | None = None
    for raw_line in text.splitlines():
        try:
            tokens = shlex.split(raw_line, comments=True)
        except ValueError:
            continue
        if len(tokens) < 4:
            continue
        if tokens[0] != "seat" or tokens[2] != "xcursor_theme":
            continue
        theme = _unquote(tokens[3]) or None
        size = _positive_int(tokens[4]) if len(tokens) > 4 else None
    return theme, size


def parse_default_index(text: str) -> str | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
    except Exception:
        return None
    if not parser.has_section("Icon Theme"):
        return None
    name = _unquote(parser.get("Icon Theme", "Name", fallback=""))
    if name and name != "Default":
        return name
    inherits = _unquote(parser.get("Icon Theme", "Inherits", fallback=""))
    if inherits:
        first = next(
            (_unquote(part) for part in inherits.split(",") if _unquote(part)),
            None,
        )
        if first:
            return first
    return None


def detect_from_environment(env: Mapping[str, str]) -> CurrentCursor | None:
    hypr_theme = _unquote(env.get("HYPRCURSOR_THEME"))
    if hypr_theme:
        return CurrentCursor(
            hypr_theme,
            _positive_int(env.get("HYPRCURSOR_SIZE")),
            "Hyprcursor environment",
        )
    xcursor_theme = _unquote(env.get("XCURSOR_THEME"))
    if xcursor_theme:
        return CurrentCursor(
            xcursor_theme,
            _positive_int(env.get("XCURSOR_SIZE")),
            "Xcursor environment",
        )
    return None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None


def _unwrap_variant(value: object, depth: int = 5) -> object:
    if depth <= 0:
        return value
    if isinstance(value, (tuple, list)):
        if len(value) == 1:
            return _unwrap_variant(value[0], depth - 1)
        return value
    get_type_string = getattr(value, "get_type_string", None)
    if callable(get_type_string):
        try:
            kind = get_type_string()
        except Exception:
            kind = ""
        try:
            get_variant = getattr(value, "get_variant", None)
            if kind == "v" and callable(get_variant):
                return _unwrap_variant(get_variant(), depth - 1)
            unpack = getattr(value, "unpack", None)
            if callable(unpack):
                return _unwrap_variant(unpack(), depth - 1)
        except Exception:
            return value
    return value


def _portal_cursor() -> CurrentCursor | None:
    try:
        from gi.repository import Gio, GLib
    except Exception:
        return None
    try:
        connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except Exception:
        return None
    if connection is None:
        return None

    def read(key: str) -> object | None:
        try:
            reply = connection.call_sync(
                "org.freedesktop.portal.Desktop",
                "/org/freedesktop/portal/desktop",
                "org.freedesktop.portal.Settings",
                "ReadOne",
                GLib.Variant("(ss)", ("org.gnome.desktop.interface", key)),
                GLib.VariantType("(v)"),
                Gio.DBusCallFlags.NONE,
                300,
                None,
            )
            if reply is None:
                return None
            try:
                unpacked = reply.unpack()
            except Exception:
                unpacked = reply.get_child_value(0)
            value = unpacked[0] if isinstance(unpacked, tuple) and unpacked else unpacked
            return _unwrap_variant(value)
        except Exception:
            return None

    theme_raw = read("cursor-theme")
    size_raw = read("cursor-size")
    if isinstance(theme_raw, bytes):
        theme_raw = theme_raw.decode("utf-8", "replace")
    theme = _unquote(theme_raw) if isinstance(theme_raw, str) else None
    if not theme:
        return None
    return CurrentCursor(theme, _positive_int(size_raw), "Settings portal")


def _gio_settings_cursor(schema: str, source: str) -> CurrentCursor | None:
    try:
        from gi.repository import Gio
    except Exception:
        return None
    try:
        # Gio.Settings aborts the process on a missing schema or key.
        schemas = Gio.SettingsSchemaSource.get_default()
        found = schemas.lookup(schema, True) if schemas is not None else None
        if found is None or not (found.has_key("cursor-theme") and found.has_key("cursor-size")):
            return None
        settings = Gio.Settings.new(schema)
        theme = settings.get_string("cursor-theme")
    except Exception:
        return None
    if not isinstance(theme, str):
        return None
    theme = _unquote(theme)
    if not theme:
        return None
    try:
        size = _positive_int(settings.get_int("cursor-size"))
    except Exception:
        size = None
    return CurrentCursor(theme, size, source)


def _gtk_settings_cursor() -> CurrentCursor | None:
    try:
        from gi.repository import Gtk

        settings = Gtk.Settings.get_default()
        if settings is None:
            return None
        theme_raw = settings.get_property("gtk-cursor-theme-name")
    except Exception:
        return None
    if not isinstance(theme_raw, str):
        return None
    theme = _unquote(theme_raw)
    if not theme:
        return None
    try:
        size = _positive_int(settings.get_property("gtk-cursor-theme-size"))
    except Exception:
        size = None
    return CurrentCursor(theme, size, "GTK settings")


def _native_cursor(
    desktop: str,
    config_home: Path,
    home: Path,
    env: Mapping[str, str],
) -> CurrentCursor | None:
    theme: str | None = None
    size: int | None = None
    if "kde" in desktop or "plasma" in desktop:
        xcursor_theme = _unquote(env.get("XCURSOR_THEME"))
        xcursor_size = _positive_int(env.get("XCURSOR_SIZE"))
        if xcursor_theme and xcursor_size:
            return CurrentCursor(xcursor_theme, xcursor_size, "Xcursor environment")
        text = _read_text(config_home / "kcminputrc")
        if text is not None:
            theme, size = parse_kde_inputrc(text)
            if theme:
                return CurrentCursor(theme, size, "KDE Plasma")
    elif "cinnamon" in desktop:
        result = _gio_settings_cursor("org.cinnamon.desktop.interface", "Cinnamon")
        if result is not None:
            return result
    elif "mate" in desktop:
        result = _gio_settings_cursor("org.mate.peripherals-mouse", "MATE")
        if result is not None:
            return result
    elif any(tag in desktop for tag in ("gnome", "ubuntu", "unity")):
        result = _gio_settings_cursor("org.gnome.desktop.interface", "GNOME")
        if result is not None:
            return result
    elif "xfce" in desktop:
        path = config_home / "xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
        text = _read_text(path)
        if text is not None:
            theme, size = parse_xfconf_xsettings(text)
            if theme:
                return CurrentCursor(theme, size, "Xfce")
    elif "lxqt" in desktop:
        if env.get("WAYLAND_DISPLAY"):
            for path in (
                home / ".icons/default/index.theme",
                Path("/usr/share/icons/default/index.theme"),
            ):
                text = _read_text(path)
                if text is not None:
                    theme = parse_default_index(text)
                if theme:
                    return CurrentCursor(theme, None, "LXQt")
        text = _read_text(config_home / "lxqt/session.conf")
        if text is not None:
            theme, size = parse_lxqt_session(text)
        if not theme:
            text = _read_text(home / ".icons/default/index.theme")
            if text is not None:
                theme = parse_default_index(text)
        if theme:
            return CurrentCursor(theme, size, "LXQt")
    elif "hyprland" in desktop:
        text = _read_text(config_home / "hypr/hyprland.conf")
        if text is not None:
            theme, size = parse_hyprland_config(text)
        if not theme:
            result = detect_from_environment(env)
            if result is not None and result.theme:
                theme, size = result.theme, result.size
        if theme:
            return CurrentCursor(theme, size, "Hyprland")
    elif "sway" in desktop:
        text = _read_text(config_home / "sway/config")
        if text is not None:
            theme, size = parse_sway_config(text)
        if not theme:
            result = detect_from_environment(env)
            if result is not None and result.theme:
                theme, size = result.theme, result.size
        if theme:
            return CurrentCursor(theme, size, "Sway")
    return None


def detect_gtk_cursor() -> CurrentCursor | None:
    return _gtk_settings_cursor()


def detect_current_theme(
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    flatpak: bool | None = None,
    include_gtk: bool = True,
) -> CurrentCursor | None:
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    if flatpak is None:
        flatpak = Path("/.flatpak-info").exists()
    desktop = env.get("XDG_CURRENT_DESKTOP", "").casefold()
    config_home = Path(env.get("XDG_CONFIG_HOME") or (home / ".config"))

    if flatpak:
        if any(tag in desktop for tag in ("gnome", "ubuntu", "unity")):
            result = _portal_cursor()
            if result is not None and result.theme:
                return result
    else:
        result = _native_cursor(desktop, config_home, home, env)
        if result is not None and result.theme:
            return result

    result = detect_from_environment(env)
    if result is not None and result.theme:
        return result

    if not include_gtk:
        return None
    if not env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"):
        return None
    return _gtk_settings_cursor()
