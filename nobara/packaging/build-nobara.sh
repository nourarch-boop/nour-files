#!/usr/bin/env bash
# Builds the one-file Nobara installer:  nobara/dist/Nour-Files-V<version>-Nobara-x86_64-Setup.run
#
# The file carries the app, its own Python 3.12 (python-build-standalone) and every library
# (PySide6 / Qt 6.12, PyMuPDF), so installing needs no internet, no password and no Python on the PC.
# Runs on Linux (GitHub Actions) or on a Mac; every download is checked against a pinned sha256.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NOBARA="$(dirname "$HERE")"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$NOBARA/nourfiles/__init__.py")"
NAME="Nour-Files-V$VERSION-Nobara-x86_64"
WORK="${WORK:-$NOBARA/build}"
DIST="${DIST:-$NOBARA/dist}"
CACHE="${CACHE:-$HOME/.cache/nour-files-build}"

PBS_TAG="20261124"
PBS_FILE="cpython-3.12.16+$PBS_TAG-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/${PBS_FILE//+/%2B}"
PBS_SHA256="7e1adaea26c959d13aa1120be1ae62a1ea1bb52adcb382679fffe9217e22adff"

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

HOSTPY="${HOSTPY:-}"
if [ -z "$HOSTPY" ]; then
    for c in python3.12 python3; do command -v "$c" >/dev/null && { HOSTPY="$(command -v "$c")"; break; }; done
fi
[ -n "$HOSTPY" ] || { echo "Needs python3 with pip to fetch the libraries" >&2; exit 1; }

echo "== Nour Files V$VERSION for Nobara: $NAME-Setup.run"
rm -rf "$WORK"
mkdir -p "$WORK/stage/NourFiles" "$DIST" "$CACHE"
STAGE="$WORK/stage/NourFiles"

# 1. Python 3.12 for Linux
if [ ! -f "$CACHE/$PBS_FILE" ] || [ "$(sha256 "$CACHE/$PBS_FILE")" != "$PBS_SHA256" ]; then
    echo "-> downloading Python ($PBS_FILE)"
    curl -fL --retry 3 -o "$CACHE/$PBS_FILE" "$PBS_URL"
fi
[ "$(sha256 "$CACHE/$PBS_FILE")" = "$PBS_SHA256" ] || { echo "Python download does not match its checksum" >&2; exit 1; }
tar -xzf "$CACHE/$PBS_FILE" -C "$STAGE"
SITE="$STAGE/python/lib/python3.12/site-packages"

# 2. the libraries (Linux wheels, pinned by hash)
echo "-> adding PySide6 and PyMuPDF"
"$HOSTPY" -m pip install --quiet --disable-pip-version-check --no-deps --only-binary=:all: \
    --platform manylinux_2_34_x86_64 --platform manylinux_2_28_x86_64 --python-version 3.12 --implementation cp \
    --target "$SITE" --upgrade --require-hashes -r "$HERE/requirements-lock.txt" --cache-dir "$CACHE/pip"

# 3. leave out what Nour Files never uses (keeps the file smaller)
echo "-> trimming"
rm -rf "$STAGE/python/lib/python3.12/test" "$STAGE/python/lib/python3.12/idlelib" \
       "$STAGE/python/lib/python3.12/tkinter" "$STAGE/python/lib/python3.12/turtledemo" \
       "$STAGE/python/lib/python3.12/ensurepip" "$STAGE/python/lib/"tcl* "$STAGE/python/lib/"tk* \
       "$STAGE/python/lib/"itcl* "$STAGE/python/lib/"thread* "$STAGE/python/include" "$STAGE/python/share/man"
