<div align="center">
<img alt="Cursors icon" src="data/icons/hicolor/scalable/apps/io.github.eucaue.cursors.svg" width="96" />
<h1>Cursors</h1>
<a href="https://github.com/eucaue/cursors">
  <img src="https://img.shields.io/badge/Flathub-coming%20soon-yellow" alt="Flathub" />
</a>
<a href="COPYING">
  <img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License" />
</a>
<a href="https://github.com/eucaue/cursors/releases">
  <img src="https://img.shields.io/badge/version-0.2.0-blue" alt="Version" />
</a>
<a href="#">
  <img src="https://img.shields.io/badge/GTK-4.12+-blue" alt="GTK" />
</a>
<a href="#">
  <img src="https://img.shields.io/badge/LibAdwaita-1.8+-blue" alt="LibAdwaita" />
</a>
<a href="#">
  <img src="https://img.shields.io/badge/python-3.11+-blue" alt="Python" />
</a>
<br><br>
<p>See every cursor of every installed theme.</p>
</div>

<div align="center">
<img alt="Cursors showing every cursor of a theme with its click point" src="screenshots/theme.png" style="max-width: 100%; height: auto;" />
</div>

<div align="center">
<a href="screenshots/showcase.mp4">
<img alt="Cursors showcase video" src="screenshots/showcase-poster.png" width="480" />
</a>
<br />
<sub><a href="screenshots/showcase.mp4">Watch the showcase</a> (78 seconds, with sound and captions)</sub>
</div>

## Features

- Browse every installed cursor theme in one gallery
- See every cursor of a theme, animated, with a dot on the exact click point
- Preview any size from 8 to 256 px
- Try a theme with your real pointer in the test area, without applying it
- Apply a theme from its page, or with your own command or script
- Search by name or ID, with `!term` to exclude and `/regex/` for regular expressions
- Keep favorites and a history of applied themes, opened themes and searches
- Reads Xcursor themes, the SVG format of GNOME 51 and Plasma 6.2, and Hyprcursor themes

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

The Flatpak reads `~/.local/share/icons` and system folders. If `~/.icons` is hidden, **Preferences** shows **Themes in ~/.icons** with a **Copy Command** row for this override. Run it once to also show themes from `~/.icons`:

```sh
flatpak override --user --filesystem=~/.icons:ro io.github.eucaue.cursors
```

Or with [Flatseal](https://flathub.org/apps/com.github.tchx84.Flatseal):

1. Open Flatseal and select **Cursors** in the sidebar.
2. In **Filesystem**, find **Other files** and click the add button.
3. Type `~/.icons:ro`.
4. Restart Cursors.

## Usage

The gallery lists every installed theme and counts the ones on screen. The button with the current theme's name and size jumps to that theme. Star a theme on its card or page and use **Favorites** to see only the starred ones.

Search matches names and IDs fuzzily, so `catpaw` finds `Cat Paw`. `!term` excludes themes. A leading `-` is literal text: `-White` finds names or IDs containing `-White`. Only `/regex/` terms are regular expressions, and an invalid one shows its error under the search field.

A theme page groups the cursors by use. Pick any size from 8 to 256 px; sizes the theme does not ship are scaled, so you can see how it holds up. Scalable themes are labelled and stay sharp at any size. From the page you can also copy the theme's name and hide the click points.

The **Test** tab turns your real pointer into the theme's cursors over links, text, disabled buttons, resize edges and more.

**History** (`Ctrl+H`) lists the themes you applied or opened and your recent searches. You can open an applied theme again at the size you used, repeat a search, or clear the list.

**Preferences** (`Ctrl+,`) has switches for click points and cursor animations, and a default cursor size for theme pages. **Show Welcome** in the main menu opens the first-run tips again.

## Applying a cursor theme

Open **Preferences** (`Ctrl+,`) to choose the apply method, then apply a theme from its page. **Current Command** previews the raw command template. For a custom script, the **Script Guide** lists arguments, environment variables and an example.

Methods: **Automatic**, **Custom command** and **Custom script**. Automatic maps the detected desktop to gsettings (GNOME, Cinnamon, MATE), KDE Plasma, Xfce or Hyprland. Sway and desktops without a mapping need a custom command or script.

Commands support the `{theme}` and `{size}` placeholders and receive `CURSORS_THEME` and `CURSORS_SIZE` environment variables. Custom scripts also receive the theme ID and size as arguments. Example custom command: `my-cursor-theme {theme} {size}`.

When Cursors runs as a Flatpak, applying a theme runs a command on the host and needs explicit permission:

```sh
flatpak override --user --talk-name=org.freedesktop.Flatpak io.github.eucaue.cursors
```

Inside the Flatpak, **Preferences** shows a **Flatpak** page with a **Copy Permission Command** row under **Host Commands** for this override when the permission is missing. Restart Cursors after running it.

**Warning:** `--talk-name=org.freedesktop.Flatpak` lets the Flatpak run commands on your host, including the configured custom command or script. Grant it only if you trust Cursors and the command or script you configure.

Without this permission, viewing and searching themes still work; applying reports an error with a pointer to **Preferences**.

On Hyprland, the automatic command runs `hyprctl setcursor` and needs a Hyprcursor-compatible theme. Legacy XCursor themes need a custom command that sets `XCURSOR_THEME` and `XCURSOR_SIZE` and reloads Hyprland.

Inside the Flatpak, custom script paths refer to host paths, not paths inside the sandbox.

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

Requirements: GTK 4.12+, LibAdwaita 1.8+, librsvg, PyGObject, pycairo and Python 3.11+.

```sh
# Fedora
sudo dnf install gtk4-devel libadwaita-devel meson gettext desktop-file-utils python3-gobject python3-cairo librsvg2
```

```sh
# Ubuntu / Debian
sudo apt install libgtk-4-dev libadwaita-1-dev meson gettext desktop-file-utils python3-gi python3-gi-cairo gir1.2-adw-1 gir1.2-rsvg-2.0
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

Flathub uses the release manifest generated by `just flathub-manifest <tag>`, which swaps the dev manifest's `type: dir` source for a git source.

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
