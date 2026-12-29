# Nour Files V1.0 · notes for Claude

A file browser with favorites and big previews, in versions that should look and behave the same:
- **Mac**: `Sources/*.swift` (SwiftUI in an AppKit window), `./build.sh` → `~/Applications/Nour Files.app`.
- **Nobara OS** (the owner's Linux PC, Fedora-based, KDE Plasma 6): `nobara/` (Python 3.12, PySide6 6.12, PyMuPDF).
  Shipped as one self-contained `Nour-Files-V1.0-Nobara-x86_64-Setup.run` (own Python + libraries, per-user install).
- **Windows 10/11**: the SAME Python code as Nobara (`nobara/nourfiles`), with `plat.py` (paths, names, folders) and
  `winapps.py` (Open With from the registry, File Explorer, Recycle Bin, wallpaper). Shipped as one
  `Nour-Files-V1.0-Windows-x64-Full-Setup.exe` (own Python 3.12 embeddable + PySide6 + PyMuPDF + imageio-ffmpeg,
  per-user install to %LOCALAPPDATA%\Programs\Nour Files, /S quiet) built by `windows/build-windows-full.py` (NSIS).

## Working with the owner
Nour, architect at Richmind. Not a programmer: describes wishes in plain words and judges by eye; wants results
"classy" and "very well organised". Show pictures as proof. New wishes often arrive mid-task: fold them in.
Ask before anything hard to undo or outward-facing. Every GitHub update must end up in `main`.

## Look (Nour Standard, from Nour Studio V6.0)
Soft grey: bg #f1f3f5, white 20 px panels, text #2a2f35, muted #6b727a, card grey #8f959b, accent soft #e3e6e9.
Georgia headlines (Gelasio on Linux when Georgia is missing), spaced-capital eyebrows, ONE solid grey card button per
window, quiet light-grey buttons, segmented switches, selection actions in a FIXED bottom strip (never floating),
no glass. Optional Photoshop Style theme (charcoal, one blue #378ef0). Colour only for status and the user's own
folder colours. Palettes live in `Sources/Theme.swift` and `nobara/nourfiles/look.py` — keep them in step.

## Decisions already made (keep unless the owner asks)
- App icon: blue folder with a silver F on every system (Mac tile: `tools/folder-icon.swift`; Linux/Windows PNGs in `nobara/nourfiles/assets/icons`). The grey globe is retired.
- Workspaces Favorites | Browse; folder tabs with + in the top row; preview panel on the right (owner likes it big).
- Double-click the top = **Fill** (green button ▸ Fill on Mac, maximise on KDE) — NOT full screen.
- Drag files onto folders = move (other drive = copy; ⌥ on Mac / Ctrl on Linux copies). Undo in the status line.
- Cut & Paste = move, Windows style, cut items faded. Unzip zip AND rar inside the app, no third-party unzipper:
  folder with the archive's name in the same place, single inner folder not nested, "Name 2" if taken.
- One PDF (PDFs + photos, list order, photo pages A3 long side), Zip (UTF-8 names for Windows).
- Folder colours kept only by Nour Files (`folder-colors.json`), never written into folders (shared OneDrive).
- Open With… lists the apps, default first; "Always open .ext with" also sets the system default.
- Favorites reorder by dragging; a favorite drag never moves the folder itself.
- Click the folder you are in (last crumb or the big folder name) = its full path in the top row for a moment,
  selected for Ctrl+C (`topbar.Breadcrumbs.show_full_path`). On the Mac: `FullPathBar` in Split.swift.
- File pictures: thumbnail first, then the system's own icon (program logos, File Explorer's icon per kind), then
  Nour's labelled page when the system has only its blank page (`fileicons.py`). The Mac uses macOS' own icons.

## Windows rules (keep)
- Paths inside the app are ALWAYS forward-slash ("C:/Users/…"): pass anything from os.path.join / os.walk /
  abspath through `plat.norm()`; compare with `plat.same()` / `plat.inside()`; tops of drives via `plat.is_root()`,
  `plat.parent()`; show/copy with `plat.native()`. Hidden = dot names + Windows hidden/system attribute.
- Settings `%APPDATA%\Nour Files`, caches/wallpaper `%LOCALAPPDATA%\Nour Files`; `NOUR_FILES_HOME` redirects all (tests).
- RAR/7z: Windows' own libarchive (`archiveint.dll`, wide-char calls), then `tar.exe`. Cut/copy talk to File
  Explorer via "Preferred DropEffect". Helper programs run with `plat.quiet()` (no console flashes under pythonw).
- Windows guards default apps: "Always open with" is kept by Nour Files; "More apps…" opens Windows' own box.
- Test: the GitHub Action "Windows build and test" (push to Enhancement-* or by hand) builds the Setup on
  windows-latest, installs it /S, runs the self-test (RAR5 + RAR4), a real-window picture, uninstalls, and puts
  Setup + results on the DRAFT release "Windows test build" (tag windows-ci). Share the Setup that passed there.

## Mac signing trap
The keychain has a REVOKED "Apple Development" certificate that `security find-identity` still lists first;
signing with it makes macOS call the app malware and trash it. `build.sh` filters revoked identities. Keep that.

## Testing
- Mac: run the binary with `--data-dir <scratch> --private-pasteboard` (never the real favorites/clipboard); see README.
  Never tick "Always open with" in tests (changes the real default app).
- Nobara code: `QT_QPA_PLATFORM=offscreen python3 nobara/run.py --selftest /tmp/x` (47+ checks, pictures, report.txt;
  sets XDG_* to the test folder). The GitHub Action "Nobara build and test" builds the Setup.run, installs it in
  Fedora 42 as a normal user, runs the self-test (RAR4 + RAR5), takes an X11 picture, uninstalls, and attaches the
  installer + test results to the DRAFT release "Nobara test build" (tag nobara-ci). Share the Setup that passed there.

## Releases
Name files `Nour-Files-V<x>-…`. GitHub release `v<x>` holds the Nobara Setup.run, the Mac zip, SHA256SUMS.txt and the
install notes. The owner also keeps one complete folder per app in OneDrive `…/00 BACK UP/SOFTWARE/NOUR FILES V<x>`
(older versions to SOFTWARE/ARCHIVED for a month).

## Next (owner's words: "we will go later for the filing system")
The filing system: rules for where files go, project / revision naming.
