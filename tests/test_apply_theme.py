# SPDX-License-Identifier: GPL-3.0-or-later

import os
import time

import pytest

from cursors.apply_theme import (
    ApplySettings,
    auto_mode,
    build_argv,
    host_environment,
    load_settings,
    run_apply,
    save_settings,
)


def test_settings_round_trip_and_corrupt_fallback(tmp_path):
    path = tmp_path / "settings.json"
    saved = save_settings(ApplySettings("command", "set-cursor {theme} {size}", ""), path)
    assert saved == path
    assert load_settings(path) == ApplySettings("command", "set-cursor {theme} {size}", "")
    path.write_text("{bad")
    assert load_settings(path) == ApplySettings()


def test_auto_detects_desktop_and_builds_preset():
    assert auto_mode("ubuntu:GNOME") == "gnome"
    assert auto_mode("KDE") == "kde"
    assert auto_mode("Hyprland") == "hyprland"
    assert auto_mode("LXQt") is None
    argv = build_argv(ApplySettings(mode="gnome"), "Bibata Modern", 32, "GNOME")
    assert argv[:2] == ["/bin/sh", "-c"]
    assert 'cursor-theme "$CURSORS_THEME"' in argv[2]


def test_unknown_desktop_and_missing_script_raise():
    with pytest.raises(ValueError, match="desktop"):
        build_argv(ApplySettings(mode="auto"), "Adwaita", 24, "LXQt")
    with pytest.raises(ValueError, match="Script"):
        build_argv(ApplySettings(mode="script", script="/missing/script"), "Adwaita", 24)


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("{theme}", "<%s>"),
        ("'{theme}'", "<%s>"),
        ('"{theme}"', "<%s>"),
        ("'set {theme}' {size}", "<set %s><24>"),
        ('"it\'s {theme}"', "<it's %s>"),
        ("it\\'s-{theme}", "<it's-%s>"),
        ('"\\"{theme}\\""', '<"%s">'),
    ],
)
@pytest.mark.parametrize("theme", ["Bibata Modern", "Foo; echo X", "a'b\"c$(echo X)`echo X`"])
def test_theme_name_is_never_run_as_shell_code(template, expected, theme):
    settings = ApplySettings(mode="command", command=f"printf '<%s>' {template}")
    result = run_apply(settings, theme, 24, flatpak=False)
    assert result.stdout == expected.replace("%s", theme)


def test_kde_applies_theme_before_writing_config(tmp_path):
    log = tmp_path / "log"
    for name in ("kwriteconfig6", "plasma-apply-cursortheme", "dbus-send"):
        tool = tmp_path / name
        tool.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n')
        tool.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:/usr/bin:/bin"}
    result = run_apply(ApplySettings(), "Bibata Modern", 32, desktop="KDE", env=env, flatpak=False)
    assert result.returncode == 0
    lines = log.read_text().splitlines()
    assert lines[0] == "plasma-apply-cursortheme Bibata Modern --size 32"
    assert lines[1] == "kwriteconfig6 --file kcminputrc --group Mouse --key cursorSize 32"
    assert lines[2].startswith("dbus-send ")


def test_run_apply_script_receives_args_and_env(tmp_path):
    script = tmp_path / "apply.sh"
    script.write_text(
        '#!/bin/sh\nprintf "%s|%s|%s|%s" "$1" "$2" "$CURSORS_THEME" "$CURSORS_SIZE"\n'
    )
    script.chmod(0o755)
    result = run_apply(
        ApplySettings(mode="script", script=str(script)), "Bibata Modern", 32, flatpak=False
    )
    assert result.returncode == 0
    assert result.stdout == "Bibata Modern|32|Bibata Modern|32"


def test_nonexecutable_script_raises(tmp_path):
    script = tmp_path / "apply.sh"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o644)
    with pytest.raises(ValueError, match="executable"):
        build_argv(ApplySettings(mode="script", script=str(script)), "Adwaita", 24)


def test_flatpak_script_defers_validation_to_host_shell():
    argv = build_argv(
        ApplySettings(mode="script", script="/host/only/apply.sh"),
        "Adwaita",
        24,
        flatpak=True,
    )
    assert argv[:2] == ["/bin/sh", "-c"]
    assert argv[-3:] == ["/host/only/apply.sh", "Adwaita", "24"]


