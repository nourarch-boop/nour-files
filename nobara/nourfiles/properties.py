"""Properties: everything about one item, or about all the selected items together (the same as Properties.swift).

Right-click ▸ Properties… (red, last in every menu) or Alt+Return. Counting runs in the background and fills the window
live; closing it stops the count. Files that are only in the cloud are counted, never opened, so nothing is downloaded.
"""
from __future__ import annotations

import os
import stat
import threading
import time
from collections import Counter
from datetime import datetime

from PySide6.QtCore import QRectF, QSize, Qt, QStorageInfo, QTimer, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from . import apps, dialogs, glyphs, look, ops, plat
from .items import CATEGORY_TITLES, category_of, ext_of, fmt_date, fmt_size, make_item, plural

COLORS = {"document": "#245fb7", "folder": "#245fb7", "image": "#d08a2e", "pdf": "#b93642", "drawing": "#19804b", "video": "#157d95",
          "audio": "#b32463", "archive": "#5c48b9", "app": "#515d6d", "other": "#9aa0a6"}
_CLOUD = 0x400000 | 0x1000 | 0x40000       # Windows: recall on data access, offline, recall on open


def n(v: int, word: str) -> str:
    return f"{v:,} {word}" + ("" if v == 1 else "s")


class Scan:
    """Counts on its own thread; the window reads the numbers."""

    def __init__(self, paths: list[str]):
        self.files = self.folders = self.hidden = self.empty = self.unreadable = 0
        self.size = self.disk = self.cloud_files = self.cloud_size = 0
        self.kinds: dict[str, list] = {}          # category: [files, size, Counter of extensions]
        self.largest: list[tuple[int, str]] = []
        self.newest = self.oldest = None          # (time, path)
        self.per_item: dict[str, list] = {p: [0, 0] for p in paths}
        self.done = self.stop = False
        self._known: dict[str, str] = {}
        # in search results a folder and something inside it can both be selected: count it once
        self.tops = [p for p in paths if not any(q != p and plat.inside(p, q) for q in paths)]

    def start(self) -> "Scan":
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def run(self) -> None:
        for top in self.tops:
            self._item(top, self.per_item[top], None, True)
            if self.stop:
                return
        self.done = True

    def _item(self, path: str, share: list, dev: int | None, top: bool = False) -> None:
        stack = [(path, top)]
        while stack and not self.stop:
            path, top = stack.pop()
            try:
                st = os.lstat(path)
            except OSError:
                self.unreadable += 1
                continue
            name = os.path.basename(path)
            if not top and plat.hidden(name, st):
                self.hidden += 1
            if stat.S_ISDIR(st.st_mode) and not os.path.isjunction(path):
                if dev is None:
                    dev = st.st_dev
                elif st.st_dev != dev:            # another drive that hangs in this folder
                    continue
                if not top:
                    self.folders += 1
                try:
                    names = os.listdir(path)
                except OSError:
                    self.unreadable += 1
                    continue
                if not names:
                    self.empty += 1
                stack.extend((os.path.join(path, x), False) for x in names)
                continue
            self._file(path, name, st, share)

    def _file(self, path: str, name: str, st, share: list) -> None:
        size = st.st_size if stat.S_ISREG(st.st_mode) else 0
        cloud = bool(getattr(st, "st_file_attributes", 0) & _CLOUD)
        self.files += 1
        self.size += size
        self.disk += 0 if cloud else _on_disk(path, st, size)
        share[0] += 1
        share[1] += size
        if cloud:
            self.cloud_files += 1
            self.cloud_size += size
        ext = ext_of(name)
        cat = self._known.get(ext)
        if cat is None:
            cat = self._known[ext] = category_of(ext, False, path if ext else "")
        k = self.kinds.get(cat)
        if k is None:
            k = [0, 0, Counter()]
            self.kinds = {**self.kinds, cat: k}
        k[0] += 1
        k[1] += size
        k[2][ext] += 1
        if len(self.largest) < 6 or size > self.largest[-1][0]:
            self.largest = sorted(self.largest + [(size, path)], reverse=True)[:6]
        if not name.startswith("."):
            t = st.st_mtime
            if self.newest is None or t > self.newest[0]:
                self.newest = (t, path)
            if self.oldest is None or t < self.oldest[0]:
                self.oldest = (t, path)

    def shares(self) -> list[tuple[str, list]]:
        return sorted(self.kinds.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))


