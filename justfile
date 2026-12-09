default:
    @just --list

# Build the flatpak application
build:
    flatpak-builder --ccache --jobs=4 --force-clean --repo=repo _build io.github.eucaue.cursors.json

# Install the flatpak application and its locale extension
install: build
    flatpak install --user -y --reinstall ./repo io.github.eucaue.cursors
    flatpak install --user -y --reinstall ./repo io.github.eucaue.cursors.Locale

# Run the installed flatpak application
run:
    flatpak run io.github.eucaue.cursors

# Run without reinstalling (via flatpak-builder --run)
run-fast:
    flatpak-builder --run _build io.github.eucaue.cursors.json cursors

# Run without reinstalling in Brazilian Portuguese
run-fast-pt:
    flatpak-builder --run _build io.github.eucaue.cursors.json env LANGUAGE=pt_BR cursors

# Build and install natively into _native
build-native:
    meson setup build --prefix="{{justfile_directory()}}/_native" --reconfigure 2>/dev/null || meson setup build --prefix="{{justfile_directory()}}/_native"
    meson install -C build

# Run the native build
run-native: build-native
    "{{justfile_directory()}}/_native/bin/cursors"

# Run unit tests
test:
    uv run --locked pytest

# Lint and typecheck Python sources
lint:
    uv run --locked ruff check .
    uv run --locked pyright

# Lint the Flatpak manifest with the Flathub linter
lint-manifest manifest="io.github.eucaue.cursors.json":
    #!/usr/bin/env bash
    set -eu
    work=$(mktemp -d)
    trap 'podman unshare rm -rf "$work"' EXIT
    cp "{{manifest}}" "$work/io.github.eucaue.cursors.json"
    podman run --rm -v "$work:/work:U,z" -w /work ghcr.io/flathub-infra/flatpak-builder-lint:unprivileged manifest io.github.eucaue.cursors.json

# Lint the exported repo with the Flathub linter (run after build)
# appstream-external-screenshot-url only shows locally: Flathub mirrors screenshots
lint-repo:
    podman run --rm -v "{{justfile_directory()}}/repo:/repo:ro,z" ghcr.io/flathub-infra/flatpak-builder-lint:unprivileged repo /repo

# Write the Flathub manifest for a pushed release tag (e.g. just flathub-manifest v0.1.0)
flathub-manifest tag:
    git ls-remote --exit-code --tags origin "refs/tags/{{tag}}" > /dev/null
    mkdir -p dist/flathub
    jq --indent 4 --arg tag "{{tag}}" --arg commit "$(git rev-list -n1 '{{tag}}')" \
        '(.modules[] | select(.name == "cursors") | .sources) = [{"type": "git", "url": "https://github.com/eucaue/cursors.git", "tag": $tag, "commit": $commit}]' \
        io.github.eucaue.cursors.json > dist/flathub/io.github.eucaue.cursors.json

# Build the AppImage into dist/
appimage:
    packaging/appimage/build.sh

# Remove build output
clean:
    rm -rf _build build _native repo dist .flatpak-builder
