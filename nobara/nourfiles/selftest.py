"""Built-in checks:  nour-files --selftest <dir>

Makes a folder of test files inside <dir>, drives the same code the mouse and keys use, saves pictures of the
window, and writes report.txt. Settings, trash and app choices go to folders inside <dir>, so nothing of the
person's own is touched. Exit code 0 = everything passed.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import traceback
import zipfile
from pathlib import Path

from PySide6.QtCore import QEvent, QEventLoop, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from . import plat

RESULTS: list[tuple[bool, str]] = []


def S(path) -> str:
    """A test path the way Nour Files writes paths (forward slashes on Windows)."""
    return plat.norm(str(path))


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(cond, timeout: int = 15000, step: int = 50) -> bool:
    end = time.monotonic() + timeout / 1000
    while time.monotonic() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        wait(step)
    return False


def check(ok: bool, text: str) -> bool:
    RESULTS.append((bool(ok), text))
    print(("PASS  " if ok else "FAIL  ") + text, flush=True)
    return bool(ok)


def make_photo(path: Path, w: int, h: int, hue: int, label: str) -> None:
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    for y in range(h):
        c = QColor.fromHsv(hue, 90, 120 + int(100 * y / h))
        p.setPen(c)
        p.drawLine(0, y, w, y)
    p.setPen(QColor("white"))
    f = QFont()
    f.setPixelSize(h // 6)
    p.setFont(f)
    p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, label)
    p.end()
    img.save(str(path), quality=88)


def make_files(root: Path) -> dict:
    import pymupdf
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    make_photo(root / "R40 render.jpg", 1600, 900, 30, "R40")
    make_photo(root / "R55 sunset.jpg", 1200, 800, 200, "R55")
    make_photo(root / "Site photo.png", 800, 1000, 120, "Site")
    doc = pymupdf.open()
    for i in range(3):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), f"Technical Progress Report — page {i + 1}", fontsize=18)
    doc.save(str(root / "Technical Progress Report.pdf"))
    doc.close()
    (root / "notes.txt").write_text("Nour Files test notes\nline two\n", encoding="utf-8")
    (root / "Basement Layout.dwg").write_bytes(b"AC1032")
    (root / "BACK UP").mkdir()
    proj = root / "Project A"
    proj.mkdir()
    make_photo(proj / "Lobby.jpg", 900, 600, 10, "Lobby")
    make_photo(proj / "Pool.jpg", 900, 600, 180, "Pool")
    arabic = root / "مخطط"
    arabic.mkdir()
    (arabic / "ملاحظات.txt").write_text("مرحبا", encoding="utf-8")
    with zipfile.ZipFile(root / "Drawings.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Drawings/Plan level 1.txt", "plan")
        zf.writestr("Drawings/مقطع.txt", "section")
        zf.writestr("__MACOSX/Drawings/._Plan level 1.txt", "junk")
    with zipfile.ZipFile(root / "Loose.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("a.txt", "a")
        zf.writestr("b.txt", "b")
    rar = os.environ.get("NOUR_TEST_RAR")
    if rar and os.path.exists(rar):
        shutil.copy(rar, root / "Sample.rar")
    return {"count": len(os.listdir(root))}


def run(app, out: Path) -> int:
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # everything personal goes into the test folder
    os.environ["XDG_DATA_HOME"] = str(out / "xdg-data")
    os.environ["XDG_CONFIG_HOME"] = str(out / "xdg-config")
    os.environ["XDG_CACHE_HOME"] = str(out / "xdg-cache")
    os.environ["XDG_DATA_DIRS"] = str(out / "xdg-sys")
    os.environ["NOUR_FILES_HOME"] = str(out / "home")                       # settings and caches (Windows)
    os.environ["NOUR_FILES_FAKE_WALLPAPER"] = str(out / "wallpaper-set.txt")  # Windows: the desktop is not changed
    for d in ("xdg-data/applications", "xdg-config", "xdg-cache", "xdg-sys/applications"):
        (out / d).mkdir(parents=True, exist_ok=True)
    (out / "xdg-data/applications/nourtest-editor.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Nour Test Editor\nExec=true %F\nIcon=accessories-text-editor\n"
        "MimeType=text/plain;\n", encoding="utf-8")
    (out / "xdg-sys/applications/nourtest-viewer.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Nour Test Viewer\nExec=true %U\nMimeType=text/plain;application/pdf;\n",
        encoding="utf-8")
    # a stand-in for KDE's wallpaper tool: it only writes down which picture it was given
    fake_bin = out / "bin"
    fake_bin.mkdir(exist_ok=True)
    (fake_bin / "plasma-apply-wallpaperimage").write_text(
        f'#!/bin/sh\nprintf "%s" "$1" > "{out / "wallpaper-set.txt"}"\n', encoding="utf-8")
    (fake_bin / "plasma-apply-wallpaperimage").chmod(0o755)
    (out / "wallpaper-set.txt").unlink(missing_ok=True)
    os.environ["PATH"] = f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}"
    files = out / "files"
    data = out / "data"
    shutil.rmtree(data, ignore_errors=True)
    shots = out / "pictures"
    shots.mkdir(exist_ok=True)
    try:
        return _run(app, files, data, shots, out)
    except Exception:
        traceback.print_exc()
        check(False, "the test itself crashed:\n" + traceback.format_exc())
        _report(out)
        return 1


def _report(out: Path) -> None:
    passed = sum(1 for ok, _ in RESULTS if ok)
    lines = [f"Nour Files self-test: {passed} of {len(RESULTS)} passed", f"Python {sys.version.split()[0]}", ""]
    try:
        import PySide6
        import pymupdf
        lines.insert(2, f"PySide6 {PySide6.__version__}, PyMuPDF {pymupdf.VersionBind}")
    except Exception:
        pass
    lines += [("PASS  " if ok else "FAIL  ") + t for ok, t in RESULTS]
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[0], flush=True)


def _windows_apps(win, F, shot, dialogs) -> None:
    """Open With on Windows: a test app registered for this Windows account only (.nourtest), removed afterwards."""
    import winreg
    from . import apps
    classes = r"Software\Classes"
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "notepad.exe")
    made = [classes + r"\NourTest.Viewer\shell\open\command", classes + r"\NourTest.Viewer\shell\open",
            classes + r"\NourTest.Viewer\shell", classes + r"\NourTest.Viewer",
            classes + r"\.nourtest\OpenWithProgids", classes + r"\.nourtest"]
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, classes + r"\NourTest.Viewer") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Nour Test document")
            winreg.SetValueEx(k, "FriendlyAppName", 0, winreg.REG_SZ, "Nour Test Viewer")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, made[0]) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{exe}" "%1"')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, classes + r"\.nourtest") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "NourTest.Viewer")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, made[4]) as k:
            winreg.SetValueEx(k, "NourTest.Viewer", 0, winreg.REG_SZ, "")
        sample = f"{F}/sample.nourtest"
        Path(sample).write_text("test", encoding="utf-8")
        apps.all_apps(refresh=True)
        found = [a.id for a in apps.apps_for(sample)]
        check("NourTest.Viewer" in found, f"Open With lists the apps Windows has for the file type ({found})")
        default = apps.default_app(sample)
        check(default is not None and default.id == "NourTest.Viewer" and bool(default.name),
              f"…with Windows' default first, named as File Explorer names it ({default.name if default else None})")
        check(default is not None and os.path.normcase(default.path) == os.path.normcase(exe),
              "…and its program found (for its icon)")
        txt = f"{F}/notes.txt"
        txt_apps = apps.apps_for(txt)
        check(len(txt_apps) >= 1, "Text files open with: " + ", ".join(a.name for a in txt_apps[:6]))
        check(apps.all_apps().get("NourTest.Viewer") is not None, "A remembered app is found again by its id")
        d = dialogs.OpenWithDialog(win, txt)
        d.show()
        shot("07 open with.png", d)
        d.close()
        check(apps.set_default(default, sample) is False, "“Always” is kept by Nour Files (Windows guards its defaults)")
        os.remove(sample)
    finally:
        for sub in made:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except OSError:
                pass


def _windows_icons(win, F, shot) -> None:
    """Every file shows its own picture: a program its logo, a kind Windows knows the icon File Explorer shows,
    a kind nobody knows Nour's page with its name (not Windows' blank page)."""
    from PySide6.QtGui import QGuiApplication
    from . import fileicons
    from .items import make_item
    if QGuiApplication.platformName() == "offscreen":
        check(True, "File icon test skipped (offscreen: Windows hands out its icons only to a real window)")
        return
    program = make_item(S(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")))
    known, unknown = f"{F}/tools.bat", f"{F}/settings backup.nourdata"
    Path(known).write_text("rem test\n", encoding="utf-8")
    Path(unknown).write_text("{}", encoding="utf-8")
    try:
        exe_icon = fileicons.get(program, 48) if program else None
        bat_icon = fileicons.get(make_item(known), 48)
        check(exe_icon is not None and not exe_icon.isNull(), "A program (.exe) shows its own logo")
        check(bat_icon is not None, "A kind Windows knows (.bat) shows Windows' icon for it")
        check(exe_icon is not None and bat_icon is not None and exe_icon.toImage() != bat_icon.toImage(),
              "…and the program's logo is not that kind's icon")
        check(fileicons.get(make_item(unknown), 48) is None,
              "A kind no app is set for gets Nour's page with its name on it, not Windows' blank page")
        big = fileicons.get(program, 256) if program else None
        check(big is not None and big.width() >= 32, f"Big tiles get a big icon ({big.width() if big else 0} px)")
        view = win.settings["view"]
        win.go(F)
        win.set_view("list")
        shot("07b file icons, list.png")
        win.set_view(view)
    finally:
        for f in (known, unknown):
            os.remove(f)


def _run(app, files: Path, data: Path, shots: Path, out: Path) -> int:
    from . import apps, dialogs, ops
    from .__main__ import parse
    from .store import Store
    from .window import MainWindow

    info = make_files(files)
    F = S(files)
    opts = parse(["--data-dir", str(data), "--open", F, "--private-clipboard", "--no-welcome", "--size", "1400x880",
                  "--view", "icons"])
    win = MainWindow(Store(data), opts)
    win.show()
    wait(600)

    def shot(name: str, widget=None) -> None:
        wait(500)
        (widget or win).grab().save(str(shots / name))

    def idle() -> bool:
        return win.working == 0

    # --- listing and preview
    check(len(win.items) == info["count"], f"Browse lists the {info['count']} test items (got {len(win.items)})")
    win.canvas.select([f"{F}/R40 render.jpg"])
    wait_until(lambda: win.thumbs.get(f"{F}/R40 render.jpg", 300) is not None, 8000)
    check(win.preview.title.text() == "R40 render.jpg", "Selecting a photo shows it in the preview")
    check("Dimensions" in win.preview.rows and "1600 × 900" in win.preview.rows["Dimensions"].text(),
          "The preview shows the photo's pixels")
    shot("01 browse icons.png")
    win.set_view("list")
    shot("02 browse list.png")
    win.set_view("icons")

    # --- mouse and keys on the work area (real events)
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    vp = win.canvas.viewport()

    def centre(key):
        r = win.canvas.rect_of(key)
        return QPoint(int(r.center().x()), int(r.center().y() - win.canvas.verticalScrollBar().value()))

    def mouse(kind, pos, buttons):
        ev = QMouseEvent(kind, QPointF(pos), QPointF(vp.mapToGlobal(pos)), Qt.MouseButton.LeftButton, buttons,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(vp, ev)

    QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(f"{F}/notes.txt"))
    check(win.canvas.selected_keys() == [f"{F}/notes.txt"], "A click selects one file")
    QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, centre(f"{F}/Loose.zip"))
    check(len(win.canvas.selected_keys()) == 2, "Ctrl+click adds a second file")
    a = win.canvas.rect_of(f"{F}/BACK UP")
    b = win.canvas.rect_of(f"{F}/Project A")
    start = QPoint(int(a.left()) - 6, int(a.top()) - 6)
    end = QPoint(int(b.center().x()), int(b.center().y()))
    QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    mouse(QMouseEvent.Type.MouseButtonPress, start, Qt.MouseButton.LeftButton)
    for i in range(1, 9):
        mouse(QMouseEvent.Type.MouseMove, start + (end - start) * (i / 8), Qt.MouseButton.LeftButton)
    mouse(QMouseEvent.Type.MouseButtonRelease, end, Qt.MouseButton.NoButton)
    check(set(win.canvas.selected_keys()) == {f"{F}/BACK UP", f"{F}/Project A"},
          "Dragging a box across empty space selects the files it touches")
    win.canvas.setFocus()
    win.canvas.select([f"{F}/BACK UP"])
    QTest.keyClick(win.canvas, Qt.Key.Key_Right)
    check(win.canvas.selected_keys() == [f"{F}/Project A"], "The right arrow moves to the next file")
    QTest.keyClick(win.canvas, Qt.Key.Key_Return)
    check(win.current_folder == f"{F}/Project A", "Return opens the folder")
    win.go_back()
    check(win.current_folder == F and win.canvas.selected_keys() == [f"{F}/Project A"], "Back returns, with the folder selected")
    QTest.mouseDClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, centre(f"{F}/BACK UP"))
    check(win.current_folder == f"{F}/BACK UP", "Double-click opens a folder")
    win.go_up()
    check(win.current_folder == F, "Up goes to the enclosing folder")

    # --- the full path of the folder, for a moment
    from .topbar import Crumb
    crumbs = win.crumbs
    last = [crumbs.lay.itemAt(i).widget() for i in range(crumbs.lay.count())
            if isinstance(crumbs.lay.itemAt(i).widget(), Crumb)][-1]
    QTest.mouseClick(last, Qt.MouseButton.LeftButton)
    check(crumbs.full_path_shown() and crumbs.field.isVisible() and not crumbs.crumb_host.isVisible()
          and crumbs.field.text() == plat.native(F) and crumbs.field.selectedText() == plat.native(F),
          "A click on the folder in the top row shows its full path, selected for Ctrl+C")
    check(win.current_folder == F, "…and stays in the folder")
    shot("02b full path.png")
    QTest.keyClick(crumbs.field, Qt.Key.Key_Escape)
    check(not crumbs.field.isVisible() and crumbs.crumb_host.isVisible(), "Esc puts the folder names back")
    QTest.mouseClick(win.folder_title, Qt.MouseButton.LeftButton)
    check(crumbs.full_path_shown(), "A click on the big folder name shows the full path too")
    check(wait_until(lambda: not crumbs.field.isVisible(), crumbs.SHOW_MS + 3000), "…and it goes away by itself")
    win.go(f"{F}/BACK UP")
    QTest.mouseClick([crumbs.lay.itemAt(i).widget() for i in range(crumbs.lay.count())
                      if isinstance(crumbs.lay.itemAt(i).widget(), Crumb)][-1], Qt.MouseButton.LeftButton)
    win.go_up()
    check(not crumbs.full_path_shown() and crumbs.crumb_host.isVisible(), "Going to another folder puts the names back")

    # --- video and sound (Qt Multimedia with its own FFmpeg)
    try:
        from PySide6.QtMultimedia import QMediaPlayer
        player_ok = win.preview.video.ok and QMediaPlayer().isAvailable()
    except Exception:
        player_ok = False
    check(player_ok, "The video player is available (Qt Multimedia)")
    from . import thumbs as thumbs_mod
    ff = thumbs_mod._ffmpeg()
    if ff:   # a short test video made by the same ffmpeg; its thumbnail must come out as a picture
        import subprocess
        clip = files / "Walkthrough.mp4"
        subprocess.run([ff, "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=duration=3:size=320x240:rate=10", "-pix_fmt", "yuv420p", "-y", str(clip)],
                       capture_output=True, timeout=60, **plat.quiet())
        img = thumbs_mod.load_image(S(clip), 192) if clip.exists() else None
        check(img is not None and not img.isNull() and max(img.width(), img.height()) == 192,
              "Video thumbnails come from a frame of the video (ffmpeg)")
        clip.unlink(missing_ok=True)
    else:
        check(True, "Video thumbnail test skipped (no ffmpeg here)")

    # --- PDF page by page
    pdf = f"{F}/Technical Progress Report.pdf"
    win.canvas.select([pdf])
    check(wait_until(lambda: win.preview.pdf_pages == 3, 10000), "The PDF preview opens (3 pages)")
    win.preview.pdf_step(1)
    win.preview.pdf_step(1)
    check(wait_until(lambda: win.preview.pdf_bar.label.text() == "Page 3 of 3", 8000), "Page Down twice shows page 3 of 3")
    win._page(-1)
    check(win.preview.pdf_page == 1, "Page Up goes back a page")
    check(wait_until(lambda: "Paper" in win.preview.rows, 8000) and "A4" in win.preview.rows["Paper"].text(),
          "The PDF details show the paper size (A4)")
    shot("03 pdf preview.png")
    win.toggle_expanded()
    shot("04 enlarged preview.png")
    win.toggle_expanded()

    # --- archive preview + unzip
    win.canvas.select([f"{F}/Drawings.zip"])
    check(wait_until(lambda: "Unzips to" in win.preview.rows, 8000), "The archive preview lists what is inside")
    shot("05 zip preview.png")
    win.unzip([f"{F}/Drawings.zip"])
    check(wait_until(lambda: idle() and os.path.isdir(f"{F}/Drawings"), 10000), "Unzip makes the folder “Drawings”")
    check(os.path.exists(f"{F}/Drawings/مقطع.txt") and not os.path.exists(f"{F}/Drawings/Drawings"),
          "…with the Arabic name intact and no folder inside a folder")
    check(not os.path.exists(f"{F}/Drawings/__MACOSX"), "…and without Mac clutter (__MACOSX)")
    win.unzip([f"{F}/Drawings.zip"])
    check(wait_until(lambda: idle() and os.path.isdir(f"{F}/Drawings 2"), 10000), "Unzipping again makes “Drawings 2”")
    win.unzip([f"{F}/Loose.zip"])
    check(wait_until(lambda: idle() and os.path.isfile(f"{F}/Loose/a.txt"), 10000),
          "Loose files in a zip go into a folder named after it")
    if os.path.exists(f"{F}/Sample.rar"):
        win.unzip([f"{F}/Sample.rar"])
        ok = wait_until(lambda: idle() and os.path.isdir(f"{F}/Sample") and any(os.scandir(f"{F}/Sample")), 10000)
        check(ok, "RAR unzips into the folder “Sample” (system libarchive)")
    else:
        check(True, "RAR test skipped (no sample .rar given)")

    # --- zip
    win.compress([f"{F}/مخطط", f"{F}/notes.txt"])
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/Archive.zip"), 10000), "Zip of two items makes “Archive.zip”")
    with zipfile.ZipFile(f"{F}/Archive.zip") as zf:
        names = zf.namelist()
        utf8 = all(i.flag_bits & 0x800 for i in zf.infolist() if not i.filename.isascii())
        check(zf.testzip() is None and "مخطط/ملاحظات.txt" in names and utf8,
              "The zip is sound and its Arabic names are marked UTF-8 (Windows shows them right)")

    # --- one PDF
    win.combine([pdf, f"{F}/R40 render.jpg", f"{F}/Site photo.png"], name="Test Combined")
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/Test Combined.pdf"), 15000), "One PDF makes “Test Combined.pdf”")
    import pymupdf
    with pymupdf.open(f"{F}/Test Combined.pdf") as doc:
        a3 = [p for p in doc if abs(max(p.rect.width, p.rect.height) - 1190.55) < 1]
        check(doc.page_count == 5 and len(a3) == 2, "…with 5 pages in list order; photo pages are A3 on the long side")

    # --- cut & paste (move), undo
    src = f"{F}/R55 sunset.jpg"
    win.load_folder()
    win.canvas.select([src])
    win.cut_selection()
    check(src in win.cut_paths, "Cut marks the file (it shows faded)")
    shot("06 cut faded.png")
    win.go(f"{F}/BACK UP")
    win.paste()
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/BACK UP/R55 sunset.jpg") and not os.path.exists(src), 10000),
          "Paste in another folder moves the cut file there")
    check(not win.cut_paths and not win._clipboard_files()[0], "After the move the clipboard is cleared")
    win.undo_last()
    check(wait_until(lambda: idle() and os.path.exists(src), 10000), "Undo move puts it back")

    # --- copy & paste, drag onto a folder
    win.go(F)
    win.canvas.select([f"{F}/notes.txt"])
    win.copy_selection()
    win.paste(into=f"{F}/BACK UP")
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/BACK UP/notes.txt") and os.path.exists(f"{F}/notes.txt"), 10000),
          "Copy + Paste Into a folder copies (the original stays)")
    win.drop_into([f"{F}/Basement Layout.dwg"], f"{F}/Project A", Qt.KeyboardModifier(0))
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/Project A/Basement Layout.dwg"), 10000),
          "Dropping a file on a folder moves it in")
    win.undo_last()
    check(wait_until(lambda: idle() and os.path.exists(f"{F}/Basement Layout.dwg"), 10000), "…and Undo moves it back")
    win.drop_into([f"{F}/Project A"], f"{F}/Project A", None)
    check("inside itself" in win.status_label.text(), "A folder can't be dropped into itself")

    # --- trash (Linux; Windows' Recycle Bin; on a Mac the real Trash would be used, so it is skipped there)
    if plat.WIN:
        victim = files / "old draft.txt"
        victim.write_text("x")
        win.load_folder()
        win.canvas.select([S(victim)])
        win.trash_selection()
        check(wait_until(lambda: idle() and not victim.exists(), 10000), "Move to Recycle Bin takes the file away")
        pairs = (win.undo or {}).get("pairs") or []
        where = pairs[0][1] if pairs else ""
        check("$RECYCLE.BIN" in where.upper(), f"…into the Windows Recycle Bin ({where or 'no place reported'})")
        win.undo_last()
        check(wait_until(lambda: idle() and victim.exists(), 10000), "Undo puts it back from the Recycle Bin")
    elif sys.platform.startswith("linux"):
        victim = files / "old draft.txt"
        victim.write_text("x")
        win.load_folder()
        win.canvas.select([S(victim)])
        win.trash_selection()
        trash = Path(os.environ["XDG_DATA_HOME"]) / "Trash" / "files" / "old draft.txt"
        check(wait_until(lambda: idle() and trash.exists() and not victim.exists(), 10000), "Move to Trash uses the desktop Trash")
        win.undo_last()
        check(wait_until(lambda: idle() and victim.exists(), 10000), "Put back restores it")
    else:
        check(True, "Trash test skipped on this Mac (runs on Linux)")

    # --- Open With: apps from .desktop files, Always → mimeapps.list
    if plat.WIN:
        _windows_apps(win, F, shot, dialogs)
        _windows_icons(win, F, shot)
    else:
        apps.all_apps(refresh=True)
        txt = f"{F}/notes.txt"
        found = [a.id for a in apps.apps_for(txt)]
        check("nourtest-editor.desktop" in found and "nourtest-viewer.desktop" in found,
              f"Open With lists the apps that open text files ({len(found)} found)")
        d = dialogs.OpenWithDialog(win, txt)
        d.show()
        shot("07 open with.png", d)
        d.close()
        editor = apps.all_apps()["nourtest-editor.desktop"]
        apps.set_default(editor, txt)
        default = apps.default_app(txt)
        check(default is not None and default.id == "nourtest-editor.desktop",
              "“Always open .txt with…” sets the default for the whole desktop (mimeapps.list)")
        argv = apps._argv(editor, [txt])
        check(argv == [["true", txt]], "The app's command line gets the file")

    txt = f"{F}/notes.txt"

    # --- Set as Desktop Wallpaper (right-click on a photo, on the preview, on a favorite)
    photo = f"{F}/R40 render.jpg"
    win.load_folder()
    win.canvas.select([photo])
    titles = lambda menu: [a.text() for a in menu.actions() if not a.isSeparator()]  # noqa: E731
    item_menu = win.build_item_menu([photo], photo)
    check("Set as Desktop Wallpaper" in titles(item_menu), "Right-click on a photo offers “Set as Desktop Wallpaper”")
    check("Set as Desktop Wallpaper" not in titles(win.build_item_menu([f"{F}/notes.txt"])),
          "…but not on a text file")
    wait_until(lambda: win.preview.current is not None and win.preview.current.path == photo, 3000)
    preview_menu = win.build_preview_menu(win.preview.current)
    check("Set as Desktop Wallpaper" in titles(preview_menu), "Right-click on the photo preview offers it too")
    check("Set as Desktop Wallpaper" in titles(win.build_favorite_menu([photo])), "…and on a photo favorite")
    for menu, name in ((item_menu, "16 photo right-click menu.png"), (preview_menu, "17 preview right-click menu.png")):
        menu.adjustSize()
        menu.grab().save(str(shots / name))
    win.set_wallpaper(photo)
    record = out / "wallpaper-set.txt"
    check(wait_until(lambda: idle() and record.exists(), 10000),
          "Set as Desktop Wallpaper hands the picture to " + ("Windows" if plat.WIN else "KDE"))
    given = Path(record.read_text(encoding="utf-8")) if record.exists() else Path("/missing")
    check(given.parent == apps.wallpaper_folder() and given.exists() and given.read_bytes() == Path(photo).read_bytes(),
          "…as Nour Files' own copy, so moving the original later can't blank the desktop")
    check("is now your desktop wallpaper" in win.status_label.text(), "…and says so in the status line")
    win.set_wallpaper(f"{F}/Site photo.png")
    wait_until(lambda: idle() and "Site photo" in record.read_text(encoding="utf-8"), 10000)
    check(len(list(apps.wallpaper_folder().iterdir())) == 1, "Only the current wallpaper copy is kept")

    # --- Rename in a series (right-click on several items)
    sdir = files / "series"
    sdir.mkdir()
    for i in range(1, 11):
        make_photo(sdir / f"IMG_20{i:02d}.jpg", 120, 80, i * 30, str(i))
    (sdir / "IMG_2011.pdf").write_bytes((files / "Technical Progress Report.pdf").read_bytes())
    win.go(S(sdir))
    keys = [e.key for e in win.canvas.flat]
    check(f"Rename {len(keys)} Items in a Series…" in titles(win.build_item_menu(keys, keys[0])),
          "Right-click on several files offers “Rename 11 Items in a Series…”")
    check("Rename…" in titles(win.build_item_menu(keys[:1], keys[0])), "…and plain “Rename…” for one file")
    sd = dialogs.SeriesDialog(win, keys)
    check(sd.field.text() == "IMG", "The series dialog suggests the shared name (“IMG”)")
    sd.field.setText("Lobby")
    sd.pad.setChecked(True)
    sd.show()
    shot("18 rename in a series.png", sd)
    planned = sd.plan()
    shown_first = sd.rows.itemAtPosition(0, 2).widget().text() if sd.rows.itemAtPosition(0, 2) else ""
    sd.close()
    check(shown_first == "Lobby 01.jpg", f"The preview shows the leading zeros too (“{shown_first}”)")
    check(os.path.basename(planned[0][1]) == "Lobby 01.jpg" and os.path.basename(planned[-1][1]) == "Lobby 11.pdf",
          "Preview: “Lobby 01.jpg” … “Lobby 11.pdf” (each keeps its own type, leading zeros on)")
    win.canvas.select(keys)
    win.rename_series(keys, "Lobby", 1, True)
    names = sorted(os.listdir(sdir))
    check(names == [f"Lobby {i:02d}.jpg" for i in range(1, 11)] + ["Lobby 11.pdf"], "All 11 renamed in one go, in list order")
    win.undo_last()
    check(sorted(os.listdir(sdir)) == [f"IMG_20{i:02d}.jpg" for i in range(1, 11)] + ["IMG_2011.pdf"],
          "Undo rename puts every old name back")
    # names that shift by one (1→2, 2→3) must not overwrite each other
    (sdir / "IMG_2001.jpg").rename(sdir / "Lobby 1.jpg")
    (sdir / "IMG_2002.jpg").rename(sdir / "Lobby 2.jpg")
    first_bytes = (sdir / "Lobby 1.jpg").read_bytes()
    win.load_folder()
    win.rename_series([S(sdir / "Lobby 1.jpg"), S(sdir / "Lobby 2.jpg")], "Lobby", 2, False)
    check((sdir / "Lobby 2.jpg").read_bytes() == first_bytes and (sdir / "Lobby 3.jpg").exists()
          and not (sdir / "Lobby 1.jpg").exists(), "Shifting numbers (1→2, 2→3) never overwrites a file")
    plan = ops.series_plan([S(sdir / "IMG_2003.jpg")] + [S(sdir / "IMG_2004.jpg")], "Lobby", 2, False)
    check(ops.series_clash(plan) == "Lobby 2.jpg", "A name used by another file is caught before anything changes")
    win.go(F)

    # --- 4× magnifier when the mouse is over the photo preview
    from PySide6.QtCore import QPointF as _QPF
    from PySide6.QtGui import QEnterEvent, QMouseEvent as _QME
    win.canvas.select([photo])
    wait_until(lambda: win.preview.stage.pixmap is not None, 5000)
    stage = win.preview.stage
    spot = _QPF(stage.width() * 0.7, stage.height() * 0.4)
    QApplication.sendEvent(stage, QEnterEvent(spot, stage.mapToGlobal(spot), stage.mapToGlobal(spot)))
    QApplication.sendEvent(stage, _QME(_QME.Type.MouseMove, spot, stage.mapToGlobal(spot), Qt.MouseButton.NoButton,
                                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    check(wait_until(lambda: abs(stage.zoom - 4.0) < 0.01, 3000) and stage.hover == spot,
          "The mouse over a photo preview magnifies it 4×, around the pointer")
    stage.grab().save(str(shots / "19 hover magnifier.png"))
    QApplication.sendEvent(stage, QEvent(QEvent.Type.Leave))
    check(wait_until(lambda: stage.zoom == 1.0, 3000), "Moving the mouse away shows the whole photo again")
    win.canvas.select([pdf])
    wait_until(lambda: win.preview.pdf_pages > 0, 5000)
    check(not win.preview.stage.zoomable, "PDF pages are not magnified (only photos)")
    from .thumbs import Thumbs
    tc = Thumbs()
    tc.budget = 3 * 100 * 100 * 4
    for i in range(6):
        im = QImage(100, 100, QImage.Format.Format_RGB32)
        im.fill(QColor("grey"))
        tc._done(f"/nour-test/{i}.jpg", 96, im)
    check(tc.bytes <= tc.budget and len(tc.cache) == 3,
          "Big preview pictures stay within the memory budget (oldest ones are let go)")

    # --- type to find: letters typed on the list pick matching items in this folder only
    tdir = files / "typefind"
    (tdir / "Deep folder").mkdir(parents=True)
    (tdir / "Lighting").mkdir()
    make_photo(tdir / "Lobby 1.jpg", 900, 600, 30, "Lobby")
    make_photo(tdir / "Hall lobby.jpg", 900, 600, 200, "Hall")
    make_photo(tdir / "R40 render.jpg", 900, 600, 100, "R40")
    make_photo(tdir / "Deep folder" / "Lobby deep.jpg", 300, 200, 10, "deep")
    (tdir / "Technical Progress Report.pdf").write_bytes((files / "Technical Progress Report.pdf").read_bytes())
    (tdir / "Floor plan.pdf").write_bytes((files / "Technical Progress Report.pdf").read_bytes())
    (tdir / "Lower ground.dwg").write_bytes(b"AC1032")
    win.go(S(tdir))
    win.set_view("icons")
    win.canvas.setFocus()
    win.canvas.select([])
    QTest.keyClicks(win.canvas, "lo")
    want = [S(tdir / n) for n in ("Lobby 1.jpg", "Lower ground.dwg", "Hall lobby.jpg", "Floor plan.pdf",
                                    "Technical Progress Report.pdf")]
    check(win.canvas.selected_keys() == [want[0]], "Typing “lo” on the list selects “Lobby 1.jpg” (name starts with it)")
    check(win.typefind.matches == want,
          "…then Lower ground, Hall lobby (a word starts with it), Floor plan (contains it), "
          "Technical Progress Report (l…o in order)")
    check(S(tdir / "Deep folder" / "Lobby deep.jpg") not in win.typefind.matches, "…only this folder, not its subfolders")
    box = win.typefind.box
    check(box.isVisible() and box.text.text() == "lo" and box.count.text() == "1 of 5", "The small search box shows “lo  1 of 5”")
    wait(400)
    shot("20 type to find.png")
    QTest.keyClick(win.canvas, Qt.Key.Key_Down)
    QTest.keyClick(win.canvas, Qt.Key.Key_Down)
    check(win.canvas.selected_keys() == [want[2]] and box.count.text() == "3 of 5", "↓ ↓ goes to the 3rd match (Hall lobby)")
    shot("21 type to find, next match.png")
    QTest.keyClick(win.canvas, Qt.Key.Key_Backspace)
    check(win.typefind.text == "l" and win.current_folder == S(tdir), "Backspace removes a letter (and does not go back)")
    QTest.keyClick(win.canvas, Qt.Key.Key_Escape)
    check(not box.isVisible() and not win.typefind.active, "Esc closes the box")
    win.canvas.select([want[0]])
    QTest.keyClicks(win.canvas, "zz")
    check(box.count.text() == "No match here" and win.canvas.selected_keys() == [want[0]],
          "No match: says so and keeps the selection")
    win.typefind.close()
    QTest.keyClicks(win.canvas, "tpr")
    check(win.canvas.selected_keys() == [want[4]], "“tpr” finds “Technical Progress Report.pdf” (letters in order)")
    win.typefind.close()
    QTest.keyClicks(win.canvas, "dee")
    QTest.keyClick(win.canvas, Qt.Key.Key_Return)
    check(win.current_folder == S(tdir / "Deep folder") and not win.typefind.active, "Return opens the found folder")
    win.go(F)

    # --- the floating dock: every action on one row + the size slider
    win.go(S(tdir))
    win.set_view("icons")
    win.canvas.select([S(tdir / "Lobby 1.jpg")])
    wait(300)
    dock = win.dock
    page = win.browse_page
    check(dock.isVisible() and dock.height() <= 60 and dock.width() <= page.width() - 20,
          f"The actions sit on one floating row inside the page ({dock.width()} × {dock.height()} px, style “{dock.style_name}”)")
    names = [it.title for it in dock.items]
    check(names[0] == "Open" and f"Move to {plat.TRASH}" in names and "Rename…" in names, "…with Open … Rename … Move to Trash")
    check(dock.geometry().bottom() >= page.height() - 20 and dock.y() > page.height() // 2, "…floating at the bottom of the list")
    shot("22 floating dock.png")
    full_w = win.width()
    win.resize(1150, win.height())
    wait(400)
    check(dock.style_name in ("tight", "icons", "mini") and dock.width() <= page.width() - 20,
          f"A narrower window still fits one row (style “{dock.style_name}”, {dock.width()} px in a {page.width()} px page,"
          " names in the tooltips)")
    shot("23 floating dock narrow.png")
    win.resize(full_w, win.height())
    wait(300)
    before = win.canvas.tile_min
    dock.slider.setValue(260)
    check(win.canvas.tile_min == 260 and win.settings["icon_size"] == 260 and before != 260,
          "The dock's size slider makes the files and folders bigger")
    dock.slider.setValue(150)
    win.set_view("list")
    wait(200)
    small_row = win.canvas.d.row_height()
    dock.slider.setValue(60)
    check(win.canvas.d.row_height() > small_row and win.settings["list_size"] == 60,
          "In the list, the same slider makes the rows bigger")
    shot("24 floating dock list.png")
    dock.slider.setValue(26)
    win.set_view("icons")
    last = win.canvas.rects[-1][0] if win.canvas.rects else None
    check(last is None or win.canvas.content_h - last.bottom() >= dock.height(),
          "There is room under the last row, so the dock never hides a file")
    win.go(F)

    # --- folder colour
    win.set_folder_color("#2563EB", [f"{F}/Project A"])
    saved = Store(data).load_colors()
    check(saved.get(f"{F}/Project A") == "#2563EB", "Folder color is saved")
    win.load_folder()
    shot("08 folder color.png")
    cd = dialogs.ColorDialog(win, ["Project A"], "#2563EB", ["#2563EB"])
    cd.show()
    shot("09 color studio.png", cd)
    cd.close()

    # --- favorites: add, cards, reorder
    win.add_favorites([f"{F}/Project A", f"{F}/BACK UP", f"{F}/مخطط", txt])
    check([f.path for f in Store(data).load_favorites()] == [f"{F}/Project A", f"{F}/BACK UP", f"{F}/مخطط", txt],
          "Add to Favorites saves them in order")
    win.set_workspace("favorites")
    wait_until(lambda: win.thumbs.mosaics.get(f"{F}/Project A") is not None, 5000)
    wait(600)
    win.fav_canvas.select([f"{F}/Project A"])
    shot("10 favorites cards.png")
    win.reorder_favorite(f"{F}/BACK UP", f"{F}/Project A")
    win.finish_favorite_drag()
    check([f.path for f in Store(data).load_favorites()][:2] == [f"{F}/BACK UP", f"{F}/Project A"],
          "Dragging a favorite onto another reorders and saves")
    win.set_view("list")
    shot("11 favorites list.png")
    win.set_view("icons")

    # --- tabs
    win.set_workspace("browse")
    win.go(F)
    win.new_tab(f"{F}/Project A")
    check(len(win.tabs) == 2 and win.current_folder == f"{F}/Project A", "+ opens a new tab")
    shot("12 two tabs.png")
    win.select_tab(0)
    check(win.current_folder == F, "Clicking the first tab goes back to its folder")
    win.close_tab(1)
    check(len(win.tabs) == 1, "× closes a tab")

    # --- new folder + rename (the code behind the dialogs)
    made = ops.unique_path(F, "New Folder")
    os.mkdir(made)
    check(os.path.isdir(made) and ops.unique_path(F, "New Folder").endswith("New Folder 2"), "Names in use get “ 2”")

    # --- search
    win.set_scope("subfolders")
    win.search_field.setText("pool")
    check(wait_until(lambda: not win.search_running and any(r.name == "Pool.jpg" for r in win.search_results), 10000),
          "Search in subfolders finds “Pool.jpg” inside Project A")
    shot("13 search.png")
    win.search_field.clear()
    check(not win.search_active(), "Clearing the search goes back to the folder")

    # --- sub folder guide: the search is not in this folder but further down
    from . import guide as guide_mod
    gdir = files / "guide" / "Projects"
    for sub in ("Drawings/Rev A", "Drawings/Rev B/Sheets", "Photos/Site", "Contracts/Old", "Contracts/New", "Empty Folder",
                "2026/Oystra/Renders", "2026/Oystra/Drawings"):
        (gdir / sub).mkdir(parents=True, exist_ok=True)
    for name in ("Drawings/Rev B/Sheets/Ground Plan.pdf", "Drawings/Rev B/Sheets/Roof Plan.pdf",
                 "Drawings/Rev B/Sheets/First Floor Plan.pdf", "Drawings/Rev A/Sections.pdf", "Photos/Site/plan sketch.jpg",
                 "Contracts/Old/Floor plan v1.pdf", "Contracts/New/Floor plan v2.pdf", "Notes.txt", "Budget.xlsx",
                 "2026/Oystra/Renders/Pool render.jpg", "2026/Oystra/Renders/Lobby render.jpg",
                 "2026/Oystra/Renders/Roof plan render.jpg", "2026/Oystra/Drawings/Site plan.pdf"):
        (gdir / name).write_bytes(b"x")
    G = win.guide
    card = G.card

    def rows_now():
        return [("/".join(r.rel), r.count) for r in G.state.rows] if G.state else None

    def widget(rel):
        return next(w for w in card._row_widgets if "/".join(w.row.rel) == rel)

    def click_step(w, i):
        rect = next(r for _t, r, step in w.parts if step == i)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center().toPoint())

    def settled():
        return G.visible() and not G.state.searching

    win.go(S(gdir))
    win.set_scope("folder")
    win.search_field.setText("plan")
    ok = wait_until(settled, 8000)
    check(ok and rows_now() == [("Contracts/New", 1), ("Contracts/Old", 1), ("Photos/Site", 1), ("2026/Oystra/Drawings", 1),
                                ("2026/Oystra/Renders", 1), ("Drawings/Rev B/Sheets", 3)],
          "Search “plan” in Projects (not there itself): the card lists every folder that holds it, nearest first — "
          + G.describe())
    check(card.isVisible() and card.title.text() == "“plan”" and "8 in 6 folders further down" in card.sub.text(),
          "The floating card shows “plan” · 8 in 6 folders further down")
    sheets_row = widget("Drawings/Rev B/Sheets")
    check([t for t, _r, _s in sheets_row.parts] == ["Projects", "› Drawings", "› Rev B", "› Sheets"],
          "Each row shows its whole path from here: Projects › Drawings › Rev B › Sheets")
    shot("22 sub folder guide.png")
    click_step(sheets_row, 0)
    ok = wait_until(lambda: G.state is not None and G.state.folder.endswith("Drawings") and not G.state.searching, 5000)
    check(ok and win.current_folder == S(gdir / "Drawings") and card.isVisible() and rows_now() == [("Rev B/Sheets", 3)],
          "Clicking “Drawings” in the path goes one step; the card stays and now shows Drawings › Rev B › Sheets — "
          + G.describe())
    check(not win.search_active(), "…going into the folder clears the search box (the card keeps the words)")
    shot("23 sub folder guide, one step down.png")
    click_step(card._row_widgets[0], 0)
    wait_until(lambda: G.state is not None and G.state.folder.endswith("Rev B") and not G.state.searching, 5000)
    check(rows_now() == [("Sheets", 3)], "“Rev B” goes one more step — " + G.describe())
    QTest.mouseClick(card._row_widgets[0], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(60, 14))
    ok = wait_until(lambda: G.state is not None and G.state.arrived, 5000)
    sheets = gdir / "Drawings" / "Rev B" / "Sheets"
    want = sorted(S(sheets / n) for n in ("Ground Plan.pdf", "Roof Plan.pdf", "First Floor Plan.pdf"))
    check(ok and win.current_folder == S(sheets) and sorted(win.canvas.selected_keys()) == want
          and card.eyebrow.text() == "FOUND" and "3 items selected" in card.sub.text(),
          "Reaching Sheets: the 3 plans are selected and the card says “Found · here, in Sheets”")
    shot("24 sub folder guide, found here.png")
    check(wait_until(lambda: G.state is None and not card.isVisible(), 4000), "…and the card closes by itself")
    # straight there, 3 levels down, and step by step through 2026 › Oystra › Renders
    win.go(S(gdir))
    win.search_field.setText("pool")
    wait_until(settled, 8000)
    check(rows_now() == [("2026/Oystra/Renders", 1)], "“pool”: one row, Projects › 2026 › Oystra › Renders")
    QTest.mouseClick(card._row_widgets[0], Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(60, 14))
    renders = gdir / "2026" / "Oystra" / "Renders"
    check(wait_until(lambda: G.state is not None and G.state.arrived, 5000) and win.current_folder == S(renders)
          and win.canvas.selected_keys() == [S(renders / "Pool render.jpg")],
          "Clicking the row goes straight there and selects “Pool render.jpg”")
    G.close()
    win.go(S(gdir))
    win.search_field.clear()
    win.search_field.setText("pool")
    wait_until(settled, 8000)
    click_step(card._row_widgets[0], 0)
    wait_until(lambda: G.state is not None and G.state.folder.endswith("2026") and not G.state.searching, 5000)
    first = rows_now()
    click_step(card._row_widgets[0], 0)
    wait_until(lambda: G.state is not None and G.state.folder.endswith("Oystra") and not G.state.searching, 5000)
    second = rows_now()
    click_step(card._row_widgets[0], 0)
    ok = wait_until(lambda: G.state is not None and G.state.arrived, 5000)
    check(first == [("Oystra/Renders", 1)] and second == [("Renders", 1)] and ok and win.current_folder == S(renders),
          "Step by step: 2026 (card: Oystra › Renders), Oystra (card: Renders), Renders (found)")
    G.close()
    # Esc closes the card first and keeps the search; leaving the start folder closes it
    win.go(S(gdir))
    win.search_field.clear()
    win.search_field.setText("plan")
    wait_until(settled, 8000)
    win.activateWindow()
    QTest.qWaitForWindowActive(win, 2000)      # Esc is a window shortcut: the window must be the active one
    win.canvas.setFocus()
    QTest.keyClick(win.canvas, Qt.Key.Key_Escape)
    check(not G.visible() and not card.isVisible() and win.search_active(), "Esc closes the card (the search stays)")
    win.search_field.setFocus()
    win.search_field.setText("plann")
    win.search_field.setText("plan")
    wait_until(settled, 8000)
    QTest.keyClick(win.search_field, Qt.Key.Key_Escape)
    check(not G.visible() and win.search_active(), "Esc in the search box closes the card too (the search stays)")
    win.search_field.clear()
    win.search_field.setText("plan")
    wait_until(settled, 8000)
    G.step(G.state.rows[-1], 0)     # Drawings
    wait_until(lambda: G.state is not None and not G.state.searching, 5000)
    win.go_up()
    check(wait_until(lambda: settled() and G.state.folder == S(gdir), 5000) and len(G.state.rows) == 6,
          "Going back up to Projects: the card shows all six folders again")
    win.go_up()
    check(not G.visible(), "Going above the folder the search started in closes the card")
    win.go(S(gdir))
    win.search_field.setText("plan")
    wait_until(settled, 8000)
    win.go(S(gdir / "Empty Folder"))
    ok = wait_until(lambda: G.state is not None and G.state.nothing, 5000)
    check(ok and card.back_btn.isVisible() and card.eyebrow.text() == "NOT THIS WAY",
          "Opening a folder with no matches says “this way has no matches” with a Back button")
    shot("25 sub folder guide, not this way.png")
    QTest.mouseClick(card.back_btn, Qt.MouseButton.LeftButton)
    check(wait_until(lambda: G.visible() and G.state.folder == S(gdir) and len(G.state.rows) == 6, 5000),
          "Back returns to Projects with the suggestions")
    win.new_tab(S(gdir))
    check(not G.visible(), "Opening another tab closes the card")
    win.close_tab(win.tab_index)
    # a search found right in this folder needs no guide
    win.go(S(gdir))
    win.search_field.setText("notes")
    wait(900)
    check(not G.visible(), "A match right in this folder: no card")
    win.search_field.clear()
    # limits: depth, size and time (made small here), and stale searches are cancelled
    deep = files / "guide" / "Deep"
    d = deep
    for i in range(1, 17):
        d = d / f"L{i}"
    d.mkdir(parents=True)
    (d / "deep plan.pdf").write_bytes(b"x")
    (deep / "L1" / "L2" / "L3" / "near plan.pdf").write_bytes(b"x")
    win.go(S(deep))
    win.search_field.setText("plan")
    ok = wait_until(settled, 8000)
    check(ok and G.state.limit == "depth" and rows_now() == [("L1/L2/L3", 1)] and "levels down" in card.footer.text(),
          f"It looks {guide_mod.MAX_DEPTH} levels down (well past 3–4) and says so; a match 16 levels down is left out")
    wide = files / "guide" / "Wide"
    for a in range(10):
        for b in range(40):
            (wide / f"Area {a}" / f"Unit {b}").mkdir(parents=True)
            (wide / f"Area {a}" / f"Unit {b}" / "sheet.pdf").write_bytes(b"x")
    (wide / "Area 0" / "wide plan.pdf").write_bytes(b"x")
    old_max, old_secs = guide_mod.MAX_FOLDERS, guide_mod.MAX_SECONDS
    try:
        guide_mod.MAX_FOLDERS = 100
        win.go(S(wide))
        win.search_field.setText("plan")
        ok = wait_until(settled, 8000)
        check(ok and G.state.limit == "size" and "looked through" in card.footer.text().lower(),
              "A big folder: it stops after a set number of folders and says so — " + G.describe())
        guide_mod.MAX_FOLDERS = old_max
        guide_mod.MAX_SECONDS = -1.0      # not 0: the Windows clock moves in 15 ms steps, a quick search ends within one
        tw = guide_mod.GuideWalker()
        res: list = []
        tw.update.connect(lambda serial, r: res.append(r))
        tw.start(S(wide), "unit")
        wait_until(lambda: any(r["done"] for r in res), 8000)
        check(any(r["done"] and r["limit"] == "time" for r in res), "…and after a set time")
    finally:
        guide_mod.MAX_FOLDERS, guide_mod.MAX_SECONDS = old_max, old_secs
    win.search_field.clear()
    win.search_field.setText("sheet")
    ok = wait_until(settled, 8000)
    check(ok and len(G.state.rows) == guide_mod.MAX_ROWS and G.state.folders == 400
          and f"nearest {guide_mod.MAX_ROWS} of 400" in card.footer.text() and card.scroll.height() == 400,
          f"400 folders hold matches: the nearest {guide_mod.MAX_ROWS} are listed (the list scrolls) and the card says so")
    shot("26 sub folder guide, many folders.png")
    G.close()
    win.search_field.clear()
    walker = guide_mod.GuideWalker()
    got: list = []
    walker.update.connect(lambda serial, r: got.append(serial))
    first = walker.start(S(wide), "unit")
    second = walker.start(S(wide), "area")
    wait_until(lambda: second in got, 8000)
    wait(300)
    check(second in got and first not in got, "Typing again cancels the search that was still running")
    win.go(F)

    # --- long days: rebuilding the strip and preview many times must not pile up
    from . import look as _look
    win.canvas.select([f"{F}/R40 render.jpg"])
    wait(300)
    before = len(_look._listeners)
    for i in range(30):
        win.canvas.select([f"{F}/R40 render.jpg"] if i % 2 else [f"{F}/notes.txt"])
        wait(20)
    wait(400)
    check(len(_look._listeners) - before < 40, f"Clicking around does not pile up memory ({len(_look._listeners) - before} extra)")

    # --- Split View: the sidebar opens on the side you are working in
    from PySide6.QtTest import QTest
    side_a, side_b, side_f = (files / "sides" / n for n in ("A", "B", "Fav"))
    for d in (side_a, side_b, side_f):
        d.mkdir(parents=True)
    (side_f / "in favorite.txt").write_text("x", encoding="utf-8")
    A, B, V = S(side_a), S(side_b), S(side_f)
    side = win.sidebar

    def press(widget) -> None:
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
        wait(150)

    def side_row(path: str):
        return next(r for r in side.rows if r.path == path)

    win.go(A)
    win.add_favorites([V, V + "/in favorite.txt"])
    check(side.side_row.isHidden(), "One folder: the sidebar has no Left / Right switch")
    win.set_split_view(True)
    win.right_pane.go(B)
    wait(200)
    check(not side.side_row.isHidden() and side.side_switch.value == "right", "Split View: the switch shows, on the side in use")
    press(side_row(V))
    check(win.right_pane.folder == V and win.current_folder == A and win.right_active, "Right side in use: a favorite opens on the right, the left stays")
    check(side_row(V).selected, "The sidebar marks the right side's folder")
    shot("27 favorites on the right side.png")
    win.right_pane.go_back()
    wait(150)
    check(win.right_pane.folder == B and not side_row(V).selected, "Back on the right returns")
    press(side_row(V + "/in favorite.txt"))
    check(win.right_pane.folder == V and win.right_pane.canvas.selected_keys() == [V + "/in favorite.txt"],
          "A favorite file is shown and selected on the right")
    win.right_pane.go(B)
    press(side.side_switch.buttons["left"])
    check(not win.right_active and side.side_switch.value == "left", "The switch chooses Left")
    press(side_row(V))
    check(win.current_folder == V and win.right_pane.folder == B, "Left side in use: it opens on the left, the right stays")
    press(side.side_switch.buttons["right"])
    check(win.right_active and side.side_switch.value == "right", "The switch chooses Right")
    place = next(r for r in side.rows if not r.fav_id and not r.is_trash and os.path.isdir(r.path))
    press(place)
    check(plat.same(win.right_pane.folder, place.path) and win.current_folder == V, "Locations open on the right too")
    win.set_split_view(False)
    check(side.side_row.isHidden() and not win.right_active, "Split View off: the switch goes away")
    act = next((a for a in win.build_favorite_menu([V]).actions() if a.text() == "Open on the Right Side"), None)
    win.go(A)
    if act:
        win.open_on_right(V)
    wait(200)
    check(act is not None and win.side_by_side() and win.right_active and win.right_pane.folder == V and win.current_folder == A,
          "Right-click, Open on the Right Side starts Split View")
    win.set_theme("photoshop")
    shot("28 favorites on the right side, photoshop.png")
    win.set_theme("standard")
    # Backspace goes back on the side in use
    def backspace() -> None:
        QTest.keyClick(app.focusWidget() or win, Qt.Key.Key_Backspace)
        wait(150)

    win.right_pane.go(B)
    win.right_pane.go(V)
    backspace()
    check(win.right_pane.folder == B and win.current_folder == A, "Backspace goes back on the right, the left stays")
    press(side.side_switch.buttons["left"])
    win.go(V)
    backspace()
    check(win.current_folder == A and win.right_pane.folder == B, "Backspace goes back on the left, the right stays")
    press(side_row(V))
    backspace()
    check(win.current_folder == A, "…also right after a click on a favorite")
    win.set_workspace("favorites")
    backspace()
    check(win.workspace == "browse" and win.current_folder == A, "On the Favorites page it returns to the folder")
    win.search_field.setText("fav")
    win.canvas.setFocus()
    wait(300)
    backspace()
    check(not win.search_active() and win.current_folder == A, "From search results it returns to the folder")
    win.set_split_view(False)
    win.remove_favorites([V, V + "/in favorite.txt"])
    win.go(F)

    # --- a USB stick comes and goes: the sidebar follows by itself (a folder stands in for the stick)
    from . import items as items_mod
    stick = files / "USB DISK"
    (stick / "Photos").mkdir(parents=True)
    real_drives, K = items_mod.drives, S(stick)
    try:
        items_mod.drives = lambda: real_drives() + [items_mod.Place("USB DISK", K, "hard-drive")]
        ok = wait_until(lambda: any(r.path == K for r in side.rows), 8000)
        check(ok and "connected" in win.status_label.text(), "A USB stick shows under Drives by itself — " + win.status_label.text())
        wait(300)
        shot("29 usb stick connected.png")
        row = side_row(K)
        top = row.mapTo(side.scroll.viewport(), row.rect().topLeft()).y()
        check(0 <= top <= side.scroll.viewport().height() - row.height(), "…and is scrolled into view")
        # Eject in its right-click menu
        from . import eject as eject_mod
        real_can, real_eject = eject_mod.can, eject_mod.eject
        eject_mod.can = lambda path: path == K
        texts = [a.text() for a in win.build_place_menu(K).actions()]
        home_texts = [a.text() for a in win.build_place_menu(plat.norm(str(Path.home()))).actions()]
        check("Eject “USB DISK”" in texts and not any(t.startswith("Eject") for t in home_texts), "Right-click on the stick has Eject; other places do not")
        win.set_split_view(True)
        win.go(S(stick / "Photos"))
        win.right_pane.go(K)
        place = next(d for d in win.known_drives if d.path == K)
        eject_mod.eject = lambda path: "a file on it is still open"
        win.eject_drive(place)
        check(win.current_folder != S(stick / "Photos") and win.right_pane.folder != K, "Eject first leaves the drive on both sides")
        wait_until(lambda: not win.ejecting, 5000)
        check(win.current_folder == S(stick / "Photos") and win.right_pane.folder == K and "not ejected" in win.status_label.text(),
              "Could not eject: it says why and goes back — " + win.status_label.text())

        def gone(path):
            items_mod.drives = real_drives
            return ""
        eject_mod.eject = gone
        win.eject_drive(place)
        wait_until(lambda: not win.ejecting, 5000)
        check(not any(r.path == K for r in side.rows) and "take it out" in win.status_label.text(), "Ejected: it leaves the list and says you can take it out")
        shot("29b ejected.png")
        eject_mod.can, eject_mod.eject = real_can, real_eject
        check(not eject_mod.can("C:/" if plat.WIN else "/"), "The PC's own disk can never be ejected")
        usb = {"path": "/dev/sdb", "type": "disk", "rm": True, "hotplug": True, "tran": "usb", "mountpoints": [None],
               "children": [{"path": "/dev/sdb1", "type": "part", "mountpoints": ["/run/media/n/USB DISK"]}]}
        own = {"path": "/dev/nvme0n1", "type": "disk", "rm": False, "hotplug": False, "tran": "nvme", "mountpoints": [None],
               "children": [{"path": "/dev/nvme0n1p3", "type": "part", "mountpoints": ["/", "/home"]}, {"path": "/dev/nvme0n1p4", "type": "part", "mountpoints": ["/mnt/data"]}]}
        check(eject_mod.find_disk("/run/media/n/USB DISK", [own, usb]) is usb and eject_mod.find_disk("/mnt/data", [own, usb]) is None, "Only removable disks are found")
        items_mod.drives = lambda: real_drives() + [items_mod.Place("USB DISK", K, "hard-drive")]
        wait_until(lambda: any(r.path == K for r in side.rows), 8000)
        win.set_split_view(True)
        win.go(S(stick / "Photos"))
        win.right_pane.go(K)
        items_mod.drives = real_drives
        ok = wait_until(lambda: not any(r.path == K for r in side.rows), 8000)
        check(ok and win.current_folder == plat.norm(str(Path.home())) and win.right_pane.folder == plat.norm(str(Path.home())) and "removed" in win.status_label.text(),
              "Taken out: it leaves the list, and both sides that were on it go Home")
    finally:
        items_mod.drives = real_drives
    win.set_split_view(False)
    win.go(F)

    # --- Properties, one item and several together
    from . import copying as copying_mod, properties as prop_mod
    P = files / "Tower A"
    (P / "Drawings" / "Empty").mkdir(parents=True)
    (P / "Drawings" / "plan.dwg").write_bytes(os.urandom(700_000))
    (P / "render.png").write_bytes(b"x" * 300_000)
    (P / "notes.txt").write_text("hello")
    (P / ".hidden").write_text("1")
    d = prop_mod.PropertiesDialog(win, [S(P)])
    d.show()
    ok = wait_until(lambda: d.facts.scan.done and d.facts.details_done, 8000)
    s1 = d.facts.scan
    check(ok and (s1.files, s1.folders, s1.size, s1.empty) == (4, 2, 1_000_006, 1), f"Properties adds up a folder: {s1.files} files, {s1.size:,} bytes")
    wait(400)
    shot("30 properties of a folder.png", d)
    d.accept()
    three = [S(P / "Drawings"), S(P / "render.png"), S(P / "Drawings" / "plan.dwg")]
    d = prop_mod.PropertiesDialog(win, three)
    d.show()
    ok = wait_until(lambda: d.facts.scan.done, 8000)
    s1 = d.facts.scan
    check(ok and (s1.files, s1.size) == (2, 1_000_000), "Several items are added up together, nothing twice")
    wait(400)
    shot("31 properties of several.png", d)
    check("BY KIND" in d.facts.text() and "Drawings" in d.facts.text(), "Copy as Text has everything")
    d.accept()
    d = prop_mod.PropertiesDialog(win, [f"{F}/R40 render.jpg"])
    d.show()
    wait_until(lambda: d.facts.scan.done and d.facts.details_done, 8000)
    wait(500)
    check(any(a == "Dimensions" for a, _ in d.facts.details), "A photo shows its dimensions")
    shot("32 properties of a photo.png", d)
    d.accept()
    m = win.build_item_menu([f"{F}/R40 render.jpg"])
    last = m.actions()[-1]
    m.adjustSize()
    img = m.grab().toImage()
    r = m.actionGeometry(last)
    k = img.devicePixelRatio()
    reds = sum(1 for x in range(int(r.left() * k), int(r.right() * k)) for y in range(int(r.top() * k), int(r.bottom() * k))
               if (c := img.pixelColor(x, y)).red() > 150 and c.green() < 110 and c.blue() < 110)
    check(last.text() == "Properties…" and reds > 40, f"Properties… is last in the right-click menu and red ({reds} red dots)")
    shot("33 right-click menu.png", m)

    # --- copying with a percentage
    big, there = files / "Big copy", files / "Copies"
    big.mkdir()
    there.mkdir()
    for i in range(6):
        (big / f"film {i}.mp4").write_bytes(os.urandom(5_000_000))
    os.utime(big / "film 0.mp4", (1_700_000_000, 1_700_000_000))
    copying_mod.SLOW = 0.12
    seen = []
    win.transfer([S(big)], S(there), "copy")

    def step():
        if win.copies.cards:
            seen.append(win.copies.cards[0].job.percent())
        return bool(seen) and seen[-1] > 40
    wait_until(step, 8000, 20)
    shot("34 copying.png")
    wait_until(lambda: (step(), not win.copies.cards)[1], 15000, 20)
    check(len(set(seen)) > 4 and seen == sorted(seen) and seen[-1] == 100 and not win.copies.cards, f"Copying shows the percentage up to 100 and goes away by itself ({len(set(seen))} steps)")
    same = all((big / f.name).read_bytes() == f.read_bytes() for f in (there / "Big copy").iterdir())
    check(same and int((there / "Big copy" / "film 0.mp4").stat().st_mtime) == 1_700_000_000, "The copy is identical and keeps its dates")
    win.transfer([S(big)], S(there), "copy")
    wait_until(lambda: win.copies.cards and win.copies.cards[0].job.bytes > 0, 5000, 20)
    win.copies.cards[0].button.click()
    wait_until(lambda: not win.copies.cards, 8000)
    check(not (there / "Big copy 2").exists() and (there / "Big copy").exists() and "Stopped" in win.status_label.text(), "Stop removes only the half copy")
    real_same = copying_mod.same_device
    try:                                   # a folder that plays the USB stick
        copying_mod.same_device = lambda a, b: False
        win.transfer([S(big)], S(there), "move")
        wait_until(lambda: not win.copies.cards, 15000)
        check(not big.exists() and len(list((there / "Big copy 2").iterdir())) == 6, "Cut and paste to another drive copies first, then removes the old ones")
    finally:
        copying_mod.same_device = real_same
        copying_mod.SLOW = 0.0

    # --- click, wait, click again: rename in the list
    from PySide6.QtTest import QTest
    for view in ("list", "icons"):
        win.set_view(view)
        win.go(S(P))
        win.activateWindow()
        win.canvas.setFocus()
        wait(600)
        old = S(P / ("notes.txt" if view == "list" else "notes of list.txt"))
        spot = win.canvas._name_rect(old)
        spot = (spot.center() if view == "icons" else QPointF(spot.left() + 12, spot.center().y())).toPoint()

        def tap():
            QTest.mouseClick(win.canvas.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
        tap()
        wait(QApplication.doubleClickInterval() + 200)
        check(win.canvas.editor is None and win.selection_paths() == [old], f"{view}: one click only selects")
        tap()
        ok = wait_until(lambda: win.canvas.editor is not None, 2000)
        check(ok and win.canvas.editor.selectedText() == Path(old).stem, f"{view}: a second click after a pause opens the name")
        shot(f"35 rename in the {view}.png")
        QTest.keyClicks(win.canvas.editor, "wrong")
        QTest.keyClick(win.canvas.editor, Qt.Key.Key_Escape)
        check(win.canvas.editor is None and os.path.exists(old), "Esc keeps the old name")
        wait(600)
        tap()
        wait_until(lambda: win.canvas.editor is not None, 2000)
        QTest.keyClicks(win.canvas.editor, f"notes of {view}")
        QTest.keyClick(win.canvas.editor, Qt.Key.Key_Return)
        new = S(P / f"notes of {view}.txt")
        check(win.canvas.editor is None and os.path.exists(new) and not os.path.exists(old) and win.selection_paths() == [new], "Return keeps the new name")
    win.go(F)

    # --- close and open again: everything is where it was
    def reopen(w):
        w.close()
        w.deleteLater()
        new = MainWindow(Store(data), parse(["--data-dir", str(data), "--private-clipboard", "--no-welcome"]))
        new.show()
        wait(900)
        return new
    win.new_tab(S(P))
    win.go(S(P / "Drawings"))
    win.set_split_view(True)
    win.right_pane.go(F)
    win.right_pane.canvas.select([f"{F}/R40 render.jpg"])
    win.canvas.select([S(P / "Drawings" / "plan.dwg")])
    win.right_pane.canvas.setFocus()
    win._activate_pane(True)
    n_tabs = len(win.tabs)
    win = reopen(win)
    r = win.right_pane
    check(win.workspace == "browse" and len(win.tabs) == n_tabs and win.current_folder == S(P / "Drawings"), "Reopened: the same tabs and the same folder")
    check(win.side_by_side() and r.folder == F and win.right_active, "…Split View with the right folder, and the right side still in use")
    check(win.canvas.selected_keys() == [S(P / "Drawings" / "plan.dwg")] and r.canvas.selected_keys() == [f"{F}/R40 render.jpg"], "…and the selection on both sides")
    seen = r.canvas._name_rect(f"{F}/R40 render.jpg")
    bottom = r.widget.height() - r.dock.geometry().bottom()
    check(0 < seen.center().y() < r.canvas.viewport().height() and 0 <= bottom < 40, "…scrolled to it, with the toolbar at the bottom")
    shot("36 reopened.png")
    win._activate_pane(False)
    win.go_back()
    check(win.current_folder == S(P), "…and Back still knows the way")
    # Detail View: the right side shows what is inside the folder picked on the left
    win.go(F)
    win.canvas.select([])
    win.second_buttons["detail"].click()
    r = win.right_pane
    check(win.second_panel() == "detail" and r.idle and not win.second_buttons["split"].isChecked() and win.second_buttons["detail"].isChecked(),
          "Detail View waits for a folder to be picked")
    shot("37 detail view, nothing picked.png")
    win.use_side(True)
    check(not win.right_active, "…and the empty right side cannot be used")
    win.canvas.select([S(P)])
    wait_until(lambda: not r.idle, 3000)
    check(r.folder == S(P) and S(P / "Drawings") in r.canvas.index and win.current_folder == F, "A picked folder shows its sub folders and files on the right")
    check(not r.can_go_up() and not r.back and win.sidebar.side_row.isHidden(), "…Up stops at the picked folder, and the sidebar opens on the left")
    check(win.left_nav.isVisible() and not win.nav_host.isVisible() and win.left_address.text() == plat.native(F)
          and win.chip_scroll.isVisible(), "Two panels: Back, Up and the path are inside the left panel too, not in the top bar")
    top = lambda w: w.mapTo(win, QPoint(0, 0)).y()
    check(abs(top(win.canvas) - top(r.canvas)) <= 2 and abs(top(win.left_address) - top(r.address)) <= 2,
          f"…in line with the right panel ({top(win.canvas)} / {top(r.canvas)})")
    r.open_item(S(P / "Drawings"))
    check(r.folder == S(P / "Drawings") and r.can_go_up() and r.address.text().endswith("›  Drawings") and win.canvas.selected_keys() == [S(P)], "…going deeper on the right")
    wait(300)
    check(r.folder == S(P / "Drawings"), "…and it stays there")
    shot("38 detail view.png")
    win = reopen(win)
    r = win.right_pane
    wait(300)
    check(win.second_panel() == "detail" and r.folder == S(P / "Drawings") and win.canvas.selected_keys() == [S(P)], "Reopened: Detail View on the same folders")
    win.canvas.select([f"{F}/R40 render.jpg"])
    wait_until(lambda: r.idle, 3000)
    check(r.idle, "A picked file: the hint shows")
    win.open_on_right(S(P))
    win.canvas.select([S(P)])
    win.right_pane.go(F)
    wait(300)
    check(win.second_panel() == "split" and r.folder == F and r.address.text() == plat.native(F), "Split View: the right side is on its own again")
    # the columns of the list: drag the line between two headings, on each side
    win.set_view("list")
    win.settings["columns"] = [90, 70, 60]
    r.columns = [90, 70, 60]
    wait(200)
    for canvas, get in ((win.canvas, lambda: win.settings["columns"]), (r.canvas, lambda: r.columns)):
        side_name = "left" if canvas is win.canvas else "right"
        other = list(r.columns if canvas is win.canvas else win.settings["columns"])
        head = next(h[0] for h in canvas.headers if h[1] == "\x00columns")
        edges = dict(canvas.d.column_edges(head))
        before = list(get())
        first = "kind" if "kind" in edges else "date"
        y = head.center().y() - canvas._off()

        def pull(key, dx):
            x = dict(canvas.d.column_edges(head))[key]
            QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(round(x), round(y)))
            canvas._drag_edge(QPointF(round(x) + dx, y))
            QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(round(x) + dx, round(y)))
        pull("size", 8)
        check(get() == [before[0], before[1] + 8, before[2] - 8], f"Drag the line between Modified and Size ({side_name}): {before} to {get()}")
        pull(first, 12)
        i = ("kind", "date").index(first)
        check(get()[i] == before[i] + (8 if i else 0) - 12, "…and the line after Name gives Name more room")
        now = canvas.d._columns(head)
        check(list(now) == ["name", *[k for k in ("kind", "date", "size") if k in edges]], "…and no other column comes in")
        pull("size", 5000)
        check(get()[2] == 48, "…a column never disappears")
        check((r.columns if canvas is win.canvas else win.settings["columns"]) == other, "…the other side keeps its own widths")
    shot("41 columns.png")
    QTest.mouseDClick(r.canvas.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(round(dict(r.canvas.d.column_edges(head))["size"]), round(y)))
    check(r.columns == [150, 140, 84], "A double-click on a line: the standard widths")
    win.settings["columns"] = [150, 140, 84]
    win.set_view("icons")
    win.left_address.setText(plat.native(S(P / "Drawings")))
    win.left_address.returnPressed.emit()
    check(win.current_folder == S(P / "Drawings") and win.left_buttons[0].isEnabled(), "A path typed on the left opens there")
    win.left_buttons[0].click()
    check(win.current_folder == F, "…and its Back button goes back")
    win.search_field.setText("plan")
    wait_until(lambda: win.search_active() and not win.search_running, 5000)
    shot("39 two panels, search.png")
    win.search_field.clear()
    wait(300)
    win.set_split_view(False)
    check(win.nav_host.isVisible() and not win.left_nav.isVisible() and not win.chip_scroll.isVisible() and win.chips_host.isVisible(),
          "One panel: they are back in the top bar")
    shot("40 one panel.png")
    win.search_field.setText("plan")
    wait_until(lambda: win.search_active() and not win.search_running, 5000)
    win = reopen(win)
    check(win.search_field.text() == "plan" and win.search_active() and not win.side_by_side(), "A search is still there, and Split View stays off when it was off")
    win.search_field.clear()
    win.set_workspace("favorites")
    win = reopen(win)
    check(win.workspace == "favorites", "The Favorites page opens again when you left from there")
    win.set_workspace("browse")
    win.go(S(P / "Drawings" / "Empty"))
    win.close()
    shutil.rmtree(P)
    win = reopen(win)
    check(win.current_folder == F, "A folder that is gone meanwhile: the nearest one opens")

    # --- Photoshop Style
    win.canvas.select([f"{F}/R40 render.jpg"])
    win.set_theme("photoshop")
    shot("14 photoshop style.png")
    win.set_theme("standard")

    win.close()
    _report(out)
    return 0 if all(ok for ok, _ in RESULTS) else 1