def test_run_apply_flatpak_prefixes_flatpak_spawn(tmp_path, monkeypatch):
    monkeypatch.setattr("cursors.apply_theme.flatpak_host_permission_missing", lambda: False)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    spawn = bindir / "flatpak-spawn"
    spawn.write_text('#!/bin/sh\nwhile [ "${1#--}" != "$1" ]; do shift; done\nexec "$@"\n')
    spawn.chmod(0o755)
    env = dict(os.environ)
    env["PATH"] = f"{bindir}:/usr/bin:/bin"
    result = run_apply(
        ApplySettings(mode="command", command="printf ok"),
        "Adwaita",
        24,
        env=env,
        flatpak=True,
    )
    assert result.returncode == 0
    assert result.stdout == "ok"


def test_run_apply_flatpak_requires_host_permission(monkeypatch):
    monkeypatch.setattr("cursors.apply_theme.flatpak_host_permission_missing", lambda: True)
    with pytest.raises(ValueError, match="permission"):
        run_apply(ApplySettings(mode="command", command="printf ok"), "Adwaita", 24, flatpak=True)


def test_flatpak_host_commands_allowed_reads_session_bus_policy():
    from cursors.apply_theme import flatpak_host_commands_allowed

    base = "[Application]\nname=x\n\n[Session Bus Policy]\norg.freedesktop.Flatpak={}\n"
    assert not flatpak_host_commands_allowed(base.format("none"))
    assert not flatpak_host_commands_allowed(base.format("see"))
    assert flatpak_host_commands_allowed(base.format("talk"))
    assert flatpak_host_commands_allowed(base.format("own"))
    assert flatpak_host_commands_allowed("[Session Bus Policy]\norg.freedesktop.Flatpak.*=talk\n")
    assert not flatpak_host_commands_allowed("[Context]\nshared=ipc;\n")
    assert not flatpak_host_commands_allowed("[System Bus Policy]\norg.freedesktop.Flatpak=talk\n")
    assert flatpak_host_commands_allowed(
        "[Session Bus Policy]\norg.freedesktop.Flatpak=talk\n[Context]\nshared=ipc;\n"
    )


def test_modes_are_simplified_to_auto_command_script():
    from cursors.apply_theme import MODES

    assert MODES == ("auto", "command", "script")


def test_command_preview_shows_auto_desktop_and_custom_commands():
    from cursors.apply_theme import command_preview

    auto_gnome = command_preview(ApplySettings(mode="auto"), "GNOME")
    assert "gsettings" in auto_gnome
    assert "org.gnome.desktop.interface" in auto_gnome
    assert "gsettings" in command_preview(ApplySettings(mode="auto"), "ubuntu:GNOME")
    assert "desktop" in command_preview(ApplySettings(mode="auto"), "LXQt").lower()
    custom = command_preview(ApplySettings(mode="command", command="echo {theme}"), "GNOME")
    assert custom == "echo {theme}"
    script = command_preview(ApplySettings(mode="script", script="/tmp/apply.sh"), "GNOME")
    assert "/tmp/apply.sh" in script


def test_legacy_preset_mode_loads_as_automatic(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"mode": "gnome", "command": "", "script": ""}')
    assert load_settings(path).mode == "auto"


def test_run_apply_does_not_wait_for_background_processes():
    settings = ApplySettings(mode="command", command="echo done; sleep 5 &")
    start = time.monotonic()
    assert run_apply(settings, "Adwaita", 24, flatpak=False).stdout == "done\n"
    assert time.monotonic() - start < 3


def test_run_apply_accepts_output_that_is_not_utf8():
    settings = ApplySettings(mode="command", command="printf 'a\\377'")
    result = run_apply(settings, "Adwaita", 24, flatpak=False)
    assert (result.returncode, result.stdout) == (0, "a\ufffd")


def test_host_environment_restores_values_changed_by_apprun():
    env = {
        "LD_LIBRARY_PATH": "/app/lib:/opt/lib",
        "CURSORS_ORIG_LD_LIBRARY_PATH": "/opt/lib",
        "PYTHONHOME": "/app",
        "CURSORS_ORIG_PYTHONHOME": "",
        "HOME": "/home/x",
    }
    assert host_environment(env) == {"LD_LIBRARY_PATH": "/opt/lib", "HOME": "/home/x"}


def test_failed_save_keeps_old_settings_and_symlink(tmp_path, monkeypatch):
    real = tmp_path / "real.json"
    link = tmp_path / "settings.json"
    link.symlink_to(real)
    save_settings(ApplySettings("command", "old", ""), link)
    assert link.is_symlink()

    def fail(*_args):
        raise OSError

    monkeypatch.setattr("os.replace", fail)
    with pytest.raises(OSError):
        save_settings(ApplySettings("command", "new", ""), link)
    assert load_settings(link).command == "old"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["real.json", "settings.json"]
