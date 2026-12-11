"""Start Nour Files.  nour-files [folder]   (see --help for the test switches)"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .plat import norm


def parse(argv: list[str]):
    ap = argparse.ArgumentParser(prog="nour-files", description="Nour Files — folders, favorites and previews.")
    ap.add_argument("folder", nargs="?", help="open this folder in Browse")
    ap.add_argument("--data-dir", help="keep settings and favorites here (tests)")
    ap.add_argument("--open", help="open this folder")
    ap.add_argument("--workspace", choices=["favorites", "browse"])
    ap.add_argument("--view", choices=["list", "icons"])
    ap.add_argument("--select", action="append", default=[])
    ap.add_argument("--tab", dest="tabs", action="append", default=[])
    ap.add_argument("--search")
    ap.add_argument("--scope", choices=["folder", "subfolders", "favorites", "computer"])
    ap.add_argument("--theme", choices=["standard", "photoshop"])
    ap.add_argument("--group", choices=["none", "kind", "date"])
    ap.add_argument("--sort", choices=["name", "kind", "modified", "created", "size"])
    ap.add_argument("--desc", action="store_true")
    ap.add_argument("--kind")
    ap.add_argument("--size", help="window size, e.g. 1400x880")
    ap.add_argument("--expand", action="store_true", help="open with the preview enlarged")
    ap.add_argument("--pdf-steps", type=int, default=0, help="Page Down this many times (tests)")
    ap.add_argument("--no-welcome", action="store_true")
    ap.add_argument("--private-clipboard", action="store_true", help="never touch the real clipboard (tests)")
    ap.add_argument("--screenshot", help="save a picture of the window here, then quit")
    ap.add_argument("--delay", type=int, default=1800, help="milliseconds before --screenshot")
    ap.add_argument("--selftest", metavar="DIR", help="run the built-in checks, pictures go in DIR")
    ap.add_argument("--version", action="store_true")
    o = ap.parse_args(argv)
    if o.folder and not o.open:
        o.open = o.folder
    if o.open:
        o.open = norm(os.path.abspath(os.path.expanduser(o.open)))
        if os.path.isfile(o.open):
            o.select.append(o.open)
            o.open = norm(os.path.dirname(o.open))
        o.workspace = o.workspace or "browse"
    o.select = [norm(os.path.abspath(os.path.expanduser(s))) for s in o.select]
    o.tabs = [norm(os.path.abspath(os.path.expanduser(t))) for t in o.tabs]
    if o.size:
        w, _, h = o.size.lower().partition("x")
        o.size = (int(w), int(h))
    return o


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    opts = parse(argv)
    from . import APP_ID, APP_NAME, VERSION
    if opts.version:
        print(f"{APP_NAME} {VERSION}")
        return 0
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    from PySide6.QtCore import QCoreApplication, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setOrganizationName("Richmind")
    QGuiApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    from . import apps, look
    look.load_fonts()
    apps.setup_icon_theme()
    app.setWindowIcon(look.app_icon())

    if opts.selftest:
        from .selftest import run
        return run(app, Path(opts.selftest))

    from .store import Store
    from .window import MainWindow
    store = Store(Path(opts.data_dir) if opts.data_dir else None)
    win = MainWindow(store, opts)
    win.show()
    if opts.expand:
        QTimer.singleShot(400, win.toggle_expanded)
    if opts.pdf_steps:
        def steps(n=opts.pdf_steps):
            for _ in range(n):
                win.preview.pdf_step(1)
            QTimer.singleShot(900, lambda: print(f"PDF page {win.preview.pdf_page + 1} of {win.preview.pdf_pages}",
                                                 flush=True))
        QTimer.singleShot(1200, steps)
    if opts.screenshot:
        def shoot():
            win.grab().save(opts.screenshot)
            print(f"saved {opts.screenshot}", flush=True)
            win.close()
            app.quit()
        QTimer.singleShot(opts.delay, shoot)
    elif not opts.no_welcome and not win.settings["welcomed"]:
        def welcome():
            from .dialogs import WelcomeDialog
            WelcomeDialog(win).exec()
            win.settings["welcomed"] = True
            win.save_settings()
        QTimer.singleShot(500, welcome)
    code = app.exec()
    win.bg.wait(5000)
    return code


if __name__ == "__main__":
    sys.exit(main())
