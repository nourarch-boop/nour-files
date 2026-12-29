# Nour Files V1.0

Your folders, favorite places and big previews in the Nour look (soft grey, Georgia headlines, one card button
per window, fixed bottom strip for actions, optional Photoshop Style) — for the **Mac**, **Nobara OS** and **Windows**.

| | Mac | Nobara OS (Linux, KDE Plasma) | Windows 10 / 11 (64-bit) |
|---|---|---|---|
| Code | `Sources/` (Swift / SwiftUI) | `nobara/` (Python 3.12 + Qt 6 / PySide6) | the same `nobara/` code (`plat.py`, `winapps.py`) |
| Build | `./build.sh` | `nobara/packaging/build-nobara.sh`, or the GitHub Action "Nobara build and test" | `windows/build-windows-full.py`, or the GitHub Action "Windows build and test" |
| Download (release v1.0) | `Nour-Files-V1.0-Mac.zip` | `Nour-Files-V1.0-Nobara-x86_64-Setup.run` (one file, everything inside) | `Nour-Files-V1.0-Windows-x64-Full-Setup.exe` (one file, everything inside; `.zip` copy for email) |
| Settings, favorites | `~/Library/Application Support/Nour Files/` | `~/.config/nour-files/` | `%APPDATA%\Nour Files\` |

All editions use the blue folder icon with a silver F badge (Mac: `tools/folder-icon.swift` puts it on a white tile).

# Mac version

## Build

```
./build.sh
```

Builds `~/Applications/Nour Files.app` (bundle id `com.richmind.nour-files`) and signs it with the
Apple Development certificate if one is valid, otherwise ad-hoc. The script skips revoked
certificates: macOS treats an app signed with a revoked certificate as malware and moves it to the Trash.

## What is in 1.0

- **Open With…** (right-click a file, preview button, File menu ⌥⌘O): the apps that can open it (default
  first, then A–Z, with icons), Choose another app…, and "Always open .ext files with …" — saved in Nour Files
  (settings.openWith) and sent to macOS so Finder uses it too. Double-click then opens with that app.
- **Rename in a series**: select several files (or photos, or folders) ▸ right-click ▸ Rename N Items in a Series…
  (or Rename in Series… in the bottom strip, or File ▸ Rename…). One name + a number in the order of the list
  ("Lobby 1.jpg" … "Lobby 10.jpg"), each keeps its own type; Start at any number; Leading zeros (01 … 10) when the
  series reaches 10; live preview of old → new names. Names are changed in two steps (hidden temporary names first),
  so shifting or swapping numbers never overwrites a file; a name used by another file stops it before anything
  changes; Undo rename puts every old name back. Test switches: `--series <file>` (repeat) `--series-name`,
  `--series-start`, `--series-pad`, `--undo-after`.
- **OneDrive actions** (Mac): for files and folders inside `~/Library/CloudStorage/OneDrive…`, the right-click menu
  has Share…, Copy Link, View Online, Version History, Always Keep on This Device and Free Up Space, like Finder.
  macOS lets only Finder run OneDrive's File Provider actions (an app's request is cut off by fileproviderd), so Nour
  Files asks Finder: it shows the item in Finder, opens Finder's right-click menu on it through Accessibility and presses
  OneDrive's item. OneDrive's own window then opens. When that window closes (you shared, or cancelled), the Finder
  window Nour Files opened is closed again (never one that was already open) and Nour Files comes back to the front.
  Needs Accessibility once (System Settings ▸ Privacy & Security). Code: `Sources/OneDrive.swift`. Not on Nobara
  (OneDrive has no Linux app).
- **Split View** (`Sources/Split.swift`; button in the top row, View ▸ Split View, ⌥⌘S): a second folder next to the
  first, with its own Back / Forward / Up, a path you can type, its own dock and sizes. Click a side to work in it: the
  preview, the keys and the menus follow (outlined side). Sort, theme, favorites, folder colours, cut files and Undo are
  shared. The sidebar (Favorites, Locations, Drives, Trash) opens on the side you work in; the Left / Right switch on top
  of it shows and chooses the side, and right-click ▸ Open on the Right Side works any time.
  The right side is a second AppModel tied to the main one (`host` / `pane`). Tests: `--split-test --into <folder>`.
- **Drives** (USB sticks, disks, network drives) appear in the sidebar when connected and go when removed, by themselves;
  a side that was on a removed drive goes Home. Mac: `Sources/Drives.swift`; Nobara / Windows: `drivewatch.py` (looks
  every 2 seconds in the background).
- **Properties…** (red, last in every right-click menu; ⌘I, Alt+Return on Nobara and Windows): one window for one item or for
  everything selected, added up together and never twice: size, space on the drive, files and folders, what takes the space by
  kind, dates, details of photos and PDFs, access, drive, largest files. Counts live in the background; cloud-only files are
  counted, never downloaded. `Sources/Properties.swift`, `nobara/nourfiles/properties.py`.
- **Copy window**: paste, ⌥ / Ctrl + drag and drags to another drive show the percentage, speed and time left, and it goes away
  by itself. It stays only when something could not be copied. Stop removes just the half-copied item.
  `Sources/Copying.swift`, `nobara/nourfiles/copying.py`.
- **Click, wait, click again** on a name renames it in the list (Return keeps, Esc cancels); a quick double-click still opens.
  `Sources/InlineRename.swift`, `canvas.py`.
- **Reopen where you left off**: page, tabs with their Back history, Split View and the side in use, selection, search, enlarged
  preview, full screen. Kept in session.json; not used when a folder is given on the command line. `Sources/Session.swift`,
  `session.py`. Test switches on the Mac: `--feature-test`, `--session-test`.
- **Split View | Detail View** (top row; ⌥⌘S and ⇧⌥⌘S on the Mac): the second panel is a folder of its own, or shows what is
  inside the folder picked on the left. In Detail View the sidebar opens on the left and Up on the right stops at the picked
  folder. `Sources/Detail.swift`, `splitpane.py` (`set_root`), `window.py` (`set_second`).
- **Eject** a USB stick or external drive: right-click on it under Drives. Never by force; both sides leave the drive first and go
  back when a file on it is still open. `Sources/Eject.swift`, `nobara/nourfiles/eject.py` (udisks on Linux, Explorer's own
  Eject on Windows).
- **Two panels**: Back, Forward, Up and the path sit inside each panel, in line with each other, and the kinds move up to the title
  row; with one panel they are in the top bar. `PathRow` in `Sources/Split.swift`, `_place_nav` in `window.py`.
- **List columns**: drag the line between two headings to resize them, on each side separately; double-click it for the standard
  widths. Names keep their room: a narrow panel leaves out the kind, then the date. `Sources/Columns.swift`, `delegates.py`.
- **Backspace** goes one step back on the side in use (all versions): the last folder, out of search results, or from the
  Favorites page to the folder. While a name is being typed it removes a letter. Holding it goes back once.
- **Folder artwork** (`Sources/FolderArt.swift`): as on Nobara / Windows. Counting never downloads cloud-only files.
- **Video and sound** in the preview (`Sources/Media.swift`): previous, play, next, slider, auto-play, mute. Test: `--media-test`.
- **Trash** (drop files on it; opening it here needs Full Disk Access, otherwise Finder opens it) and **disk storage**
  in the sidebar.
- **Floating action dock**: the actions for the selection (or for this folder when nothing is selected) sit in one
  rounded panel floating over the bottom of the list, always on one row: full names when there is room, then short
  names, tight short names, icons only, and smaller icons (names in the tooltips). At its right end one size slider
  sets the size of the files and folders above: tiles in icon view, rows in list view, cards on Favorites
  (settings iconSize / listSize / favCardSize). The list leaves room under its last row so the dock hides nothing.
  The size slider is no longer in the top bar.
- **Type to find**: with the file list in front, just type. A small search box appears in the title row and picks
  the files and folders of the place you are in (never subfolders): first names that start with what you typed,
  then names with a word that starts with it, then names that contain it, then names with those letters in that
  order ("tpr" → "Technical Progress Report"). The best match is selected, the others get a dashed ring.
  ↑ ↓ (or Tab) go through them, Return opens, Backspace removes a letter, Esc or 3 quiet seconds close the box.
  Works on Favorites too. Test switch `--type <letters> [--type-step N]`.
- **Sub folder guide**: search in a folder ("This folder only" or "+ subfolders"). If nothing is right in that
  folder but there are matches further down, a small floating card pops up (top right, over the preview):
  “plan” · not in Projects itself · 8 in 6 folders further down, then one row per folder that holds matches, nearest
  first, with its count and its whole path from where you are (Projects › 2026 › Oystra › Renders). Click a row to
  go straight there, or click a name in its path to go down one step: the card stays on top and follows you,
  showing the paths from the new folder, until you reach the folder that holds the match — there the matches are
  selected, the card says "Found · here, in Renders" and closes by itself. Esc or × closes the card (the search
  stays); another tab, Favorites, a folder outside the one you started in, or clearing the search closes it too.
  A wrong turn shows "This way has no matches" with Back. Drag the card by its top. Looking happens in the
  background, nearest folders first, and restarts with every letter you type; it goes 12 levels down and stops after
  6 seconds or 40,000 folders (the card says so); the nearest 12 folders are listed and the card says how many there
  are in all. Mac `Sources/FolderGuide.swift`, Nobara `nobara/nourfiles/guide.py`. Test switches `--print-guide` and
  `--guide-script "step,row,esc"` (row / row2 = straight there, step = the first name on the first row's path, up /
  back / esc / clear / tab / open:<name> / type:<words> / keys:<word> / click:x:y), `--lag-probe` (how late the
  window answers while it looks, with the slow moments).
- **Hover magnifier**: with the mouse over a photo in the preview, it shows 4× larger, following the mouse inside
  the same rounded box (the spot under the pointer stays under it); the preview loads more detail so it stays
  sharp. Photos only, not PDF pages.
- **Set as Desktop Wallpaper**: right-click a photo (list, icons, a favorite) or the big preview. It fills every
  screen. Nour Files keeps its own copy in `Wallpapers/` (only the current one), so moving, renaming or deleting the
  original later never blanks the desktop. Test switch `--wallpaper-test <photo>` makes the copy only.
- **Folder colors**: right-click a folder (list, icons, sidebar, tab, favorite) ▸ Color…, or Color… in the
  strip / File menu. Color Studio: the five Nour palettes, recent colors, any color (field + hue slider), hex
  code; No color removes it. Kept in folder-colors.json (follows renames and moves); nothing is written into
  the folders, so shared OneDrive folders stay untouched.
- **Reorder favorites**: drag a favorite (sidebar row, card or list row) onto another one; the list makes room
  live and the order is saved. Dragging a favorite never moves the folder itself; real files dropped on a
  favorite folder are moved into it.
- **Favorites** page: cards (with a mosaic of recent pictures inside each folder) or a list;
  order by my order / name / date added / last modified; filter folders / files.
  Add with the card button (⌘D), the bottom strip, a right-click, or by dropping folders on the sidebar.
- **Browse** page: breadcrumbs, back / forward / up, list or icons (size slider),
  kind chips (Folders, Images, PDF, Drawings & 3D, Documents, Video…), sort by name, kind,
  dates, size; group by kind or date.
- **Preview** panel: large picture or live PDF / video / document preview, plus details
  (pixels, dpi, colour, PDF pages + paper size, duration, dates, cloud status, folder size).
  Space bar = full Quick Look. Drag the divider to make the preview wider.
- **Search**: this folder, folder + subfolders, all favorites, or the whole Mac (Spotlight).
- **Saving into folders**: drag files onto any folder (list row, icon tile, favorite card, sidebar
  place, path bar) to move them in — same disk moves like Finder, ⌥ Option copies, several selected
  files move together, Undo move in the status line. Also New Folder…, Rename…, Paste,
  Move to Trash with Put back, Copy Path, Reveal in Finder.
- **Unzip** (no third-party app): .zip with macOS `ditto`, .rar / .7z / .tar / .tgz with macOS `tar`
  (libarchive). "Report.zip" → folder "Report" in the same place; a single inner folder is not nested
  again; an existing "Report" makes "Report 2"; the zip is kept. Double-click / Return / Unzip button /
  right-click / File ▸ Unzip (⌥⌘U). The preview shows what is inside and the folder it will make.
- **Tabs** (top row): + or ⌘T opens a tab, × or ⌘W closes it, ⌃Tab / ⌃⇧Tab switch. Each tab keeps its
  folder, Back/Forward and selection; open tabs come back next launch. Right-click a folder ▸ Open in New
  Tab (or ⌘-double-click). Drop files on a tab to move them into its folder. Tabs narrow, then scroll.
- **Cut & Paste** (Windows style): Cut (⌘X, right-click, strip) fades the files; Paste (⌘V, right-click
  empty space, Paste here) in another folder or tab moves them, with Undo move. Esc cancels a cut;
  copying something else replaces it.
- **Selecting**: drag a box across empty space to select several files (⌘ adds to the selection);
  a click on empty space clears it.
- **Right-click on empty space**: Paste (copies of copied files), Move Here (moves them; Undo move),
  New Folder…, Select All, Add This Folder to Favorites, Open in Finder, Copy Path.
  Right-click a folder: Paste Into / Move Copied Items Into that folder.
- **One PDF**: select PDFs and photos → right-click ▸ Combine … into One PDF… (or One PDF… in the
  strip). Pages follow the list order; each photo becomes a page in its own shape, long side 420 mm (A3).
  Default name "YYYY.MM.DD Combined", saved in the same folder.
- **Zip**: right-click ▸ Compress … into a Zip (or Zip in the strip). One item → "Name.zip", several →
  "Archive.zip", same folder. Made with ditto without hidden Mac files, names flagged UTF-8 so
  Arabic names show correctly on Windows.
- **PDF preview**: page by page (PDFKit) with ▲ ▼ buttons, Page Up / Page Down, "Page 3 of 50",
  and Enlarge (the preview fills the window; Esc or Smaller goes back; keeps the same page).
- **Fill**: double-click the empty top of the window (or the empty part of the white bar) to fill the
  screen around the menu bar and Dock (like the green button's Fill); double-click again to go back.
  Also View ▸ Fill Screen (⌃⌘F); real full screen stays in View ▸ Full Screen.
- First launch: a welcome dialog that asks macOS for Desktop, Documents, Downloads, OneDrive access.
- **Full path, for a moment**: click the folder you are in — the last
  name in the top row, or the big folder name — and the top row shows its whole path (`C:\Projects\Oystra\Drawings`),
  selected, so Ctrl+C copies it. It goes back to the names after 6 s (2.5 s after the mouse leaves it; it stays while
  the mouse is on it), on Esc / Return, a click elsewhere, or going to another folder. Long paths get smaller letters.
- **Every file shows its own picture** (on the Mac: macOS' own thumbnails and icons): photos, PDFs and videos keep their
  thumbnails; programs show their own logo (.exe, shortcuts, .ico…), every other kind the icon File Explorer shows
  for it (on Nobara: the desktop theme's icon for its type). A kind no app is set for, where Windows has only its
  blank page (.json, .winmd…), gets Nour's page with the kind written on it. In the list, the icons, favorites and
  the preview. Code: `nobara/nourfiles/fileicons.py`.

## App icon

Design B "Nour Grey" (chosen 2026-11-28): drawn by `tools/globe-icons.swift`
(`sheet <out.png>` shows all six designs A–F; `iconset <letter> <dir>` makes one). build.sh sets `ICON_DESIGN`.

## Where things are kept

`~/Library/Application Support/Nour Files/` — `favorites.json`, `settings.json`.

## Testing without touching real favorites

```
"~/Applications/Nour Files.app/Contents/MacOS/NourFiles" --data-dir /tmp/nf-test \
   --workspace browse --open <folder> --view icons --select <file> --print-window
