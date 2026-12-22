#!/usr/bin/env bash
#
# Build Stamina with Meson and run it natively (without Flatpak), using the
# system GTK 4, libadwaita and PyGObject. Everything is installed into
# .native/install inside the project, so no root access is needed.
#
# Usage: ./run-raw.sh [arguments passed to stamina]

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$ROOT_DIR/.native/build"
INSTALL_DIR="$ROOT_DIR/.native/install"

for tool in meson ninja python3; do
    if ! command -v "$tool" >/dev/null; then
        echo "error: '$tool' is not installed" >&2
        exit 1
    fi
done

if ! python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' 2>/dev/null; then
    echo "error: PyGObject with GTK 4 and libadwaita is required" \
         "(e.g. python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1)" >&2
    exit 1
fi

if [[ ! -d "$BUILD_DIR" ]]; then
    meson setup "$BUILD_DIR" "$ROOT_DIR" --prefix="$INSTALL_DIR"
fi

meson install -C "$BUILD_DIR" --quiet

export PATH="$INSTALL_DIR/bin:$PATH"
export XDG_DATA_DIRS="$INSTALL_DIR/share${XDG_DATA_DIRS:+:$XDG_DATA_DIRS}"
exec "$INSTALL_DIR/bin/stamina" "$@"