def _on_disk(path: str, st, size: int) -> int:
    blocks = getattr(st, "st_blocks", None)
    if blocks is not None:
        return blocks * 512
    if plat.WIN:
        import ctypes
        fn = ctypes.windll.kernel32.GetCompressedFileSizeW
        fn.argtypes, fn.restype = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)], ctypes.c_ulong
        high = ctypes.c_ulong(0)
        low = fn(plat.native(path), ctypes.byref(high))
        if low != 0xFFFFFFFF:
            return (high.value << 32) + low
    return size


# ---------------------------------------------------------------- the words

def about_file(it) -> list[tuple[str, str]]:
    """Details that need the file itself (read on the scan's thread, never for files that are only in the cloud)."""
    rows: list[tuple[str, str]] = []
    try:
        if it.category == "image":
            r = QImageReader(it.path)
            r.setAutoTransform(True)
            s = r.size()
            if s.isValid():
                rows.append(("Dimensions", f"{s.width()} × {s.height()} px  ·  {s.width() * s.height() / 1e6:.1f} MP"))
        elif it.ext == "pdf":
            import pymupdf
            from .preview import paper_name
            with pymupdf.open(it.path) as doc:
                rows.append(("Pages", str(doc.page_count)))
                if doc.page_count:
                    b = doc.load_page(0).rect
                    w, h = b.width / 72 * 25.4, b.height / 72 * 25.4
                    name = paper_name(w, h)
                    rows.append(("Paper", f"{w:.0f} × {h:.0f} mm" + (f"  ·  {name}" if name else "")))
                for key, title in (("title", "Title"), ("author", "Author"), ("creator", "Made with")):
                    if (doc.metadata or {}).get(key):
                        rows.append((title, doc.metadata[key]))
        elif ops.can_unzip(it.path):
            info = ops.archive_contents(it.path, 12)
            if "error" not in info:
                rows.append(("Contains", f"{plural(info['files'], 'file')}  ·  {fmt_size(info['size'])} unpacked"))
    except Exception:       # a damaged file still has its other properties
        pass
    return rows


def _owner(st) -> str:
    bits = stat.filemode(st.st_mode)[1:]
    try:
        import pwd
        return f"{pwd.getpwuid(st.st_uid).pw_name}  ·  {bits}"
    except (ImportError, KeyError):
        return ""


def _ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    for limit, unit, word in ((60, 1, "second"), (3600, 60, "minute"), (86400, 3600, "hour"), (86400 * 30, 86400, "day"),
                              (86400 * 365, 86400 * 30, "month"), (float("inf"), 86400 * 365, "year")):
        if s < limit:
            return f"{plural(int(s // unit), word)} ago"
    return ""