Q="$SITE/PySide6"
rm -rf "$Q/examples" "$Q/include" "$Q/typesystems" "$Q/glue" "$Q/scripts" "$Q/doc" "$Q/Qt/qml" \
       "$Q/Qt/libexec/QtWebEngineProcess" "$Q/Qt/resources" "$Q/Qt/translations/qtwebengine"* \
       "$Q/assistant" "$Q/designer" "$Q/linguist" "$Q/lupdate" "$Q/lrelease" "$Q/qmlls" "$Q/qmllint" "$Q/qmlformat" \
       "$Q/balsam" "$Q/balsamui" "$Q/qsb" "$Q/svgtoqml" "$Q/Qt/plugins/designer" "$Q/Qt/plugins/qmltooling" \
       "$Q/Qt/plugins/sceneparsers" "$Q/Qt/plugins/assetimporters" "$Q/Qt/plugins/geometryloaders" \
       "$Q/Qt/plugins/renderers" "$Q/Qt/plugins/renderplugins" "$Q/Qt/plugins/position" "$Q/Qt/plugins/sensors" \
       "$Q/Qt/plugins/texttospeech" "$Q/Qt/plugins/canbus" "$Q/Qt/plugins/geoservices" "$Q/Qt/plugins/webview"
# Qt modules for 3D, web pages, charts, maps, sensors… (bindings and libraries)
for mod in 3DAnimation 3DCore 3DExtras 3DInput 3DLogic 3DRender 3DQuickScene2D Quick3D Quick3DRuntimeRender \
           Quick3DUtils Quick3DAssetImport Quick3DParticles Quick3DPhysics Quick3DXr WebEngineCore WebEngineWidgets \
           WebEngineQuick WebView WebChannel WebSockets HttpServer Charts ChartsQml DataVisualization DataVisualizationQml \
           Graphs GraphsWidgets Location Positioning PositioningQuick Bluetooth Nfc Sensors SensorsQuick SerialPort \
           SerialBus RemoteObjects Scxml ScxmlQml StateMachine StateMachineQml TextToSpeech SpatialAudio Designer \
           DesignerComponents Help UiTools QuickTest Sql Pdf PdfWidgets PdfQuick VirtualKeyboard Lottie; do
    rm -f "$Q/Qt$mod".abi3.so "$Q/Qt$mod".pyi "$Q/Qt/lib/libQt6$mod".so*
done
# Qt Quick styles and tools (Nour Files is a Qt Widgets app), pip, and command-line wrappers
rm -f "$Q/Qt/lib/libQt6QuickControls2"* "$Q/Qt/lib/libQt6QuickDialogs2"* "$Q/Qt/lib/libQt6QuickTemplates2"* \
      "$Q/Qt/lib/libQt6LabsStyleKit"* "$Q/Qt/lib/libQt6QmlCompiler"* "$Q/QtQuickControls2".abi3.so "$Q/QtLabsStyleKit".abi3.so
rm -rf "$SITE/bin" "$SITE"/pip "$SITE"/pip-*.dist-info "$STAGE/python/bin/pip"*
find "$SITE" -name "*.pyi" -delete
find "$STAGE" -name "__pycache__" -type d -prune -exec rm -rf {} +
# on Linux: drop the Qt parts that need a module left out above (they could never load)
if [ "$(uname -s)" = "Linux" ] && command -v ldd >/dev/null; then
    for pass in 1 2 3; do
        removed=0
        while IFS= read -r f; do
            if ldd "$f" 2>/dev/null | grep -qE "libQt6[A-Za-z0-9]*\.so[.0-9]* => not found"; then
                rm -f "$f"; removed=$((removed + 1))
            fi
        done < <(find "$Q" \( -name "*.so" -o -name "*.so.*" \) -type f)
        find "$Q" -xtype l -delete
        [ "$removed" -eq 0 ] && break
        echo "   left out $removed Qt parts that need modules Nour Files does not use"
    done
fi
# wheels hold libfoo.so, libfoo.so.6 and libfoo.so.6.1 as three copies: keep one, link the others
"$HOSTPY" -I - "$SITE" <<'PY'
import collections, hashlib, os, sys
saved = 0
for folder, _, names in os.walk(sys.argv[1]):
    groups = collections.defaultdict(list)
    for n in names:
        p = os.path.join(folder, n)
        if ".so" in n and os.path.isfile(p) and not os.path.islink(p):
            with open(p, "rb") as fh:
                groups[(os.path.getsize(p), hashlib.sha256(fh.read()).hexdigest())].append(n)
    for same in groups.values():
        keep = max(same, key=len)
        for n in same:
            if n != keep:
                p = os.path.join(folder, n)
                saved += os.path.getsize(p)
                os.remove(p)
                os.symlink(keep, p)