```

Test switches (drive the same code the mouse and keys use): `--drop <file> --into <folder> [--undo-after]`,
`--pdf-steps N` (Page Down N times, prints the page), `--expand`, `--unzip <archive>`, `--fill`,
`--paste-from <file>`, `--move-from <file>`, `--combine <file>` (repeat), `--compress <file>` (repeat),
`--tab <folder>` (repeat), `--cut <file> --into <folder>`, `--private-pasteboard` (tests never touch the real clipboard).
Other options: `--search <text> --scope folder|subfolders|favorites|mac`, `--sort modified --desc`,
`--group kind|date`, `--kind image`, `--theme photoshop`, `--welcome`, `--size 1480x920`, `--hit`.
With `--print-window`, capture the window with `screencapture -x -o -l <window number> out.png`.
Any run with `--data-dir` (or `--test-window`) opens on the Mac's built-in screen only and never takes the keyboard.
With the lid closed the test window stays invisible; `NF_SHOTS=<folder>` with `--split-test` saves pictures of it.

## Next

The filing system (rules for where files go, project / revision naming).


# Nobara version

`nobara/` is the same app for Nobara OS (Fedora-based Linux with KDE Plasma), written in Python with Qt 6
(PySide6 6.12) and PyMuPDF for PDFs. The Windows edition shares the same Qt interface.

- **Split View** in the Browse toolbar opens two folders side by side. Each pane has its own navigation
  and floating action dock, and selection in either pane updates the shared preview on the right. The sidebar
  opens on the pane in use; its Left / Right switch shows and chooses it.
- **Folder artwork** uses a frosted front with files visible behind it. Larger tiles show the item count
  and total size. Regular folders default to Documents blue, while category colors and custom folder
  colors are retained.

## Install on Nobara

Download `Nour-Files-V1.0-Nobara-x86_64-Setup.run` from the v1.0 release, make it executable
(Dolphin: Properties ▸ Permissions ▸ Is executable) and run it. It installs for your user only:
no password, no internet, nothing else needed (it carries its own Python and every library).
Details: `nobara/INSTALL ON NOBARA.txt`. Remove with `--uninstall` (keeps favorites) or `--purge`.

## How it differs from the Mac (only where Linux works differently)

- **Fill**: double-click the window's title bar (KDE maximise) or the empty part of the top row; real full screen F11.
- **Space** enlarges the preview (Linux has no Quick Look); Esc goes back.
- **Unzip**: .zip with Python's zipfile (Arabic names kept, `__MACOSX` clutter skipped, password zips refused politely);
  .rar / .rar5 / .7z / .tar with the system's libarchive (part of every Nobara / Fedora install). Same folder rules.
- **Open With…**: the apps from the .desktop files that open that kind of file (default first, then A–Z),
  "Show every app", and "Always open .ext files with…" which writes it to `mimeapps.list` (xdg-mime), so Dolphin uses it too.
- **Cut & Paste** put the files on the clipboard the way Dolphin and GNOME Files read them, so a cut in Nour Files
  can be pasted in Dolphin and the other way round.
- **Move to Trash** uses the desktop Trash; "Put back" in the status line undoes it.
- **Search ▸ This PC** walks the home folder and connected drives (no Spotlight on Linux).
- **Show in Folder** opens Dolphin with the file selected.
- The **floating action dock** (Nobara `dock.py`), **Type to find**, **Rename in a series** and the **4× hover magnifier** work the same as on the Mac (F2 on several items opens
  the series dialog).
- **Set as Desktop Wallpaper** (right-click a photo or the preview) uses KDE's `plasma-apply-wallpaperimage` (all
  screens; GNOME's gsettings elsewhere), from Nour Files' own copy in `~/.local/share/nour-files/wallpapers`.
- Keys: Ctrl instead of ⌘; Ctrl+drag copies; Alt+Left/Right/Up go back / forward / up; F2 rename; Delete = Trash;
  Ctrl+T / Ctrl+W tabs; Ctrl+Tab next tab; Page Up / Page Down turn PDF pages; Ctrl+Z undoes a move or trash.
  All menus are under the ⋯ button (no menu bar).

## Run from the source

```
cd nobara
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py [folder]
```

## Test

```
QT_QPA_PLATFORM=offscreen python3 run.py --selftest /tmp/nf-test
```

Makes a folder of test files, drives the same code the mouse and keys use (clicks, box selection, double-click,
arrows, PDF pages, unzip zip + rar, zip, one PDF, cut & paste, drag onto a folder, undo, trash, Open With, colours,
favorites reorder, tabs, search, the sub folder guide, Photoshop Style), saves pictures and `report.txt`. Settings, trash and app choices
stay inside the test folder. Other switches: `--data-dir`, `--open`, `--select`, `--view`, `--workspace`,
`--search` / `--scope`, `--theme photoshop`, `--expand`, `--pdf-steps N`, `--private-clipboard`,
`--screenshot out.png --delay ms`, `--size 1400x880`.

The GitHub Action (`.github/workflows/nobara.yml`, run it from the Actions tab) builds the Setup.run, installs it
in a clean Fedora as a normal user, runs the self-test there (with RAR4 and RAR5 samples), takes a real X11 picture,
uninstalls, and puts the Setup.run on the draft release "Nobara test build" (tag `nobara-ci`).

## Licences of what the Nobara build carries

Qt / PySide6 (LGPL v3), PyMuPDF (AGPL v3), Python (PSF), Lucide icons (ISC, `nobara/nourfiles/assets/ui`),
Gelasio font (OFL, used when Georgia is not on the PC).
