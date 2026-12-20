<div align="center">
<img alt="Cursors icon" src="data/icons/hicolor/scalable/apps/io.github.eucaue.cursors.svg" width="96" />
<h1>Cursors</h1>
<img src="https://img.shields.io/badge/Flathub-coming%20soon-yellow" alt="Flathub" />
<img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License" />
<img src="https://img.shields.io/badge/GTK-4.12+-blue" alt="GTK" />
<img src="https://img.shields.io/badge/LibAdwaita-1.8+-blue" alt="LibAdwaita" />
<img src="https://img.shields.io/badge/python-3.11+-blue" alt="Python" />
<br><br>
<p>See every cursor of every theme you have installed.</p>
</div>

<div align="center">
<img alt="Cursors showing every cursor of a theme with its click point" src="screenshots/theme.png" style="max-width: 100%; height: auto;" />
</div>

## What you get

- Every installed cursor theme in one gallery, with search. Thousands of themes load in a moment. The gallery shows a count of visible themes that updates with the search.
- A current theme indicator in the gallery shows the configured cursor theme and size. Click it to jump to and highlight that theme.
- Search matches fuzzily. Use `!term` to exclude themes. A leading `-` is literal text, so `-White` finds names containing `-White`. Only explicit `/regex/` terms are regular expressions.
- Apply a cursor theme from its page with a configurable method: Automatic, Custom command or Custom script. Automatic maps the detected desktop to gsettings (GNOME, Cinnamon, MATE), KDE Plasma, Xfce or Hyprland commands. Commands support `{theme}` and `{size}` placeholders; commands and scripts also receive `CURSORS_THEME` and `CURSORS_SIZE` environment variables. Custom scripts receive the theme name and size as arguments.
- Sway and desktops without an automatic mapping need a custom command or script. The cursor role currently under the pointer cannot be detected on Wayland, so the indicator shows only the configured theme and size.
- Every cursor of a theme, grouped by use, with its animation and a dot on the exact click point.
- Any size from 8 to 256 px. Sizes the theme does not include are scaled, so you can see how it holds up.
- A test area that turns your real pointer into the theme's cursors: links, text, disabled buttons, resize edges and more.
- No need to apply a theme to try it.

## Applying a cursor theme

Open **Preferences** (`Ctrl+,`) to choose the apply method, then apply a theme from its page. Preferences shows a **Current Command** preview of the raw command template.

For **Custom command**, placeholders `{theme}` and `{size}` and environment variables `CURSORS_THEME` and `CURSORS_SIZE` are available. With a zsh helper function that accepts the theme name, an optional dark/light second argument, and the size through `set-cursor-size`, use:

```sh
zsh -ic 'set-cursor-theme "$CURSORS_THEME"; set-cursor-size "$CURSORS_SIZE"'
```

When Cursors runs as a Flatpak, applying a theme executes a command on the host and needs explicit permission:

```sh
flatpak override --user --talk-name=org.freedesktop.Flatpak io.github.eucaue.cursors
```

**Warning:** `--talk-name=org.freedesktop.Flatpak` lets the Flatpak run commands on your host, including the configured custom command or script. Grant it only if you trust Cursors and the command or script you configure.

Without this permission, viewing and searching themes still work, and applying reports an error.

The Hyprland command runs `hyprctl setcursor` and needs a Hyprcursor-compatible theme. Legacy XCursor themes need a custom command that sets `XCURSOR_THEME` and `XCURSOR_SIZE` and reloads Hyprland.

Inside the Flatpak, custom script paths refer to host paths, not paths inside the sandbox.

The Flathub submission uses the release-generated manifest from `just flathub-manifest <tag>`, which replaces the dev manifest's `type: dir` source with a git source. It does not use the dev manifest directly.

## Screenshots

<table role="presentation">
<tr>
<td align="center">
<img src="screenshots/gallery.png" width="320" alt="Gallery of installed cursor themes" />
<br />
<sub>Gallery</sub>
</td>
<td align="center">
<img src="screenshots/test.png" width="320" alt="Test area with the real pointer" />
<br />
<sub>Test area</sub>
</td>
</tr>
</table>

## Install

### From Flathub (coming soon)

```sh
flatpak install flathub io.github.eucaue.cursors
```

### From the release page

Download the assets from the [latest release](https://github.com/eucaue/cursors/releases/latest).

**Flatpak:**

```sh
flatpak install cursors.flatpak
```

**RPM (Fedora):**

```sh
sudo dnf install ./cursors-*.rpm
```

**DEB (Ubuntu/Debian):**

```sh
sudo apt install ./cursors_*.deb
```

**AppImage:**

```sh
chmod +x Cursors-x86_64.AppImage
./Cursors-x86_64.AppImage
```

> [!NOTE]
> The AppImage is built on Ubuntu 26.04 and needs a system at least as new.

### Themes in `~/.icons` with the Flatpak

The Flatpak reads `~/.local/share/icons` and the system folders. When `~/.icons` is hidden, **Preferences** shows a **Themes in ~/.icons** section with a **Copy Command** row that copies this override command. Run it once to also show themes from `~/.icons`:

```sh
flatpak override --user --filesystem=~/.icons:ro io.github.eucaue.cursors
```

Or with [Flatseal](https://flathub.org/apps/com.github.tchx84.Flatseal):

1. Open Flatseal and select **Cursors** in the sidebar.
2. In **Filesystem**, find **Other files** and click the add button.
3. Type `~/.icons:ro`.
4. Restart Cursors.

## Building

### With Flatpak

1. Install the GNOME SDK and Platform:

```sh
flatpak install flathub org.gnome.Sdk//51 org.gnome.Platform//51
```

2. Build and run:

<details>
<summary>Using <a href="https://just.systems"><code>just</code></a></summary>

```sh
just install && just run
```

</details>

<details>
<summary>Manual build</summary>

```sh
flatpak-builder --user --install --force-clean _build io.github.eucaue.cursors.json
flatpak run io.github.eucaue.cursors
```

</details>

### Natively

Requirements: GTK 4.12+, LibAdwaita 1.8+, PyGObject and Python 3.11+.

```sh
# Fedora
sudo dnf install gtk4-devel libadwaita-devel meson gettext desktop-file-utils python3-gobject
```

```sh
# Ubuntu / Debian
sudo apt install libgtk-4-dev libadwaita-1-dev meson gettext desktop-file-utils python3-gi gir1.2-adw-1
```

<details>
<summary>Using <a href="https://just.systems"><code>just</code></a></summary>

```sh
just run-native
```

</details>

<details>
<summary>Manual build</summary>

```sh
meson setup build
meson compile -C build
sudo meson install -C build
cursors
```

</details>

### AppImage

Builds inside an Ubuntu 26.04 container, so it needs `podman`:

```sh
just appimage
```

## Contributing

Contributions are welcome!

Cursors uses [`uv`](https://docs.astral.sh/uv/) for Python tooling:

```sh
# Sync the virtual environment with dev dependencies
uv sync --group dev

# Run the tests
just test

# Run Ruff and Pyright
just lint
```

Open an issue or pull request at [github.com/eucaue/cursors](https://github.com/eucaue/cursors). Every pull request runs the CI checks.

## License

GPL-3.0-or-later