print(f"   linked duplicate libraries: {saved / 1e6:.0f} MB saved")
PY

# 4. the app
echo "-> adding the app"
mkdir -p "$STAGE/app"
cp "$NOBARA/run.py" "$STAGE/app/"
cp -R "$NOBARA/nourfiles" "$STAGE/app/nourfiles"
find "$STAGE/app" \( -name "__pycache__" -o -name ".DS_Store" -o -name "._*" \) -prune -exec rm -rf {} +
cp "$HERE/install-nobara.sh" "$STAGE/install-nobara.sh"
cp "$NOBARA/INSTALL ON NOBARA.txt" "$STAGE/"
cat > "$STAGE/nour-files" <<'EOF'
#!/usr/bin/env bash
# Nour Files launcher: the app's own Python, isolated from any other Python on this PC.
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
exec "$HERE/python/bin/python3" -I -X utf8 "$HERE/app/run.py" "$@"
EOF
chmod +x "$STAGE/nour-files" "$STAGE/install-nobara.sh"
echo "$VERSION" > "$STAGE/VERSION"

# 5. ready-made .pyc files when this machine can run the Linux Python (faster first start)
if "$STAGE/python/bin/python3" -c "pass" 2>/dev/null; then
    "$STAGE/python/bin/python3" -I -m compileall -q -j 0 "$STAGE/app" "$STAGE/python/lib/python3.12" >/dev/null || true
fi

# 6. pack: payload + self-extracting header = one file
echo "-> packing"
PAYLOAD="$WORK/payload.tar.gz"
if [ "$(uname -s)" = "Darwin" ]; then
    ( cd "$WORK/stage" && COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs --uid 0 --gid 0 -czf "$PAYLOAD" NourFiles )
else
    ( cd "$WORK/stage" && tar --owner=0 --group=0 --numeric-owner -czf "$PAYLOAD" NourFiles )
fi
RUN="$DIST/$NAME-Setup.run"
cat > "$RUN" <<EOF
#!/usr/bin/env bash
# Nour Files V$VERSION — installer for Nobara OS (also Fedora and other Linux, 64-bit Intel/AMD).
# One file: the app, its own Python and every library. No internet, no password needed.
#   ./$NAME-Setup.run              install for this user
#   ./$NAME-Setup.run --uninstall  remove the app (keeps favorites and settings)
#   ./$NAME-Setup.run --purge      remove the app, its favorites and settings
set -euo pipefail
BASE="\${XDG_DATA_HOME:-\$HOME/.local/share}/NourFiles"
mkdir -p "\$BASE"
TMP="\$(mktemp -d "\$BASE/.setup-XXXXXX")"
trap 'rm -rf "\$TMP"' EXIT HUP INT TERM
if [ -z "\${1:-}" ] && [ ! -t 1 ] && command -v notify-send >/dev/null 2>&1; then
    notify-send -a "Nour Files" -i system-software-install "Installing Nour Files V$VERSION…" \
        "This takes about half a minute." >/dev/null 2>&1 || true
fi
echo "Unpacking Nour Files V$VERSION…"
LINE="\$(awk '/^__NOUR_FILES_PAYLOAD_BELOW__\$/ {print NR + 1; exit}' "\$0")"
tail -n +"\$LINE" "\$0" | tar -xz -C "\$TMP"
bash "\$TMP/NourFiles/install-nobara.sh" "\$@"
exit 0
__NOUR_FILES_PAYLOAD_BELOW__
EOF
cat "$PAYLOAD" >> "$RUN"
chmod +x "$RUN"
( cd "$DIST" && for f in "$NAME-Setup.run"; do printf '%s  %s\n' "$(sha256 "$f")" "$f"; done > SHA256SUMS.txt )
cp "$NOBARA/INSTALL ON NOBARA.txt" "$DIST/"
du -sh "$STAGE" | sed 's/^/   unpacked: /'
ls -lh "$RUN" | awk '{print "   installer: " $5 "  " $9}'
echo "== done"
