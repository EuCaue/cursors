# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from gettext import gettext as _
from pathlib import Path

from .storage import write_atomic

MODES = ("auto", "command", "script")

PRESET_COMMANDS = {
    "gnome": (
        "gsettings set org.gnome.desktop.interface cursor-theme {theme} && "
        "gsettings set org.gnome.desktop.interface cursor-size {size}"
    ),
    "cinnamon": (
        "gsettings set org.cinnamon.desktop.interface cursor-theme {theme} && "
        "gsettings set org.cinnamon.desktop.interface cursor-size {size}"
    ),
    "mate": (
        "gsettings set org.mate.peripherals-mouse cursor-theme {theme} && "
        "gsettings set org.mate.peripherals-mouse cursor-size {size}"
    ),
    "kde": (
        "bin=$(command -v kwriteconfig6 || command -v kwriteconfig5) || "
        '{ echo "kwriteconfig6/5 not found" >&2; exit 1; }; '
        # Skips applying when kcminputrc already names the theme, so it has to run first.
        "plasma-apply-cursortheme {theme} --size {size} && "
        '"$bin" --file kcminputrc --group Mouse --key cursorSize {size} && '
        "if command -v dbus-send >/dev/null 2>&1; then "
        "dbus-send --session --type=signal /KGlobalSettings "
        "org.kde.KGlobalSettings.notifyChange int32:5 int32:0; fi"
    ),
    "xfce": (
        "xfconf-query -c xsettings -p /Gtk/CursorThemeName -n -t string -s {theme} && "
        "xfconf-query -c xsettings -p /Gtk/CursorThemeSize -n -t int -s {size}"
    ),
    "hyprland": "hyprctl setcursor {theme} {size}",
}


@dataclass(frozen=True)
class ApplySettings:
    mode: str = "auto"
    command: str = ""
    script: str = ""
    show_hotspot: bool = True
    animate: bool = True
    default_size: int = 0  # 0: each theme's own default


def default_settings_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    environ = os.environ if env is None else env
    base_home = Path.home() if home is None else home
    config_home = environ.get("XDG_CONFIG_HOME")
    config_dir = Path(config_home) if config_home else base_home / ".config"
    return config_dir / "cursors" / "settings.json"


def load_settings(path: Path | None = None) -> ApplySettings:
    target = default_settings_path() if path is None else path
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ApplySettings()
    if not isinstance(data, dict):
        return ApplySettings()
    mode = data.get("mode")
    if not isinstance(mode, str) or mode not in MODES:
        mode = "auto"
    command = data.get("command")
    if not isinstance(command, str):
        command = ""
    script = data.get("script")
    if not isinstance(script, str):
        script = ""
    show_hotspot = data.get("show_hotspot")
    animate = data.get("animate")
    default_size = data.get("default_size")
    if type(default_size) is not int or not 8 <= default_size <= 256:
        default_size = 0
    return ApplySettings(
        mode,
        command,
        script,
        show_hotspot if isinstance(show_hotspot, bool) else True,
        animate if isinstance(animate, bool) else True,
        default_size,
    )


def save_settings(settings: ApplySettings, path: Path | None = None) -> Path:
    target = default_settings_path() if path is None else path
    payload = {
        "mode": settings.mode,
        "command": settings.command,
        "script": settings.script,
        "show_hotspot": settings.show_hotspot,
        "animate": settings.animate,
        "default_size": settings.default_size,
    }
    write_atomic(target, json.dumps(payload, indent=2) + "\n")
    return target


def flatpak_host_commands_allowed(flatpak_info: str) -> bool:
    """Whether the sandbox described by /.flatpak-info can run host commands."""
    in_section = False
    for line in flatpak_info.splitlines():
        line = line.strip()
        if line.startswith("["):
            if in_section:
                break
            in_section = line == "[Session Bus Policy]"
        elif in_section and "=" in line:
            key, _, value = line.partition("=")
            if key.strip() in {"org.freedesktop.Flatpak", "org.freedesktop.Flatpak.*"} and (
                value.strip() in {"talk", "own"}
            ):
                return True
    return False


def flatpak_host_permission_missing() -> bool:
    """True inside a Flatpak that was not given access to org.freedesktop.Flatpak."""
    try:
        info = Path("/.flatpak-info").read_text(errors="replace")
    except OSError:
        return False
    return not flatpak_host_commands_allowed(info)


def auto_mode(desktop: str) -> str | None:
    value = desktop.lower()
    if any(name in value for name in ("gnome", "ubuntu", "unity")):
        return "gnome"
    if "cinnamon" in value:
        return "cinnamon"
    if "mate" in value:
        return "mate"
    if "kde" in value:
        return "kde"
    if "xfce" in value:
        return "xfce"
    if "hyprland" in value:
        return "hyprland"
    return None


