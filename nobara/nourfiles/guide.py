"""Sub folder guide: when what you search for is not in the folder you are looking at but deeper down, a small
floating card lists the folders that hold matches, each with how many and its whole path from where you are
("Projects › Drawings › Rev B › Sheets"). Click a folder to go straight there, or click a name in its path to go down
one step at a time: the card stays up, on top of the window, and works its suggestions out again for every folder you
open, until you reach the folder where the match really is. There it selects the matches, says "found here" and closes
by itself. Esc or the × closes it early; leaving the folder you started from (another tab, Favorites, a folder
elsewhere) closes it too.

The looking happens on a background thread, breadth first (the nearest folders first), restarted with every letter
you type and cancelled as soon as you move; it goes 12 levels down and stops after a time and a size limit so big
trees never keep the PC busy. Same look and rules as the Mac version (Sources/FolderGuide.swift).
"""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QObject, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import glyphs, look
from .items import fold, natural_key
from .search import SKIP_DIRS, matches

MAX_DEPTH = 12          # folders below the one you are in
MAX_SECONDS = 6.0
MAX_FOLDERS = 40_000
CARD_WIDTH = 380


MAX_ROWS = 12


class Row:
    """One folder that holds matches."""

    def __init__(self, path: str, count: int, rel: list[str]):
        self.path = path        # the folder
        self.name = os.path.basename(path)
        self.count = count      # how many matches, right inside it
        self.rel = rel          # the folder names from the one you are in down to it


def _list(path: str, show_hidden: bool):
    """The names in one folder with whether each is a folder to look into (links are not followed)."""
    try:
        out = []
        with os.scandir(path) as it:
            for e in it:
                name = e.name
                if not show_hidden and name.startswith("."):
                    continue
                try:
                    is_dir = e.is_dir(follow_symlinks=False)
                except OSError:
                    is_dir = False
                out.append((name, is_dir))
        return out
    except OSError:
        return None


class GuideWalker(QObject):
    update = Signal(int, object)     # walk number, result dict

    def __init__(self):
        super().__init__()
        self.serial = 0
        self._stop = threading.Event()

    def cancel(self) -> None:
        self.serial += 1
        self._stop.set()

    def start(self, folder: str, text: str, show_hidden: bool = False) -> int:
        self.cancel()
        self._stop = threading.Event()
        serial = self.serial
        words = [fold(w) for w in text.split() if w]
        threading.Thread(target=self._walk, args=(serial, folder, words, show_hidden, self._stop), daemon=True).start()
        return serial

    def _walk(self, serial, root, words, show_hidden, stop):
        started = time.monotonic()
        result = {"here": [], "rows": [], "total": 0, "folders": 0, "done": False, "limit": None}

        def send(r):
            if not stop.is_set():
                self.update.emit(serial, r)

        # 1. the folder itself: matches right here end the guide's job
        top = _list(root, show_hidden)
        if top is None:
            result["done"] = True
            send(result)
            return
        queue: list[tuple[str, int]] = []
        for name, is_dir in sorted(top):
            full = os.path.join(root, name)
            if matches(name, words):
                result["here"].append(full)
            if is_dir and name not in SKIP_DIRS:
                queue.append((full, 1))
        if result["here"]:
            result["done"] = True
            send(result)
            return

        # 2. the sub folders, breadth first: the nearest folders with matches come in first
        hits: dict[str, int] = {}       # folder → matches right inside it (the first 5,000 folders)
        extra = total = head = folders = 0
        changed = deeper = False
        limit = None
        last = time.monotonic()
        skip = 1 if root == "/" else len(root) + 1

        def snapshot(done: bool) -> dict:
            rows = [Row(path, n, path[skip:].split(os.sep)) for path, n in hits.items()]
            rows.sort(key=lambda r: (len(r.rel), [natural_key(part) for part in r.rel]))
            return {"here": [], "rows": rows[:MAX_ROWS], "total": total, "folders": len(hits) + extra,
                    "done": done, "limit": limit}

        while head < len(queue):
            if stop.is_set():
                return
            if time.monotonic() - started > MAX_SECONDS:
                limit = "time"
                break
            if folders >= MAX_FOLDERS:
                limit = "size"
                break
            path, depth = queue[head]
            head += 1
            folders += 1
            if head > 20_000:            # keep the queue small on big trees
                del queue[:head]
                head = 0
            entries = _list(path, show_hidden)
            if entries is None:
                continue
            found = 0
            for name, is_dir in entries:
                if matches(name, words):
                    found += 1
                if is_dir and name not in SKIP_DIRS:
                    if depth < MAX_DEPTH:
                        queue.append((os.path.join(path, name), depth + 1))
                    else:
                        deeper = True
            if found:
                total += found
                if len(hits) < 5000:
                    hits[path] = found
                else:
                    extra += 1
                changed = True
            if changed and time.monotonic() - last > 0.2:
                send(snapshot(False))
                changed = False
                last = time.monotonic()
        if stop.is_set():
            return
        if limit is None and deeper:
            limit = "depth"
        send(snapshot(True))


