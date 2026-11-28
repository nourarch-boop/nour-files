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

RESULTS: list[tuple[bool, str]] = []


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


def _run(app, files: Path, data: Path, shots: Path, out: Path) -> int:
    from . import apps, dialogs, ops
    from .__main__ import parse
    from .store import Store
    from .window import MainWindow

    info = make_files(files)
    F = str(files)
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

    # --- video and sound (Qt Multimedia with its own FFmpeg)
    try:
        from PySide6.QtMultimedia import QMediaPlayer
        player_ok = win.preview.video.ok and QMediaPlayer().isAvailable()
    except Exception:
        player_ok = False
    check(player_ok, "The video player is available (Qt Multimedia)")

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

    # --- trash (Linux; on a Mac the real Trash would be used, so it is skipped there)
    if sys.platform.startswith("linux"):
        victim = files / "old draft.txt"
        victim.write_text("x")
        win.load_folder()
        win.canvas.select([str(victim)])
        win.trash_selection()
        trash = Path(os.environ["XDG_DATA_HOME"]) / "Trash" / "files" / "old draft.txt"
        check(wait_until(lambda: idle() and trash.exists() and not victim.exists(), 10000), "Move to Trash uses the desktop Trash")
        win.undo_last()
        check(wait_until(lambda: idle() and victim.exists(), 10000), "Put back restores it")
    else:
        check(True, "Trash test skipped on this Mac (runs on Linux)")

    # --- Open With: apps from .desktop files, Always → mimeapps.list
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
    check(wait_until(lambda: idle() and record.exists(), 10000), "Set as Desktop Wallpaper hands the picture to KDE")
    given = Path(record.read_text(encoding="utf-8")) if record.exists() else Path("/missing")
    check(given.parent == apps.wallpaper_folder() and given.read_bytes() == Path(photo).read_bytes(),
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
    win.go(str(sdir))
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
    win.rename_series([str(sdir / "Lobby 1.jpg"), str(sdir / "Lobby 2.jpg")], "Lobby", 2, False)
    check((sdir / "Lobby 2.jpg").read_bytes() == first_bytes and (sdir / "Lobby 3.jpg").exists()
          and not (sdir / "Lobby 1.jpg").exists(), "Shifting numbers (1→2, 2→3) never overwrites a file")
    plan = ops.series_plan([str(sdir / "IMG_2003.jpg")] + [str(sdir / "IMG_2004.jpg")], "Lobby", 2, False)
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

    # --- Photoshop Style
    win.canvas.select([f"{F}/R40 render.jpg"])
    win.set_theme("photoshop")
    shot("14 photoshop style.png")
    win.set_theme("standard")

    win.close()
    _report(out)
    return 0 if all(ok for ok, _ in RESULTS) else 1
