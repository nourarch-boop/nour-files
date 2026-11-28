#!/usr/bin/env bash
# Nour Files — install for this user on Nobara OS / Fedora / Linux (run by the Setup.run).
#   install-nobara.sh              install (or update in place)
#   install-nobara.sh --uninstall  remove the app, keep favorites and settings
#   install-nobara.sh --purge      remove the app, its favorites and settings
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(cat "$SRC/VERSION" 2>/dev/null || echo 1.0)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_HOME="$DATA/NourFiles/app"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$DATA/applications"
ICONS="$DATA/icons/hicolor"
SIZES="16 24 32 48 64 128 256 512"

refresh() {
    update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
    gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
    kbuildsycoca6 >/dev/null 2>&1 || kbuildsycoca5 >/dev/null 2>&1 || true
}

remove_app() {
    rm -rf "$APP_HOME"
    if [ -L "$BIN_DIR/nour-files" ] || grep -qs "NourFiles" "$BIN_DIR/nour-files"; then rm -f "$BIN_DIR/nour-files"; fi
    rm -f "$DESKTOP_DIR/nour-files.desktop"
    for s in $SIZES; do rm -f "$ICONS/${s}x${s}/apps/nour-files.png"; done
}

case "${1:-}" in
    --uninstall|--purge)
        echo "Removing Nour Files…"
        remove_app
        if [ "$1" = "--purge" ]; then
            rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/nour-files" "${XDG_CACHE_HOME:-$HOME/.cache}/nour-files"
            echo "Favorites and settings removed too."
        else
            echo "Your favorites and settings are kept in ~/.config/nour-files"
        fi
        rmdir "$DATA/NourFiles" 2>/dev/null || true
        refresh
        echo "✓ Nour Files removed."
        exit 0 ;;
    ""|--install) ;;
    *) echo "Unknown option: $1   (use --uninstall or --purge)" >&2; exit 2 ;;
esac

if [ "$(uname -m)" != "x86_64" ]; then
    echo "This Nour Files build is for 64-bit Intel/AMD PCs (x86_64); this PC is $(uname -m)." >&2
    exit 1
fi
GLIBC="$(ldd --version 2>/dev/null | head -1 | grep -oE '[0-9]+\.[0-9]+$' || echo 0)"
if [ "$(printf '%s\n2.34\n' "$GLIBC" | sort -V | head -1)" != "2.34" ]; then
    echo "Note: this Linux looks older than Nour Files needs (glibc $GLIBC, needs 2.34 or newer)." >&2
fi

notify() {  # a desktop message when started by a double-click (no terminal to read)
    if [ ! -t 1 ] && command -v notify-send >/dev/null 2>&1; then
        notify-send -a "Nour Files" -i "${3:-system-software-install}" "$1" "$2" >/dev/null 2>&1 || true
    fi
}

echo "================================================================"
echo "  Nour Files V$VERSION — Nobara OS"
echo "================================================================"
mkdir -p "$DATA/NourFiles" "$BIN_DIR" "$DESKTOP_DIR"

# swap the new app in (same disk, so this is quick); the old one is removed afterwards
rm -rf "$APP_HOME.old"
[ -d "$APP_HOME" ] && mv "$APP_HOME" "$APP_HOME.old"
if ! mv "$SRC" "$APP_HOME" 2>/dev/null; then
    cp -a "$SRC" "$APP_HOME"
fi
rm -rf "$APP_HOME.old"
rm -f "$APP_HOME/install-nobara.sh.tmp"

ln -sfn "$APP_HOME/nour-files" "$BIN_DIR/nour-files"
for s in $SIZES; do
    install -Dm644 "$APP_HOME/app/nourfiles/assets/icons/nour-files-$s.png" "$ICONS/${s}x${s}/apps/nour-files.png"
done
cat > "$DESKTOP_DIR/nour-files.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Nour Files
GenericName=Files, favorites and previews
Comment=Your folders and favorite places with big previews, in the Nour look
Exec="$APP_HOME/nour-files" %F
TryExec=$APP_HOME/nour-files
Icon=nour-files
Terminal=false
Categories=Utility;FileTools;System;
Keywords=files;folders;favorites;preview;unzip;rar;zip;pdf;nour;richmind;
StartupNotify=true
StartupWMClass=nour-files
EOF
chmod 644 "$DESKTOP_DIR/nour-files.desktop"
refresh

notify "Nour Files V$VERSION is installed" "Find it in the app launcher: Nour Files." "$ICONS/256x256/apps/nour-files.png"
echo
echo "✓ Nour Files V$VERSION is installed."
echo "  Open it from the app launcher: Nour Files (globe icon)."
echo "  Or type:  nour-files"
echo "  App folder:  $APP_HOME"
echo "  Favorites and settings:  ~/.config/nour-files"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo "  (The nour-files command works after you log out and in again: ~/.local/bin is new.)" ;;
esac