class GuideState:
    def __init__(self, query: str, root: str):
        self.query = query
        self.root = root            # where the guide started; it follows you only below this folder
        self.folder = root          # the folder it is showing suggestions for
        self.rows: list[Row] = []   # the nearest folders with matches (up to 12)
        self.total = 0              # matches below `folder`
        self.folders = 0            # folders below `folder` that hold matches
        self.searching = True
        self.limit: str | None = None
        self.here: list[str] = []   # matches right inside `folder`
        self.arrived = False
        self.steps = 0              # folders opened since the card first appeared

    @property
    def visible(self) -> bool:
        return self.arrived or bool(self.rows) or self.steps > 0

    @property
    def nothing(self) -> bool:
        return not self.searching and not self.rows and not self.here


class Guide:
    """The logic, kept by the window."""

    def __init__(self, win):
        self.win = win
        self.state: GuideState | None = None
        self.offset = QPoint(0, 0)
        self.walker = GuideWalker()
        self.walker.update.connect(self._update)
        self._serial = -1
        self._close_timer = QTimer()
        self._close_timer.setSingleShot(True)
        self._close_timer.setInterval(1800)
        self._close_timer.timeout.connect(lambda: self.close() if self.state and self.state.arrived else None)
        self.card = GuideCard(self, win.centralWidget())
        self.card.hide()

    def visible(self) -> bool:
        return self.state is not None and self.state.visible

    def search(self, text: str, scope: str) -> None:
        """A new search was typed (or its scope changed): offer the sub folders if the folder itself has no match."""
        q = text.strip()
        if not q or self.win.workspace != "browse" or scope not in ("folder", "subfolders"):
            self.close()
            return
        self._close_timer.stop()
        folder = self.win.current_folder
        if self.visible():   # keep the card where it is, with its old suggestions, until the new ones come in
            s = self.state
            s.query, s.root, s.folder, s.steps = q, folder, folder, 0
            s.arrived, s.searching, s.limit, s.here = False, True, None, []
        else:
            self.state = GuideState(q, folder)
        self._walk()

    def folder_changed(self, folder: str) -> None:
        """You opened another folder: follow you if it is below where the guide started."""
        s = self.state
        if s is None:
            return
        self._close_timer.stop()
        root = s.root.rstrip("/") or "/"
        inside = folder == root or folder.startswith(root if root == "/" else root + "/")
        if not inside or not s.visible:
            self.close()
            return
        s.folder = folder
        s.steps += 1
        s.rows, s.total, s.folders, s.here = [], 0, 0, []
        s.arrived, s.searching, s.limit = False, True, None
        self.card.render()
        self._walk()

    def _walk(self) -> None:
        s = self.state
        self._serial = self.walker.start(s.folder, s.query, self.win.settings["show_hidden"])

    def _update(self, serial: int, r: dict) -> None:
        s = self.state
        if serial != self._serial or s is None:
            return
        if r["here"]:
            if s.steps == 0:     # the match is in the folder you searched: nothing to guide
                self.close()
                return
            s.here = sorted(r["here"], key=lambda p: fold(os.path.basename(p)))
            s.rows, s.searching, s.arrived = [], False, True
            self._arrived()
            self.card.render()
            return
        s.rows = r["rows"]
        s.total = r["total"]
        s.folders = r["folders"]
        s.searching = not r["done"]
        s.limit = r["limit"]
        if r["done"] and not s.rows and s.steps == 0:   # nothing anywhere below
            self.close()
            return
        self.card.render()

    def _arrived(self) -> None:
        """The folder you reached holds the match: select it, say so, and close after a moment."""
        s = self.state
        canvas = self.win.canvas
        want = {os.path.realpath(p) for p in s.here}
        keys = [e.key for e in canvas.flat if e.key in s.here or os.path.realpath(e.key) in want]
        if keys:
            canvas.select(keys)
        n = len(s.here)
        self.win.status(f"“{s.query}” is here: {n} item{'s' if n != 1 else ''} selected")
        self._close_timer.start()

    def close(self) -> None:
        self.walker.cancel()
        self._serial = -1
        self._close_timer.stop()
        self.state = None
        self.card.hide()

    def go(self, row: Row) -> None:
        """Straight to the folder that holds the matches."""
        self.win.go(row.path)

    def step(self, row: Row, i: int) -> None:
        """To one folder on the row's path (0 = the first folder below where you are); the card follows."""
        if self.state is not None and 0 <= i < len(row.rel):
            self.win.go(os.path.join(self.state.folder, *row.rel[:i + 1]))

    def place(self) -> None:
        self.card.place()

    def describe(self) -> str:
        """Test aid: what the card shows, on one line."""
        s = self.state
        if s is None:
            return "closed"
        rows = ", ".join(f"{'/'.join(r.rel)}={r.count}" for r in s.rows)
        return (f"in {os.path.basename(s.folder)} “{s.query}” rows [{rows}] ({s.total} in {s.folders} folders)"
                f" here {[os.path.basename(p) for p in s.here]}"
                f" arrived {s.arrived} searching {s.searching} limit {s.limit}")


