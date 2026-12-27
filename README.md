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

Download the package for your system from the [latest release](https://github.com/eucaue/cursors/releases/latest), then:

```sh
# Flatpak
flatpak install cursors.flatpak

# Fedora
sudo dnf install ./cursors-*.rpm

# Ubuntu / Debian
sudo apt install ./cursors_*.deb

# AppImage (built on Ubuntu 26.04, needs a system at least as new)
chmod +x Cursors-x86_64.AppImage && ./Cursors-x86_64.AppImage
```

### Themes in `~/.icons` with the Flatpak

The Flatpak reads `~/.local/share/icons` and the system folders. To also show themes from `~/.icons`, run this once and restart Cursors:

```sh
flatpak override --user --filesystem=~/.icons:ro io.github.eucaue.cursors
```

In [Flatseal](https://flathub.org/apps/com.github.tchx84.Flatseal), the same thing is adding `~/.icons:ro` under **Filesystem > Other files**.

## Search

Search matches names and IDs fuzzily, so `catpaw` finds `Cat Paw`. `!term` excludes themes. A leading `-` is literal text: `-White` finds names or IDs containing `-White`. Only `/regex/` terms are regular expressions.

## Applying a cursor theme

Choose the apply method in **Preferences** (`Ctrl+,`), then apply a theme from its page.

- **Automatic** maps the detected desktop to gsettings (GNOME, Cinnamon, MATE), KDE Plasma, Xfce or Hyprland. Sway and desktops without a mapping need one of the other two.
- **Custom command** runs your command with the `{theme}` and `{size}` placeholders filled in, for example `my-cursor-theme {theme} {size}`.
- **Custom script** runs your script with the theme ID and size as arguments. The **Script Guide** in Preferences has an example.

Commands and scripts also receive the `CURSORS_THEME` and `CURSORS_SIZE` environment variables.

On Hyprland, the automatic command runs `hyprctl setcursor` and needs a Hyprcursor-compatible theme. Legacy XCursor themes need a custom command that sets `XCURSOR_THEME` and `XCURSOR_SIZE` and reloads Hyprland.

### With the Flatpak

Applying a theme runs a command on the host, so the Flatpak needs this permission. Restart Cursors after running it:

```sh
flatpak override --user --talk-name=org.freedesktop.Flatpak io.github.eucaue.cursors
```

**Warning:** this lets the Flatpak run commands on your host, including the custom command or script you configure. Grant it only if you trust both. Custom script paths refer to host paths, not paths inside the sandbox.

## Building

With Flatpak, using [`just`](https://just.systems):

```sh
flatpak install flathub org.gnome.Sdk//51 org.gnome.Platform//51
just install && just run
```

<details>
<summary>Without <code>just</code></summary>

```sh
flatpak-builder --user --install --force-clean _build io.github.eucaue.cursors.json
flatpak run io.github.eucaue.cursors
```

</details>

<details>
<summary>Natively</summary>

Requirements: GTK 4.12+, LibAdwaita 1.8+, librsvg, PyGObject, pycairo and Python 3.11+.

```sh
# Fedora
sudo dnf install gtk4-devel libadwaita-devel meson gettext desktop-file-utils python3-gobject python3-cairo librsvg2

# Ubuntu / Debian
sudo apt install libgtk-4-dev libadwaita-1-dev meson gettext desktop-file-utils python3-gi python3-gi-cairo gir1.2-adw-1 gir1.2-rsvg-2.0
```

Then `just run-native`, or by hand:

```sh
meson setup build
meson compile -C build
sudo meson install -C build
cursors
```

</details>

<details>
<summary>AppImage and Flathub manifest</summary>

`just appimage` builds the AppImage inside an Ubuntu 26.04 container, so it needs `podman`.

`just flathub-manifest <tag>` generates the release manifest Flathub uses. It swaps the dev manifest's `type: dir` source for a git source.

</details>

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
