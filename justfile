default:
    @just --list

# Build the flatpak application
build:
    flatpak-builder --ccache --jobs=4 --force-clean --repo=repo _build io.github.eucaue.Cursors.json

# Install the flatpak application and its locale extension
install: build
    flatpak install --user -y --reinstall ./repo io.github.eucaue.Cursors
    flatpak install --user -y --reinstall ./repo io.github.eucaue.Cursors.Locale

# Run the installed flatpak application
run:
    flatpak run io.github.eucaue.Cursors

# Run without reinstalling (via flatpak-builder --run)
run-fast:
    flatpak-builder --run _build io.github.eucaue.Cursors.json cursors

# Run without reinstalling in Brazilian Portuguese
run-fast-pt:
    flatpak-builder --run _build io.github.eucaue.Cursors.json env LANGUAGE=pt_BR cursors

# Build and install natively into _native
build-native:
    meson setup build --prefix="{{justfile_directory()}}/_native" --reconfigure 2>/dev/null || meson setup build --prefix="{{justfile_directory()}}/_native"
    meson install -C build

# Run the native build
run-native: build-native
    "{{justfile_directory()}}/_native/bin/cursors"

# Run unit tests
# Needs: uv venv --system-site-packages .venv && uv pip install --python .venv/bin/python pytest ruff
test:
    .venv/bin/pytest

# Lint Python sources
lint:
    .venv/bin/ruff check src tests