# ================================================================ the floating card

class _Header(QWidget):
    """The top of the card: drag it to move the card (it stays inside the window)."""

    def __init__(self, guide: Guide):
        super().__init__()
        self.guide = guide
        self._press: QPoint | None = None
        self._start = QPoint()
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.globalPosition().toPoint()
            self._start = QPoint(self.guide.offset)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self._press is not None:
            self.guide.offset = self._start + (ev.globalPosition().toPoint() - self._press)
            self.guide.card.place()

    def mouseReleaseEvent(self, ev):  # noqa: N802
        self._press = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)


class RowWidget(QWidget):
    """One folder that holds matches: its icon, name and count, and its path from where you are. Every name on the
    path can be clicked to go there (one step; the card stays); the rest of the row goes straight to the folder."""

    LINE = 17

    def __init__(self, guide: Guide, row: Row, base: str, width: int):
        super().__init__()
        self.guide = guide
        self.row = row
        self.base = base
        self.hover = False
        self.hover_step: int | None = None
        self.parts: list[tuple[str, QRectF, int | None]] = []   # text, where, step (None = the folder you are in)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Go straight to {row.name}")
        self.setMouseTracking(True)
        self._lay_out(width)

    def _lay_out(self, width: int) -> None:
        """Places the path names, wrapping onto more lines when needed; sets the row's height."""
        fm_base = QFontMetrics(look.ui(11.5))
        x0, right = 48.0, width - 8.0
        x, y = x0, 27.0
        self.parts = []
        items = [(self.base, None)] + [("› " + name, i) for i, name in enumerate(self.row.rel)]
        for text, step in items:
            font = look.ui(11.5, look.SEMI if step == len(self.row.rel) - 1 else (look.MEDIUM if step is not None else look.NORMAL))
            fm = QFontMetrics(font) if step is not None else fm_base
            text = fm.elidedText(text, Qt.TextElideMode.ElideMiddle, int(right - x0))
            w = fm.horizontalAdvance(text) + 2
            if x > x0 and x + w > right:
                x = x0
                y += self.LINE
            self.parts.append((text, QRectF(x, y, w, self.LINE), step))
            x += w + 4
        self.setFixedHeight(int(y + self.LINE + 7))

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        if ev.oldSize().width() != ev.size().width():
            self._lay_out(self.width())

    def _step_at(self, pos) -> int | None:
        for _text, rect, step in self.parts:
            if step is not None and rect.adjusted(-2, -1, 2, 1).contains(pos):
                return step
        return None

    def enterEvent(self, ev):  # noqa: N802
        self.hover = True
        self.update()

    def leaveEvent(self, ev):  # noqa: N802
        self.hover = False
        self.hover_step = None
        self.update()

    def mouseMoveEvent(self, ev):  # noqa: N802
        step = self._step_at(ev.position())
        if step != self.hover_step:
            self.hover_step = step
            last = len(self.row.rel) - 1
            self.setToolTip(f"Go straight to {self.row.name}" if step is None or step == last
                            else f"Go to {self.row.rel[step]} (one step; the card stays)")
            self.update()

    def mouseReleaseEvent(self, ev):  # noqa: N802
        if ev.button() != Qt.MouseButton.LeftButton or not self.rect().contains(ev.position().toPoint()):
            return
        step = self._step_at(ev.position())
        if step is None or step == len(self.row.rel) - 1:
            self.guide.go(self.row)
        else:
            self.guide.step(self.row, step)

    def paintEvent(self, ev):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = look.p.hex
        if self.hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(h["accent_soft"]))
            p.drawRoundedRect(QRectF(self.rect()), look.p.r(11), look.p.r(11))
        glyphs.folder(p, QRectF(8, 8, 30, 30), self.guide.win.folder_color(self.row.path))
        pill_font = look.ui(12, look.BOLD)
        pill_w = max(30, 16 + QFontMetrics(pill_font).horizontalAdvance(str(self.row.count)))
        name_w = max(40, self.width() - 48 - pill_w - 16)
        p.setFont(look.ui(13, look.SEMI))
        p.setPen(QColor(h["text"]))
        name = p.fontMetrics().elidedText(self.row.name, Qt.TextElideMode.ElideMiddle, name_w)
        p.drawText(QRectF(48, 6, name_w, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        pill = QRectF(self.width() - 8 - pill_w, 6, pill_w, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(h["accent"]))
        p.drawRoundedRect(pill, 11, 11)
        p.setFont(pill_font)
        p.setPen(QColor(h["accent_text"]))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, str(self.row.count))
        last = len(self.row.rel) - 1
        for text, rect, step in self.parts:
            font = look.ui(11.5, look.SEMI if step == last else (look.MEDIUM if step is not None else look.NORMAL))
            on = step is not None and step == self.hover_step
            font.setUnderline(on)
            p.setFont(font)
            p.setPen(QColor(h["text"] if on or step == last else h["muted"]))
            p.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        p.end()


class GuideCard(QFrame):
    def __init__(self, guide: Guide, parent: QWidget):
        super().__init__(parent)
        self.guide = guide
        self.setObjectName("GuideCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(CARD_WIDTH)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.header = _Header(guide)
        hl = QVBoxLayout(self.header)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.grip = QLabel()
        self.eyebrow = look.SectionLabel("Found further down")
        self.close_btn = QPushButton()
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("Close (Esc)")
        self.close_btn.clicked.connect(guide.close)
        top.addWidget(self.grip)
        top.addWidget(self.eyebrow)
        top.addStretch(1)
        top.addWidget(self.close_btn)
        hl.addLayout(top)
        self.title = QLabel("")
        self.title.setFont(look.serif(20))
        hl.addSpacing(2)
        hl.addWidget(self.title)
        self.sub = look.MutedLabel("", 12)
        self.sub.setWordWrap(True)
        hl.addWidget(self.sub)
        lay.addWidget(self.header)

        self.line1 = look.hairline()
        self.line2 = look.hairline()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_host = QWidget()
        self.rows_lay = QVBoxLayout(self.rows_host)
        self.rows_lay.setContentsMargins(8, 6, 8, 6)
        self.rows_lay.setSpacing(2)
        self.scroll.setWidget(self.rows_host)
        for w, m in ((self.line1, 14), (self.scroll, 0), (self.line2, 14)):
            box = QHBoxLayout()
            box.setContentsMargins(m, 0, m, 0)
            box.addWidget(w)
            lay.addLayout(box)
        self.footer = look.MutedLabel("", 11)
        self.footer.setWordWrap(True)
        self.footer.setContentsMargins(16, 9, 16, 11)
        lay.addWidget(self.footer)

        # one line of text + an optional button: "looking…", "found here", "this way has no matches"
        self.note_host = QWidget()
        nl = QHBoxLayout(self.note_host)
        nl.setContentsMargins(16, 0, 16, 14)
        nl.setSpacing(10)
        self.note_icon = QLabel()
        self.note_icon.setFixedSize(22, 22)
        self.note = QLabel("")
        self.note.setFont(look.ui(12.5, look.SEMI))
        self.back_btn = look.quiet("Back", "chevron-left")
        self.back_btn.clicked.connect(lambda: self.guide.win.go_back())
        nl.addWidget(self.note_icon)
        nl.addWidget(self.note, 1)
        nl.addWidget(self.back_btn)
        lay.addWidget(self.note_host)

        self.shadow = QGraphicsDropShadowEffect(self)
        self.shadow.setBlurRadius(30)
        self.shadow.setOffset(0, 8)
        self.setGraphicsEffect(self.shadow)
        self._row_widgets: list[RowWidget] = []
        look.on_theme(self._theme, self)
        self._theme()

    def _theme(self) -> None:
        h = look.p.hex
        self.setStyleSheet(f"#GuideCard {{ background: {h['surface']}; border: 1px solid {h['border_strong']};"
                           f" border-radius: {look.p.r(18)}px; }}"
                           f"#GuideCard QScrollArea, #GuideCard QScrollArea > QWidget > QWidget {{ background: transparent; }}")
        self.shadow.setColor(QColor(0, 0, 0, 115 if look.p.dark else 42))
        self.grip.setPixmap(look.pixmap("grip-vertical", look.p.muted, 15))
        self.close_btn.setIcon(look.icon("x", look.p.text, 12))
        self.close_btn.setIconSize(QSize(12, 12))
        self.close_btn.setStyleSheet(f"QPushButton {{ background: {h['inset']}; border: none; border-radius: 11px; }}"
                                     f"QPushButton:hover {{ background: {h['accent_soft']}; }}")
        self.title.setStyleSheet(f"color: {h['text']};")
        self.note.setStyleSheet(f"color: {h['text']};")
        if self.guide.state is not None:
            self.render()

    def _check_disc(self) -> None:
        from PySide6.QtGui import QPixmap
        dpr = 2.0
        pm = QPixmap(int(22 * dpr), int(22 * dpr))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.p.accent)
        p.drawEllipse(QRectF(0, 0, 22 * dpr, 22 * dpr))
        inner = look.pixmap("check", look.p.accent_text, 12, stroke=3)
        p.drawPixmap(QRectF(5 * dpr, 5 * dpr, 12 * dpr, 12 * dpr), inner, QRectF(inner.rect()))
        p.end()
        pm.setDevicePixelRatio(dpr)
        self.note_icon.setPixmap(pm)

    def render(self) -> None:
        s = self.guide.state
        if s is None or not s.visible:
            self.hide()
            return
        name = "Home" if s.folder == os.path.expanduser("~") else (os.path.basename(s.folder.rstrip("/")) or "This PC")
        self.title.setText(f"“{s.query}”")
        fm = self.title.fontMetrics()
        self.title.setText(fm.elidedText(f"“{s.query}”", Qt.TextElideMode.ElideRight, CARD_WIDTH - 32))
        if s.arrived:
            n = len(s.here)
            self.eyebrow.setText("Found")
            self.sub.setText(f"Here, in {name} · {n} item{'s' if n != 1 else ''} selected")
        elif s.rows:
            self.eyebrow.setText("Found further down")
            k = s.folders
            self.sub.setText(f"Not in {name} itself · {s.total:,} in {k:,} folder{'s' if k != 1 else ''} further down")
        elif s.nothing:
            self.eyebrow.setText("Not this way")
            self.sub.setText(f"Not in {name} or the folders inside it")
        else:
            self.eyebrow.setText("Found further down")
            self.sub.setText(f"Looking in {name}…")

        has_rows = bool(s.rows) and not s.arrived
        for w in (self.line1, self.scroll, self.line2, self.footer):
            w.setVisible(has_rows)
        if has_rows:
            self._fill_rows(s.rows, name)
            self.footer.setText(self._footer_text(s))
        self.note_host.setVisible(not has_rows)
        self.back_btn.setVisible(False)
        self.note_icon.setVisible(False)
        if s.arrived:
            self._check_disc()
            self.note_icon.setVisible(True)
            names = ", ".join(os.path.basename(p) for p in s.here[:3]) + ("…" if len(s.here) > 3 else "")
            self.note.setFont(look.ui(12.5, look.SEMI))
            self.note.setText(self.note.fontMetrics().elidedText(names, Qt.TextElideMode.ElideMiddle, CARD_WIDTH - 80))
        elif s.nothing:
            self.note.setFont(look.ui(12))
            self.note.setText("This way has no matches.")
            self.note.setStyleSheet(f"color: {look.p.hex['muted']};")
            self.back_btn.setVisible(True)
            self.back_btn.setEnabled(bool(self.guide.win.tab.back))
        elif not has_rows:
            self.note.setFont(look.ui(12))
            self.note.setText("Looking for matches…")
            self.note.setStyleSheet(f"color: {look.p.hex['muted']};")
        if s.arrived:
            self.note.setStyleSheet(f"color: {look.p.hex['text']};")
        # as tall as what it shows (the wrapped line under the title included)
        lay = self.layout()
        lay.invalidate()
        lay.activate()
        h = lay.heightForWidth(CARD_WIDTH) if lay.hasHeightForWidth() else lay.sizeHint().height()
        self.setFixedHeight(max(h, lay.minimumSize().height()))
        self.place()
        self.show()
        self.raise_()

    @staticmethod
    def _footer_text(s: GuideState) -> str:
        parts = []
        if s.searching:
            parts.append("Looking deeper…")
        elif s.limit:
            parts.append({"time": f"Big folder: stopped looking after {MAX_SECONDS:g} s.",
                          "size": f"Big folder: looked through {MAX_FOLDERS:,} folders.",
                          "depth": f"Looked {MAX_DEPTH} levels down."}[s.limit])
        if s.folders > len(s.rows):
            parts.append(f"Showing the nearest {len(s.rows)} of {s.folders:,} folders.")
        parts.append("Click a folder to go straight there, or a name in its path to go one step.")
        return " ".join(parts)

    def _fill_rows(self, rows: list[Row], base: str) -> None:
        for w in self._row_widgets:
            w.setParent(None)
            w.deleteLater()
        self._row_widgets = []
        width = CARD_WIDTH - 28 - 16       # the card's side lines, then the list's own margins
        for r in rows:
            w = RowWidget(self.guide, r, base, width)
            self.rows_lay.addWidget(w)
            self._row_widgets.append(w)
        total = sum(w.height() for w in self._row_widgets) + 2 * max(0, len(rows) - 1) + 12
        self.scroll.setFixedHeight(min(total, 400))

    def place(self) -> None:
        """Top right of the work area (over the preview), moved by however far it was dragged; stays inside."""
        win = self.guide.win
        host = self.parentWidget()
        if host is None:
            return
        area = win.split.geometry()
        bx, by = area.right() - 14 - self.width(), area.top() + 12
        x = max(8, min(bx + self.guide.offset.x(), host.width() - self.width() - 8))
        y = max(8, min(by + self.guide.offset.y(), host.height() - 90))
        self.guide.offset = QPoint(x - bx, y - by)     # a drag past the edge does not pile up
        self.move(x, y)
