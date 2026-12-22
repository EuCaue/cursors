#!/bin/sh
# Builds dist/Cursors-<arch>.AppImage inside Ubuntu 26.04, so it runs on
# hosts with glibc at least as new as that release's.
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ARCH=$(uname -m)

if [ -z "${container:-}" ] && [ ! -f /.dockerenv ] && [ ! -f /run/.containerenv ]; then
    exec podman run --rm -v "$ROOT:/src:z" -w /src docker.io/library/ubuntu:26.04 packaging/appimage/build.sh
fi

if ! grep -qs 'VERSION_ID="26.04"' /etc/os-release || ! grep -qs '^ID=ubuntu' /etc/os-release; then
    echo "build.sh must run inside Ubuntu 26.04" >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    meson gettext desktop-file-utils appstream file curl ca-certificates \
    python3 python3-gi python3-gi-cairo libgtk-4-dev libadwaita-1-dev \
    gir1.2-adw-1 gir1.2-gtk-4.0 gir1.2-rsvg-2.0 >/dev/null

WORK=$(mktemp -d)
APPDIR=$WORK/AppDir
meson setup "$WORK/build" --prefix=/usr >/dev/null
meson install -C "$WORK/build" --destdir "$APPDIR" >/dev/null

PY=$(python3 -c 'import sys; print(f"python{sys.version_info.major}.{sys.version_info.minor}")')
LIBDIR=/usr/lib/$ARCH-linux-gnu

cp -L "/usr/bin/$PY" "$APPDIR/usr/bin/python3"
mkdir -p "$APPDIR/usr/lib/python3/dist-packages" "$APPDIR/usr/lib/girepository-1.0" \
    "$APPDIR/usr/share/glib-2.0/schemas"
cp -a "/usr/lib/$PY" "$APPDIR/usr/lib/"
rm -rf "$APPDIR/usr/lib/$PY"/test "$APPDIR/usr/lib/$PY"/idlelib "$APPDIR/usr/lib/$PY"/tkinter \
    "$APPDIR/usr/lib/$PY"/ensurepip "$APPDIR/usr/lib/$PY"/config-*
find "$APPDIR/usr/lib/$PY" -name __pycache__ -prune -exec rm -rf {} +
cp -a /usr/lib/python3/dist-packages/gi /usr/lib/python3/dist-packages/cairo \
    "$APPDIR/usr/lib/python3/dist-packages/"
cp "$LIBDIR"/girepository-1.0/*.typelib "$APPDIR/usr/lib/girepository-1.0/"
cp /usr/share/glib-2.0/schemas/org.gtk.gtk4.*.xml "$APPDIR/usr/share/glib-2.0/schemas/"
glib-compile-schemas "$APPDIR/usr/share/glib-2.0/schemas"

# meson wrote absolute /usr paths; the AppImage mounts somewhere else.
sed -i \
    -e "1s|.*|#!/usr/bin/env python3|" \
    -e "s|^pkgdatadir = .*|pkgdatadir = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'share', 'cursors')|" \
    -e "s|^localedir = .*|localedir = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'share', 'locale')|" \
    "$APPDIR/usr/bin/cursors"

cp "$ROOT/packaging/appimage/AppRun" "$APPDIR/AppRun"

LINUXDEPLOY=1-alpha-20251107-1
case $ARCH in
    x86_64) SHA256=c20cd71e3a4e3b80c3483cef793cda3f4e990aca14014d23c544ca3ce1270b4d ;;
    aarch64) SHA256=620095110d693282b8ebeb244a95b5e911cf8f65f76c88b4b47d16ae6346fcff ;;
    *) echo "unsupported architecture: $ARCH" >&2; exit 1 ;;
esac
curl -fsSL -o "$WORK/linuxdeploy" \
    "https://github.com/linuxdeploy/linuxdeploy/releases/download/$LINUXDEPLOY/linuxdeploy-$ARCH.AppImage"
echo "$SHA256  $WORK/linuxdeploy" | sha256sum -c -
chmod +x "$WORK/linuxdeploy"

set --
for lib in libgtk-4.so.1 libadwaita-1.so.0 libgirepository-2.0.so.0 libgraphene-1.0.so.0 \
    librsvg-2.so.2; do
    set -- "$@" --library "$LIBDIR/$lib"
done
for so in "$APPDIR"/usr/lib/python3/dist-packages/gi/*.so \
    "$APPDIR"/usr/lib/python3/dist-packages/cairo/*.so "$APPDIR/usr/lib/$PY"/lib-dynload/*.so; do
    set -- "$@" --deploy-deps-only "$so"
done

mkdir -p "$ROOT/dist"
cd "$WORK"
APPIMAGE_EXTRACT_AND_RUN=1 LDAI_OUTPUT="$ROOT/dist/Cursors-$ARCH.AppImage" ./linuxdeploy \
    --appdir "$APPDIR" \
    --executable "$APPDIR/usr/bin/python3" \
    --desktop-file "$APPDIR/usr/share/applications/io.github.eucaue.cursors.desktop" \
    --icon-file "$APPDIR/usr/share/icons/hicolor/scalable/apps/io.github.eucaue.cursors.svg" \
    "$@" \
    --output appimage
