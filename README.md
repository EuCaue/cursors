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

- Every installed cursor theme in one gallery, with search and favorites
- Every cursor of a theme, animated, with its click point
- Any size from 8 to 256 px
- A test area that uses your real pointer
- Apply a theme without leaving the app
- Xcursor, SVG (GNOME 51, Plasma 6.2) and Hyprcursor themes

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

## Applying a theme

Open a theme and click **Apply**. The automatic method covers GNOME, Cinnamon, MATE, KDE Plasma, Xfce and Hyprland. On other desktops, set your own command or script in **Preferences**.

<details>
<summary>Flatpak: allow applying</summary>

Applying runs a command on the host, so the Flatpak needs this permission. Restart Cursors after running it:

```sh
flatpak override --user --talk-name=org.freedesktop.Flatpak io.github.eucaue.cursors
```

**Warning:** this lets the Flatpak run commands on your host, including your custom command or script.

</details>

<details>
<summary>Custom commands, scripts and Hyprland</summary>

A custom command can use `{theme}` and `{size}`, for example `my-cursor-theme {theme} {size}`. A custom script gets the theme ID and size as arguments. Both receive `CURSORS_THEME` and `CURSORS_SIZE`. In the Flatpak, script paths are host paths.

On Hyprland, the automatic method runs `hyprctl setcursor` and needs a Hyprcursor theme. For XCursor themes, use a custom command that sets `XCURSOR_THEME` and `XCURSOR_SIZE` and reloads Hyprland.

</details>

## Search

`catpaw` finds `Cat Paw`, `!grey` excludes, and `/white$/` is a regular expression.

## Building

```sh
flatpak install flathub org.gnome.Sdk//51 org.gnome.Platform//51
just install && just run
```

<details>
<summary>Without Flatpak</summary>

Needs GTK 4.12+, LibAdwaita 1.8+, librsvg, PyGObject, pycairo and Python 3.11+.

```sh
# Fedora
sudo dnf install gtk4-devel libadwaita-devel meson gettext desktop-file-utils python3-gobject python3-cairo librsvg2

# Ubuntu / Debian
sudo apt install libgtk-4-dev libadwaita-1-dev meson gettext desktop-file-utils python3-gi python3-gi-cairo gir1.2-adw-1 gir1.2-rsvg-2.0

just run-native
```

</details>

## Contributing

Issues and pull requests are welcome. `uv sync --group dev` sets up the environment, then `just test` runs the tests and `just lint` runs Ruff and Pyright.

## License

GPL-3.0-or-later