class Facts:
    """What the window says; also the text for Copy as Text."""

    def __init__(self, win, paths: list[str]):
        self.win, self.paths = win, paths
        self.items = [i for i in (make_item(p) for p in paths) if i is not None]
        self.one = self.items[0] if len(paths) == 1 and self.items else None
        self.many = len(paths) > 1 or (self.one is not None and self.one.is_dir)
        self.details: list[tuple[str, str]] = []
        self.details_done = False
        self.scan = Scan(paths)
        self.about, self.dates, self.access = [], [], []
        self._read()

    def start(self) -> None:
        self.scan.start()
        it = self.one

        def read():
            if it is not None and not it.is_dir and not self.cloud:
                self.details = about_file(it)
            self.details_done = True
        threading.Thread(target=read, daemon=True).start()

    def _read(self) -> None:
        win, paths, it = self.win, self.paths, self.one
        self.cloud = False
        if it is not None:
            try:
                st = os.lstat(it.path)
            except OSError:
                st = None
            self.cloud = st is not None and bool(getattr(st, "st_file_attributes", 0) & _CLOUD)
            self.about.append(("Kind", it.kind + (f"  (.{it.ext})" if it.ext and not it.is_dir else "")))
            if it.is_dir:
                try:
                    names = [x for x in os.listdir(it.path) if not plat.hidden(x)]
                    dirs = sum(1 for x in names if os.path.isdir(os.path.join(it.path, x)))
                    self.about.append(("Directly inside", f"{n(dirs, 'folder')}, {n(len(names) - dirs, 'file')}" if names else "Nothing"))
                except OSError:
                    pass
            elif not plat.WIN and not ops.is_mac():
                app = apps.default_app(it.path)
                if app is not None:
                    self.about.append(("Opens with", app.name))
            self.about.append(("Path", plat.native(it.path)))
            if it.link:
                try:
                    self.about.append(("Points to", os.readlink(it.path)))
                except OSError:
                    pass
            color = win.folder_color(it.path) if it.is_dir else None
            if color:
                self.about.append(("Colour", color.name().upper()))
            if self.cloud:
                self.about.append(("Cloud", "Only in the cloud, not on this PC"))
            if it.created:
                self.dates.append(("Created", fmt_date(it.created, True)))
            self.dates.append(("Changed", fmt_date(it.modified, True)))
            if st is not None and st.st_atime:
                self.dates.append(("Last opened", fmt_date(st.st_atime, True)))
        else:
            kinds = Counter(i.kind for i in self.items).most_common()
            text = "\n".join(f"{c} × {k}" for k, c in kinds[:6]) + (f"\n… and {len(kinds) - 6} more kinds" if len(kinds) > 6 else "")
            self.about.append(("Kinds", text))
            places = {plat.parent(p) for p in paths}
            self.about.append(("Where", plat.native(places.pop()) if len(places) == 1 else f"{len(places)} different folders"))
            for title, ts in (("Created", [i.created for i in self.items if i.created]), ("Changed", [i.modified for i in self.items if i.modified])):
                if ts:
                    a, b = fmt_date(min(ts)), fmt_date(max(ts))
                    self.dates.append((title, a if a == b else f"{a}  to  {b}"))
        count = len(paths)
        writable, readable = sum(os.access(p, os.W_OK) for p in paths), sum(os.access(p, os.R_OK) for p in paths)
        self.access.append(("You can", ("Not read it" if count == 1 else f"Not read {count - readable} of them") if readable < count else
                            "Read and change" if writable == count else "Read only" if not writable else f"Read all, change {writable} of {count}"))
        if it is not None and st is not None and _owner(st):
            self.access.append(("Owner", _owner(st)))
        fav = sum(bool(win.is_favorite(p)) for p in paths)
        self.access.append(("Favorite", "No" if not fav else "Yes" if count == 1 else f"{fav} of {count}"))
        info = QStorageInfo(paths[0])
        if info.isValid() and info.bytesTotal() > 0:
            name = info.name() or info.displayName()
            self.access.append(("Drive", f"{name}  ·  {fmt_size(info.bytesAvailable())} free of {fmt_size(info.bytesTotal())}"))
            self.access.append(("Format", bytes(info.fileSystemType().data()).decode(errors="replace")))

    @property
    def title(self) -> str:
        return (self.one.name if self.one else os.path.basename(self.paths[0])) if len(self.paths) == 1 else f"{len(self.paths):,} items together"

    @property
    def sentence(self) -> str:
        if self.one is not None:
            return f"{self.one.kind}  ·  in {plat.native(plat.parent(self.one.path))}"
        dirs = sum(i.is_dir for i in self.items)
        files = len(self.items) - dirs
        return " and ".join(x for x in (n(dirs, "folder") if dirs else "", n(files, "file") if files else "") if x) + " selected, added up"

    def inside(self) -> list[tuple[str, str]]:
        s, rows = self.scan, []
        if not self.many:
            return rows
        if s.newest:
            rows.append(("Newest file", f"{os.path.basename(s.newest[1])}\n{fmt_date(s.newest[0], True)}"))
        if s.oldest and s.files > 1:
            rows.append(("Oldest file", f"{os.path.basename(s.oldest[1])}\n{fmt_date(s.oldest[0], True)}"))
        if s.files > 1:
            rows.append(("Average file", fmt_size(s.size // s.files)))
        if s.empty:
            rows.append(("Empty folders", f"{s.empty:,}"))
        if s.hidden:
            rows.append(("Hidden", n(s.hidden, "item")))
        if s.cloud_files:
            rows.append(("Cloud only", f"{n(s.cloud_files, 'file')}  ·  {fmt_size(s.cloud_size)}"))
        if s.unreadable:
            rows.append(("No access", n(s.unreadable, "item")))
        return rows

    def sections(self) -> list[tuple[str, list]]:
        return [x for x in (("About", self.about), ("Details", self.details), ("Inside", self.inside()),
                            ("Dates", self.dates), ("Access and drive", self.access)) if x[1]]

    def by_size(self) -> list[tuple[int, str]]:
        return sorted(((v[1], p) for p, v in self.scan.per_item.items()), reverse=True)

    def text(self) -> str:
        s = self.scan
        out = [self.title, self.sentence, "", f"Size: {fmt_size(s.size)} ({s.size:,} bytes)", f"On this PC: {fmt_size(s.disk)}"]
        if self.many:
            out.append(f"Contents: {n(s.files, 'file')}, {n(s.folders, 'folder')}")
        for title, rows in self.sections():
            out += ["", title.upper()] + [f"{a}: {b}".replace("\n", ", ") for a, b in rows]
        if self.many and s.files > 1:
            out += ["", "BY KIND"] + [f"{CATEGORY_TITLES[k]}: {n(v[0], 'file')}, {fmt_size(v[1])}" for k, v in s.shares()]
        if len(self.paths) > 1:
            out += ["", "ITEMS"] + [f"{os.path.basename(p)}: {fmt_size(z)}" for z, p in self.by_size()]
        return "\n".join(out)


# ---------------------------------------------------------------- the window

def _label(text: str, size: float = 12.5, color: str = "text", weight=None, wrap: bool = False) -> QLabel:
    x = QLabel(text)
    x.setTextFormat(Qt.TextFormat.PlainText)
    x.setFont(look.ui(size, weight) if weight else look.ui(size))
    x.setStyleSheet(f"color: {look.p.hex[color]}; background: transparent;")
    x.setWordWrap(wrap)
    return x


class _Well(QWidget):
    """The picture: a thumbnail or the folder; for several items, a small fan of the first ones."""

    def __init__(self, win, items):
        super().__init__()
        self.win, self.items = win, items[:3]
        self.setFixedSize(176, 148)

    def paintEvent(self, _):  # noqa: N802
        from .delegates import draw_picture
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(look.p.border)
        p.setBrush(look.p.canvas)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.p.r(14), look.p.r(14))
        fan = len(self.items) > 1
        size = 84 if fan else 112
        for i in range(len(self.items) - 1, -1, -1):
            it = self.items[i]
            p.save()
            p.translate(88 + (i * 30 - 30 if fan else 0), 74)
            p.rotate(i * 9 - 9 if fan else 0)
            box = QRectF(-size / 2, -size / 2, size, size)
            if it.is_dir:
                glyphs.folder(p, box, self.win.folder_color(it.path), name=it.name)
            else:
                draw_picture(p, self.win.ctx, it, box)
            p.restore()


class _KindBar(QWidget):
    def __init__(self):
        super().__init__()
        self.shares: list = []
        self.setFixedHeight(12)

    def paintEvent(self, _):  # noqa: N802
        from PySide6.QtGui import QPainterPath
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 6, 6)
        p.setClipPath(clip)
        p.fillRect(self.rect(), look.p.inset)
        total = max(1, sum(v[1] for _, v in self.shares))
        x = 0.0
        for k, v in self.shares:
            w = (self.width() - 2 * len(self.shares)) * v[1] / total
            if w >= 1:
                p.fillRect(QRectF(x, 0, w, 12), QColor(COLORS[k]))
                x += w + 2


class _Dot(QWidget):
    def __init__(self, color: str):
        super().__init__()
        self.color = color
        self.setFixedSize(9, 9)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(self.rect())


class _SizeRow(QWidget):
    """One file with its size as a soft bar behind it; a click shows it in its folder."""
    clicked = Signal(str)

    def __init__(self, path: str, size: int, part: float, note: str):
        super().__init__()
        self.path, self.size_, self.part, self.note = path, size, part, note
        self.setFixedHeight(27)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Show “{os.path.basename(path)}” in its folder")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, 27)

    def enterEvent(self, _):  # noqa: N802
        self.update()

    def leaveEvent(self, _):  # noqa: N802
        self.update()

    def mouseReleaseEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit(self.path)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        rad = look.p.r(7)
        if self.underMouse():
            p.setBrush(look.p.surface_alt)
            p.drawRoundedRect(r, rad, rad)
        p.setBrush(look.p.accent_soft)
        p.drawRoundedRect(QRectF(r.left(), r.top(), max(4.0, r.width() * self.part), r.height()), rad, rad)
        mid = Qt.AlignmentFlag.AlignVCenter
        p.setPen(look.p.text)
        p.setFont(look.ui(12, look.SEMI))
        text = fmt_size(self.size_)
        w = p.fontMetrics().horizontalAdvance(text) + 14
        p.drawText(r.adjusted(0, 0, -10, 0), mid | Qt.AlignmentFlag.AlignRight, text)
        p.setFont(look.ui(12.5))
        room = r.width() - w - 24
        name = p.fontMetrics().elidedText(os.path.basename(self.path), Qt.TextElideMode.ElideMiddle, int(room))
        p.drawText(r.adjusted(10, 0, 0, 0), mid | Qt.AlignmentFlag.AlignLeft, name)
        x = p.fontMetrics().horizontalAdvance(name) + 20
        if room - x > 40:
            p.setFont(look.ui(11.5))
            p.setPen(look.p.muted)
            p.drawText(r.adjusted(x, 0, 0, 0), mid | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(self.note, Qt.TextElideMode.ElideLeft, int(room - x)))


class PropertiesDialog(dialogs.NourDialog):
    def __init__(self, win, paths: list[str]):
        self.facts = Facts(win, paths)
        super().__init__(win, "Nour Files  /  Properties  /  Alt+Return", self.facts.title, "Done", "check", cancel=False, width=780)
        self.win = win
        self.headline.setTextFormat(Qt.TextFormat.PlainText)
        self.body.addWidget(_label("", 12.5, "muted"))
        sentence = self.body.itemAt(0).widget()
        sentence.setText(sentence.fontMetrics().elidedText(self.facts.sentence, Qt.TextElideMode.ElideMiddle, 720))

        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, #propPage { background: transparent; }")
        page = QWidget()
        page.setObjectName("propPage")
        self.page = QVBoxLayout(page)
        self.page.setContentsMargins(0, 6, 8, 4)
        self.page.setSpacing(18)
        self.scroll.setWidget(page)
        self.body.addWidget(self.scroll)

        top = QHBoxLayout()
        top.setSpacing(14)
        self.well = _Well(win, self.facts.items)
        top.addWidget(self.well)
        tiles = QGridLayout()
        tiles.setSpacing(10)
        self.tiles = [self._tile() for _ in range(4)]
        for i, t in enumerate(self.tiles):
            tiles.addWidget(t[0], i // 2, i % 2)
        tiles.setColumnStretch(0, 1)
        tiles.setColumnStretch(1, 1)
        top.addLayout(tiles, 1)
        self.page.addLayout(top)

        self.kinds = QWidget()
        k = QVBoxLayout(self.kinds)
        k.setContentsMargins(0, 0, 0, 0)
        k.setSpacing(10)
        k.addWidget(look.SectionLabel("What takes the space"))
        self.bar = _KindBar()
        k.addWidget(self.bar)
        self.legend = QGridLayout()
        self.legend.setHorizontalSpacing(28)
        self.legend.setVerticalSpacing(6)
        self.legend.setColumnStretch(0, 1)
        self.legend.setColumnStretch(1, 1)
        k.addLayout(self.legend)
        self.page.addWidget(self.kinds)

        columns = QHBoxLayout()
        columns.setSpacing(28)
        self.columns = [QVBoxLayout(), QVBoxLayout()]
        for c in self.columns:
            c.setSpacing(0)
            columns.addLayout(c, 1)
        self.page.addLayout(columns)
        self.lists = QVBoxLayout()
        self.lists.setSpacing(2)
        self.page.addLayout(self.lists)
        self.page.addStretch(1)

        self.copy_btn = look.quiet("Copy as Text", "copy")
        self.copy_btn.clicked.connect(self._copy)
        path_btn = look.quiet("Copy Path" if len(paths) == 1 else "Copy Paths", "link")
        path_btn.clicked.connect(lambda: win.copy_paths(paths))
        show_btn = look.quiet("Show in Folder", "folder-search")
        show_btn.clicked.connect(lambda: win.reveal(paths))
        for b in (self.copy_btn, path_btn, show_btn):
            b.setAutoDefault(False)
            self.extra.addWidget(b)

        self._shown = None
        self.facts.start()
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        win.thumbs.ready.connect(self._picture)
        self._fill()

    def _tile(self):
        f = QFrame()
        f.setStyleSheet(f"QFrame {{ background: {look.p.hex['inset']}; border-radius: {look.p.r(12):.0f}px; border: 0; }}")
        f.setFixedHeight(69)
        f.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(f)
        lay.setContentsMargins(13, 7, 13, 7)
        lay.setSpacing(1)
        cap, value, note = look.SectionLabel("", 10), _label("", 18, weight=look.SEMI), _label("", 11, "muted")
        for w in (cap, value, note):
            lay.addWidget(w)
        return f, cap, value, note

    def _set_tile(self, i: int, cap: str, value: str, note: str) -> None:
        _, c, v, t = self.tiles[i]
        c.setText(cap)
        v.setText(value)
        t.setText(note)

    def _tick(self) -> None:
        f = self.facts
        state = (f.scan.files, f.scan.folders, f.scan.size, f.scan.done, f.details_done)
        if state != self._shown:
            self._shown = state
            self._fill()
        elif f.scan.done and f.details_done:
            self.timer.stop()

    def _fill(self) -> None:
        f, s = self.facts, self.facts.scan
        self._set_tile(0, "Size", fmt_size(s.size), f"{s.size:,} bytes" if s.done else "Counting…")
        self._set_tile(1, "Space on this PC", fmt_size(s.disk), f"{fmt_size(s.cloud_size)} only in the cloud" if s.cloud_files else "What it really takes on the drive")
        first = next(((a, b) for a, b in f.details if a in ("Dimensions", "Pages", "Contains")), None)
        if f.many:
            self._set_tile(2, "Contents", n(s.files, "file"), f"in {n(s.folders, 'sub folder')}" if s.done else "Counting…")
        elif first:
            parts = first[1].split("  ·  ")
            paper = next((b for a, b in f.details if a == "Paper"), "")
            self._set_tile(2, first[0], parts[0], paper or (parts[1] if len(parts) > 1 else f.one.kind))
        else:
            self._set_tile(2, "Type", f".{f.one.ext}" if f.one and f.one.ext else "—", f.one.kind if f.one else "")
        last = max((i.modified for i in f.items if i.modified), default=None)
        self._set_tile(3, "Last change", fmt_date(last), f"{datetime.fromtimestamp(last):%H:%M}  ·  {_ago(last)}" if last else "")

        shares = s.shares() if f.many and s.files > 1 else []
        self.kinds.setVisible(bool(shares))
        self.bar.shares = shares
        self.bar.update()
        look.clear_layout(self.legend)
        total = max(1, s.size)
        for i, (k, v) in enumerate(shares):
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(_Dot(COLORS[k]))
            row.addWidget(_label(CATEGORY_TITLES[k], 12.5, weight=look.SEMI))
            ext = _label(", ".join(f"{e or 'no type'} {c:,}" for e, c in v[2].copy().most_common(3)), 11.5, "muted")
            ext.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            row.addWidget(ext, 1)
            row.addWidget(_label(fmt_size(v[1]), 12))
            pc = _label(f"{round(v[1] / total * 100)}%", 11.5, "muted")
            pc.setFixedWidth(34)
            pc.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(pc)
            box = QWidget()
            row.setContentsMargins(0, 0, 0, 0)
            box.setLayout(row)
            self.legend.addWidget(box, i // 2, i % 2)

        for c in self.columns:
            look.clear_layout(c)
        for title, rows in f.sections():
            c = self.columns[0 if title in ("About", "Details", "Inside") else 1]
            if c.count():
                c.addSpacing(18)
            c.addWidget(look.SectionLabel(title))
            c.addSpacing(4)
            for a, b in rows:
                c.addWidget(self._row(a, b))
        for c in self.columns:
            c.addStretch(1)

        look.clear_layout(self.lists)
        if len(f.paths) > 1:
            self._list("Selected items", [(z, p, n(s.per_item[p][0], "file") if s.per_item[p][0] > 1 else "") for z, p in f.by_size()[:60]], len(f.paths) - 60)
        if f.many and s.files > 1:
            if len(f.paths) > 1:
                self.lists.addSpacing(16)
            self._list("Largest files", [(z, p, plat.native(os.path.dirname(p))) for z, p in s.largest], 0)
        QTimer.singleShot(0, self, self._fit)         # new rows count only once Qt has shown them

    def _row(self, title: str, value: str) -> QWidget:
        w = QWidget()
        w.setObjectName("propRow")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        w.setStyleSheet(f"#propRow {{ border: 0; border-bottom: 1px solid {look.p.hex['inset']}; background: transparent; }}")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 5, 0, 5)
        lay.setSpacing(10)
        t = _label(title, 12, "muted")
        t.setFixedWidth(96)
        lay.addWidget(t, 0, Qt.AlignmentFlag.AlignTop)
        # a long path has no spaces: let it break after each folder
        v = _label(value.replace("/", "/\u200b").replace("\\", "\\\u200b") if title in ("Path", "Where", "Points to") else value, 12.5, wrap=True)
        if "\u200b" not in v.text():
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(v, 1)
        return w

    def _list(self, title: str, rows: list, more: int) -> None:
        self.lists.addWidget(look.SectionLabel(title))
        self.lists.addSpacing(4)
        top = max(1, rows[0][0] if rows else 1)
        for size, path, note in rows:
            r = _SizeRow(path, size, size / top, note)
            r.clicked.connect(self._show)
            self.lists.addWidget(r)
        if more > 0:
            self.lists.addWidget(_label(f"… and {more:,} more", 11.5, "muted"))

    def showEvent(self, e):  # noqa: N802
        self._fit()
        super().showEvent(e)
        QTimer.singleShot(0, self, self._fit)

    def _fit(self) -> None:
        page = self.scroll.widget()
        for w in page.findChildren(QWidget):          # rows that are waiting to be shown
            if w.parentWidget() is page and w is not self.kinds:
                w.show()
        page.layout().invalidate()
        page.layout().activate()
        w = 780 - 52
        lay = page.layout()
        want = lay.heightForWidth(w) if lay.hasHeightForWidth() else page.sizeHint().height()
        screen = self.win.screen().availableGeometry().height() if self.win.screen() else 900
        room = min(max(self.win.height(), 620), screen) - 270
        self.scroll.setFixedHeight(int(max(200, min(want + 4, room))))
        if self.isVisible():
            before = self.geometry().center()
            self.layout().invalidate()
            self.layout().activate()
            self.resize(self.width(), max(self.minimumSizeHint().height(), self.layout().totalHeightForWidth(self.width())))
            g = self.geometry()
            g.moveCenter(before)
            self.move(max(0, g.left()), max(0, g.top()))

    def _picture(self, _path: str) -> None:
        self.well.update()

    def _show(self, path: str) -> None:
        self.accept()
        self.win.go(plat.parent(path), select=[path])

    def _copy(self) -> None:
        from PySide6.QtCore import QMimeData
        data = QMimeData()
        data.setText(self.facts.text())
        self.win._set_clipboard(data)
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1600, self, lambda: self.copy_btn.setText("Copy as Text"))

    def done(self, code: int) -> None:
        self.facts.scan.stop = True
        self.timer.stop()
        self.win.thumbs.ready.disconnect(self._picture)
        super().done(code)
