# SPDX-License-Identifier: GPL-3.0-or-later

from cursors.current_theme import (
    CurrentCursor,
    _gio_settings_cursor,
    detect_current_theme,
    detect_from_environment,
    parse_default_index,
    parse_hyprland_config,
    parse_kde_inputrc,
    parse_lxqt_session,
    parse_sway_config,
    parse_xfconf_xsettings,
)


def test_parse_ini_sources_for_kde_and_lxqt():
    kde = "[Mouse]\ncursorTheme=Breeze\ncursorSize=32\n"
    assert parse_kde_inputrc(kde) == ("Breeze", 32)
    lxqt = "[Mouse]\ncursor_theme=whiteglass\ncursor_size=24\n"
    assert parse_lxqt_session(lxqt) == ("whiteglass", 24)
    assert parse_kde_inputrc("[Other]\ncursorTheme=X\n") == (None, None)


def test_parse_xfconf_xml_and_invalid_xml():
    xml = (
        '<channel name="xsettings" version="1.0">'
        '<property name="/Gtk/CursorThemeName" type="string" value="Adwaita"/>'
        '<property name="/Gtk/CursorThemeSize" type="int" value="32"/>'
        "</channel>"
    )
    assert parse_xfconf_xsettings(xml) == ("Adwaita", 32)
    assert parse_xfconf_xsettings("<broken") == (None, None)


def test_parse_hyprland_sway_and_default_index():
    hypr = "env = XCURSOR_THEME,Bibata\nenv = XCURSOR_SIZE,40\n"
    assert parse_hyprland_config(hypr) == ("Bibata", 40)
    assert parse_hyprland_config("exec-once = hyprctl setcursor Bibata 32") == ("Bibata", 32)
    sway = "seat seat0 xcursor_theme Adwaita 48\n"
    assert parse_sway_config(sway) == ("Adwaita", 48)
    assert parse_default_index("[Icon Theme]\nName=Default\nInherits=Breeze\n") == "Breeze"


def test_environment_priority_and_kde_detection(tmp_path):
    env = {"HYPRCURSOR_THEME": "Bibata", "HYPRCURSOR_SIZE": "32", "XCURSOR_THEME": "Adwaita"}
    assert detect_from_environment(env) == CurrentCursor("Bibata", 32, "Hyprcursor environment")
    cfg = tmp_path / "config"
    (cfg / "kcminputrc").parent.mkdir(parents=True)
    (cfg / "kcminputrc").write_text("[Mouse]\ncursorTheme=Breeze\ncursorSize=40\n")
    env_kde = {"XDG_CURRENT_DESKTOP": "KDE", "XDG_CONFIG_HOME": str(cfg)}
    assert detect_current_theme(env=env_kde, home=tmp_path, flatpak=False) == CurrentCursor(
        "Breeze", 40, "KDE Plasma"
    )


def test_missing_flatpak_sources_degrade_to_none(tmp_path):
    env = {"XDG_CURRENT_DESKTOP": "KDE", "XDG_CONFIG_HOME": str(tmp_path / "absent")}
    assert detect_current_theme(env=env, home=tmp_path, flatpak=False) is None


def test_parse_default_index_name_wins_over_inherits():
    text = "[Icon Theme]\nName=Adwaita\nInherits=hicolor\n"
    assert parse_default_index(text) == "Adwaita"


def test_kde_env_overrides_config_when_both_set(tmp_path):
    cfg = tmp_path / "config"
    (cfg / "kcminputrc").parent.mkdir(parents=True)
    (cfg / "kcminputrc").write_text("[Mouse]\ncursorTheme=Breeze\ncursorSize=40\n")
    env = {
        "XDG_CURRENT_DESKTOP": "KDE",
        "XDG_CONFIG_HOME": str(cfg),
        "XCURSOR_THEME": "EnvTheme",
        "XCURSOR_SIZE": "32",
    }
    assert detect_current_theme(env=env, home=tmp_path, flatpak=False) == CurrentCursor(
        "EnvTheme", 32, "Xcursor environment"
    )


def test_lxqt_wayland_uses_default_index_first(tmp_path):
    cfg = tmp_path / "config"
    (cfg / "lxqt").mkdir(parents=True)
    (cfg / "lxqt" / "session.conf").write_text("[Mouse]\ncursor_theme=Old\ncursor_size=24\n")
    icons = tmp_path / ".icons" / "default"
    icons.mkdir(parents=True)
    (icons / "index.theme").write_text("[Icon Theme]\nName=Adwaita\nInherits=hicolor\n")
    env = {
        "XDG_CURRENT_DESKTOP": "LXQt",
        "XDG_CONFIG_HOME": str(cfg),
        "WAYLAND_DISPLAY": "wayland-0",
    }
    assert detect_current_theme(env=env, home=tmp_path, flatpak=False) == CurrentCursor(
        "Adwaita", None, "LXQt"
    )


def test_flatpak_unknown_desktop_uses_environment(tmp_path):
    env = {"XDG_CURRENT_DESKTOP": "KDE", "HYPRCURSOR_THEME": "Bibata", "HYPRCURSOR_SIZE": "32"}
    assert detect_current_theme(env=env, home=tmp_path, flatpak=True) == CurrentCursor(
        "Bibata", 32, "Hyprcursor environment"
    )


def test_missing_gsettings_schema_does_not_abort():
    assert _gio_settings_cursor("io.github.eucaue.cursors.Missing", "Test") is None
