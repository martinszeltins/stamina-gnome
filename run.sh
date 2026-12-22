#!/usr/bin/env bash
#
# Build Stamina as a Flatpak, install it for the current user, export a
# distributable bundle to dist/Stamina.flatpak and start the app.
#
# Usage: ./run.sh [--no-run]

set -euo pipefail

APP_ID="io.github.stamina.Stamina"
FLATHUB_URL="https://dl.flathub.org/repo/flathub.flatpakrepo"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="$ROOT_DIR/build-aux/flatpak/$APP_ID.json"
WORK_DIR="$ROOT_DIR/.flatpak"
BUNDLE="$ROOT_DIR/dist/Stamina.flatpak"

run_app=true
if [[ "${1:-}" == "--no-run" ]]; then
    run_app=false
fi

for tool in flatpak flatpak-builder; do
    if ! command -v "$tool" >/dev/null; then
        echo "error: '$tool' is not installed" >&2
        exit 1
    fi
done

echo "==> Making sure Flathub is available"
flatpak remote-add --user --if-not-exists flathub "$FLATHUB_URL"

echo "==> Building and installing $APP_ID"
flatpak-builder \
    --user \
    --install \
    --force-clean \
    --install-deps-from=flathub \
    --state-dir="$WORK_DIR/state" \
    --repo="$WORK_DIR/repo" \
    "$WORK_DIR/build" \
    "$MANIFEST"

echo "==> Exporting bundle to ${BUNDLE#"$ROOT_DIR"/}"
mkdir -p "$(dirname "$BUNDLE")"
flatpak build-bundle \
    --runtime-repo="$FLATHUB_URL" \
    "$WORK_DIR/repo" \
    "$BUNDLE" \
    "$APP_ID"

if $run_app; then
    echo "==> Running $APP_ID"
    exec flatpak run --user "$APP_ID"
fi
