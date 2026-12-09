# Cursors

View installed cursor themes on Linux: every cursor at any size, with animations, click points and a test area for the real pointer.

![Cursors of a theme](screenshots/theme.png)

## Install

Download the Flatpak, RPM, DEB or AppImage from the [releases](https://github.com/eucaue/cursors/releases).

### Themes in `~/.icons` with the Flatpak

The Flatpak reads `~/.local/share/icons` and the system folders. To also show themes from `~/.icons`, allow it once:

```sh
flatpak override --user --filesystem=~/.icons:ro io.github.eucaue.Cursors
```

## Build

Needs meson, GTK 4.10 or newer, libadwaita 1.8 or newer and PyGObject.

```sh
just build-native && ./_native/bin/cursors
```

Flatpak:

```sh
just install && just run
```

AppImage, built in a container with podman:

```sh
just appimage
```

## Develop

```sh
uv sync
just lint
just test
```
