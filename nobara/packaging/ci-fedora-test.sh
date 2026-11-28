#!/usr/bin/env bash
# Runs inside a clean Fedora container (Nobara is built on Fedora): installs the Setup.run as a normal user,
# runs the app's self-test, takes a real X11 picture, then uninstalls. Results go to ci-out/.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
ROOT="$PWD"
OUT="$ROOT/ci-out"
mkdir -p "$OUT"
RUN="$(ls "$ROOT"/nobara/dist/*-Setup.run | head -1)"

echo "== desktop libraries a Nobara KDE PC already has"
dnf -y -q install fontconfig google-noto-sans-fonts dejavu-sans-fonts libxkbcommon libxkbcommon-x11 mesa-libEGL \
    mesa-libGL libglvnd-glx libglvnd-egl libglvnd-opengl xcb-util-cursor xcb-util-image xcb-util-keysyms \
    xcb-util-renderutil xcb-util-wm libXrender libXrandr libXi libSM libICE glib2 dbus-libs libarchive xorg-x11-server-Xvfb \
    xdg-utils findutils procps-ng python3 libwayland-client libwayland-cursor libwayland-egl pulseaudio-libs \
    alsa-lib which file >/dev/null

useradd -m tester 2>/dev/null || true
cp "$RUN" /home/tester/
chown tester: /home/tester/*.run
SETUP="/home/tester/$(basename "$RUN")"

# sample RAR files from libarchive's own test suite (RAR5, and RAR4 with non-English names)
for n in test_read_format_rar5_stored test_read_format_rar_unicode; do
    curl -fsSL -o "/tmp/$n.rar.uu" "https://raw.githubusercontent.com/libarchive/libarchive/master/libarchive/test/$n.rar.uu"
    python3 -I -c "
import binascii
out = bytearray(); on = False
for line in open('/tmp/$n.rar.uu', 'rb'):
    if line.startswith(b'begin '): on = True; continue
    if line.strip() == b'end': break
    if on and line.strip(): out += binascii.a2b_uu(line)
open('/tmp/$n.rar', 'wb').write(out)"
done
chmod 644 /tmp/*.rar

as_tester() { su - tester -c "$*"; }

echo "== install"
as_tester "bash '$SETUP'" | tee "$OUT/install.log"
test -x /home/tester/.local/share/NourFiles/app/nour-files
test -f /home/tester/.local/share/applications/nour-files.desktop
test -f /home/tester/.local/share/icons/hicolor/256x256/apps/nour-files.png
test -L /home/tester/.local/bin/nour-files
echo "installed files OK"
du -sh /home/tester/.local/share/NourFiles/app | tee -a "$OUT/install.log"

echo "== missing system libraries (should be none)"
APP=/home/tester/.local/share/NourFiles/app
find "$APP/python/lib/python3.12/site-packages/PySide6" -name "*.so*" -type f | while read -r f; do
    { ldd "$f" 2>/dev/null | grep "not found" | sed "s|^|$(basename "$f"): |"; } || true
done | sort -u | tee "$OUT/ldd-missing.txt" || true
ls "$APP/python/lib/python3.12/site-packages/PySide6/Qt/plugins/platforms" | tee "$OUT/platforms.txt"

echo "== version"
as_tester "/home/tester/.local/bin/nour-files --version" | tee "$OUT/version.txt"

echo "== self-test (offscreen), RAR5"
as_tester "QT_QPA_PLATFORM=offscreen NOUR_TEST_RAR=/tmp/test_read_format_rar5_stored.rar /home/tester/.local/bin/nour-files --selftest /tmp/st5" \
    2>&1 | grep -v "^qt\." | tee "$OUT/selftest-rar5.log"
echo "== self-test (offscreen), RAR4 with Japanese names"
as_tester "QT_QPA_PLATFORM=offscreen NOUR_TEST_RAR=/tmp/test_read_format_rar_unicode.rar /home/tester/.local/bin/nour-files --selftest /tmp/st4" \
    2>&1 | grep -v "^qt\." | tee "$OUT/selftest-rar4.log"
cp /tmp/st5/report.txt "$OUT/report.txt"
mkdir -p "$OUT/pictures"
cp /tmp/st5/pictures/*.png "$OUT/pictures/"

echo "== real window on X11 (Xvfb)"
as_tester "Xvfb :99 -screen 0 1600x1000x24 >/dev/null 2>&1 & sleep 2; DISPLAY=:99 QT_QPA_PLATFORM=xcb \
    /home/tester/.local/bin/nour-files --no-welcome --size 1400x880 --open /tmp/st5/files \
    --select '/tmp/st5/files/R40 render.jpg' --private-clipboard --data-dir /tmp/xdata \
    --screenshot /tmp/x11.png --delay 3000" 2>&1 | grep -v "^qt\." | tee "$OUT/x11.log"
cp /tmp/x11.png "$OUT/pictures/15 real X11 window.png"

echo "== uninstall"
as_tester "bash '$SETUP' --uninstall" | tee -a "$OUT/install.log"
test ! -e /home/tester/.local/share/NourFiles/app
test ! -e /home/tester/.local/share/applications/nour-files.desktop
echo "uninstall OK"

grep -q "passed" "$OUT/selftest-rar5.log"
if grep -q "^FAIL" "$OUT/selftest-rar5.log" "$OUT/selftest-rar4.log"; then
    echo "SELF-TEST FAILURES"; exit 1
fi
echo "== all good"