def command_preview(settings: ApplySettings, desktop: str = "") -> str:
    mode = settings.mode if settings.mode in MODES else "auto"
    if mode == "auto":
        resolved = auto_mode(desktop)
        if resolved is None:
            return _(
                "No automatic command for this desktop; choose Custom command or Custom script"
            )
        return PRESET_COMMANDS[resolved]
    if mode == "command":
        return settings.command.strip() or _("No command configured")
    raw = settings.script.strip()
    if not raw:
        return _("No script configured")
    return f"{raw} {{theme}} {{size}}"


def expand_command(template: str, size: int) -> str:
    """Fill in the placeholders; the theme is read from CURSORS_THEME, never pasted as code."""
    reference = {"": '"$CURSORS_THEME"', '"': "${CURSORS_THEME}", "'": "'\"$CURSORS_THEME\"'"}
    out = []
    quote = ""
    i = 0
    while i < len(template):
        if template.startswith("{theme}", i):
            out.append(reference[quote])
            i += len("{theme}")
            continue
        char = template[i]
        if char == "\\" and quote != "'":
            out.append(template[i : i + 2])
            i += 2
            continue
        if char == quote:
            quote = ""
        elif not quote and char in "'\"":
            quote = char
        out.append(char)
        i += 1
    return "".join(out).replace("{size}", str(int(size)))


def build_argv(
    settings: ApplySettings,
    theme: str,
    size: int,
    desktop: str = "",
    *,
    flatpak: bool = False,
) -> list[str]:
    mode = settings.mode if settings.mode in MODES else "auto"
    if mode == "auto":
        resolved = auto_mode(desktop)
        if resolved is None:
            raise ValueError(
                _("No automatic command for this desktop; choose Custom command or Custom script")
            )
        mode = resolved
    if mode == "command":
        template = settings.command.strip()
        if not template:
            raise ValueError(_("Enter a command"))
        return ["/bin/sh", "-c", expand_command(template, size)]
    if mode == "script":
        raw = settings.script.strip()
        if not raw:
            raise ValueError(_("Choose a script"))
        path = Path(raw).expanduser()
        if flatpak:
            shell = (
                "script=$1; theme=$2; size=$3; "
                '[ -f "$script" ] || { echo "Script not found: $script" >&2; exit 1; }; '
                '[ -x "$script" ] || { echo "Script is not executable: $script" >&2; exit 1; }; '
                'exec "$script" "$theme" "$size"'
            )
            return ["/bin/sh", "-c", shell, "sh", str(path), theme, str(size)]
        if not path.is_file():
            raise ValueError(_("Script not found: {path}").format(path=path))
        if not os.access(path, os.X_OK):
            raise ValueError(_("Script is not executable: {path}").format(path=path))
        return [str(path), theme, str(size)]
    template = PRESET_COMMANDS[mode]
    return ["/bin/sh", "-c", expand_command(template, size)]


def host_environment(env: Mapping[str, str]) -> dict[str, str]:
    """The environment without the values AppRun set for the app itself."""
    prefix = "CURSORS_ORIG_"
    result = {key: value for key, value in env.items() if not key.startswith(prefix)}
    for key, value in env.items():
        if key.startswith(prefix):
            name = key.removeprefix(prefix)
            if value:
                result[name] = value
            else:
                result.pop(name, None)
    return result


def run_apply(
    settings: ApplySettings,
    theme: str,
    size: int,
    *,
    desktop: str = "",
    env: Mapping[str, str] | None = None,
    flatpak: bool | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    if flatpak is None:
        flatpak = Path("/.flatpak-info").exists()
    argv = build_argv(settings, theme, size, desktop, flatpak=flatpak)
    if flatpak:
        if flatpak_host_permission_missing():
            raise ValueError(_("Host commands need permission in the Flatpak. See Preferences"))
        argv = [
            "flatpak-spawn",
            "--host",
            f"--env=CURSORS_THEME={theme}",
            f"--env=CURSORS_SIZE={size}",
            *argv,
        ]
    run_env = host_environment(os.environ if env is None else env)
    run_env["CURSORS_THEME"] = theme
    run_env["CURSORS_SIZE"] = str(size)
    # Files, because pipes stay open until background processes the command started exit.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        result = subprocess.run(argv, stdout=out, stderr=err, env=run_env, timeout=timeout)
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(
            argv,
            result.returncode,
            out.read().decode("utf-8", "replace"),
            err.read().decode("utf-8", "replace"),
        )
