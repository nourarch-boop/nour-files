"""Top row pieces: folder tabs (+ to add, × to close, drop files on a tab) and the breadcrumb path."""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QWidget

from . import glyphs, items, look, plat


class TabPill(QWidget):
    chosen = Signal()
    closed = Signal()
    menu = Signal(QPoint)

    def __init__(self, win, index: int):
        super().__init__()
        self.win = win
        self.index = index
        self.active = False
        self.hover = False
        self.dropping = False
        self.setFixedHeight(32)
        self.setMinimumWidth(120)
        self.setMaximumWidth(190)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):  # noqa: N802
        from PySide6.QtGui import QFontMetrics
        w = QFontMetrics(look.ui(13, look.SEMI)).horizontalAdvance(self.title()) + 58
        return QSize(max(120, min(190, w)), 32)

    @property
    def folder(self) -> str:
        return self.win.tabs[self.index].folder

    def title(self) -> str:
        f = self.folder
        if f and f == items.trash_dir():
            return "Trash"
        return "Home" if plat.same(f, os.path.expanduser("~")) else (plat.name_of(f) or "This PC")

    def _close_rect(self) -> QRectF:
        return QRectF(self.width() - 26, 8, 16, 16)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = look.p.r(10)
        if self.dropping:
            p.setPen(QPen(look.p.accent_border, 2))
            p.setBrush(look.p.accent_soft)
        elif self.active:
            p.setPen(QPen(look.p.accent_border if self.win.workspace == "browse" else look.p.border, 1.2))
            p.setBrush(look.p.surface)
        elif self.hover:
            p.setPen(QPen(look.p.border, 1))
            p.setBrush(look.p.surface_alt)
        else:
            p.setPen(QPen(look.p.border, 1))
            p.setBrush(look.p.inset if not look.p.dark else look.p.bg)
        p.drawRoundedRect(r, radius, radius)
        tint = self.win.folder_color(self.folder)
        if tint is not None:
            glyphs.folder(p, QRectF(10, 9, 16, 14), tint)
        else:
            pm = look.pixmap("folder", look.p.muted if not self.active else look.p.text, 15)
            p.drawPixmap(QRectF(10, 8.5, 15, 15), pm, QRectF(pm.rect()))
        p.setPen(look.p.text)
        p.setFont(look.ui(13, look.SEMI if self.active else look.NORMAL))
        show_x = self.hover or (self.active and len(self.win.tabs) > 1)
        text_w = self.width() - 34 - (28 if show_x else 10)
        p.drawText(QRectF(32, 0, text_w, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(self.title(), Qt.TextElideMode.ElideMiddle, int(text_w)))
        if show_x and len(self.win.tabs) > 1:
            pm = look.pixmap("x", look.p.muted, 13)
            p.drawPixmap(self._close_rect().adjusted(1.5, 1.5, -1.5, -1.5), pm, QRectF(pm.rect()))
        p.end()

    def enterEvent(self, _):  # noqa: N802
        self.hover = True
        self.update()

    def leaveEvent(self, _):  # noqa: N802
        self.hover = False
        self.update()

    def mousePressEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.RightButton:
            self.menu.emit(ev.globalPosition().toPoint())
        elif ev.button() == Qt.MouseButton.MiddleButton:
            self.closed.emit()
        elif ev.button() == Qt.MouseButton.LeftButton:
            if len(self.win.tabs) > 1 and self._close_rect().adjusted(-4, -4, 4, 4).contains(ev.position()):
                self.closed.emit()
            else:
                self.chosen.emit()

    def dragEnterEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls():
            self.dropping = True
            self.update()
            ev.setDropAction(Qt.DropAction.CopyAction if ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                             else Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):  # noqa: N802
        ev.accept()

    def dragLeaveEvent(self, _):  # noqa: N802
        self.dropping = False
        self.update()

    def dropEvent(self, ev):  # noqa: N802
        self.dropping = False
        self.update()
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        ev.setDropAction(Qt.DropAction.CopyAction)
        ev.accept()
        if paths:
            self.win.drop_into(paths, self.folder, ev.modifiers())


class TabStrip(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFixedHeight(34)
        self.inner = QWidget()
        self.row = QHBoxLayout(self.inner)
        self.row.setContentsMargins(0, 1, 0, 1)
        self.row.setSpacing(6)
        self.area.setWidget(self.inner)
        outer.addWidget(self.area, 1)
        self.plus = look.nav_button("plus", "New tab (Ctrl+T)")
        self.plus.clicked.connect(lambda: win.new_tab())
        outer.addWidget(self.plus)
        outer.addStretch(1)
        self.pills: list[TabPill] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def rebuild(self) -> None:
        look.clear_layout(self.row)
        self.pills = []
        for i in range(len(self.win.tabs)):
            pill = TabPill(self.win, i)
            pill.active = i == self.win.tab_index
            pill.chosen.connect(lambda i=i: self.win.select_tab(i))
            pill.closed.connect(lambda i=i: self.win.close_tab(i))
            pill.menu.connect(lambda pos, i=i: self.win.tab_menu(i, pos))
            self.row.addWidget(pill)
            self.pills.append(pill)
        self.row.addStretch(1)
        self._fit_area()

    def _fit_area(self) -> None:
        width = sum(p.sizeHint().width() for p in self.pills) + 6 * max(0, len(self.pills) - 1)
        self.area.setMinimumWidth(min(width, 190 * 2))
        self.area.setMaximumWidth(max(120, width))

    def refresh(self) -> None:
        for i, pill in enumerate(self.pills):
            pill.active = i == self.win.tab_index
            pill.updateGeometry()
            pill.update()
        self._fit_area()

    def wheelEvent(self, ev):  # noqa: N802
        sb = self.area.horizontalScrollBar()
        sb.setValue(sb.value() - ev.angleDelta().y())

    def sizeHint(self):  # noqa: N802
        return QSize(400, 34)


class Crumb(QPushButton):
    """One part of the path: click to go there, drop files on it to move them in."""

    def __init__(self, win, title: str, path: str, last: bool):
        super().__init__(title)
        self.win = win
        self.path = path
        self.setProperty("kind", "crumb")
        self.setFont(look.ui(13, look.SEMI if last else look.MEDIUM))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptDrops(True)
        self.setToolTip(path)
        self.clicked.connect(lambda: win.go(path))

    def dragEnterEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls():
            self.setStyleSheet(f"background: {look.p.hex['accent_soft']}; border: 1px solid {look.p.hex['accent_border']};")
            ev.setDropAction(Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dragLeaveEvent(self, _):  # noqa: N802
        self.setStyleSheet("")

    def dropEvent(self, ev):  # noqa: N802
        self.setStyleSheet("")
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        ev.setDropAction(Qt.DropAction.CopyAction)
        ev.accept()
        if paths:
            self.win.drop_into(paths, self.path, ev.modifiers())


class Breadcrumbs(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.path = ""

    def set_path(self, path: str) -> None:
        self.path = path
        self._build()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._build()

    def _build(self) -> None:
        look.clear_layout(self.lay)
        parts = items.crumbs(self.path)
        # keep it on one line: first, …, and as many of the last parts as fit
        budget = max(160, self.width())
        fm = look.ui(13, look.MEDIUM)
        from PySide6.QtGui import QFontMetrics
        metrics = QFontMetrics(fm)
        shown = list(parts)
        cost = lambda ps: sum(metrics.horizontalAdvance(t) + 22 for t, _ in ps)  # noqa: E731
        hidden = False
        while len(shown) > 2 and cost(shown) > budget:
            shown.pop(1)
            hidden = True
        for i, (title, path) in enumerate(shown):
            if i > 0:
                if hidden and i == 1:
                    dots = QLabel("…")
                    dots.setStyleSheet(f"color: {look.p.hex['muted']};")
                    self.lay.addWidget(dots)
                    self.lay.addWidget(self._chev())
            crumb = Crumb(self.win, title if len(title) < 34 else title[:14] + "…" + title[-14:], path, i == len(shown) - 1)
            self.lay.addWidget(crumb)
            if i < len(shown) - 1:
                self.lay.addWidget(self._chev())
        self.lay.addStretch(1)

    def _chev(self) -> QLabel:
        lab = QLabel()
        lab.setPixmap(look.pixmap("chevron-right", look.p.muted, 12))
        lab.setFixedWidth(12)
        return lab
