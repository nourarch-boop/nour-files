"""The left side: Favorites (drag to reorder, drop files on them), Locations and Drives."""
from __future__ import annotations

import os

from PySide6.QtCore import QMimeData, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from . import glyphs, items, look
from .canvas import FAVORITE_MIME


class SidebarRow(QWidget):
    clicked = Signal()
    menu = Signal(QPoint)

    def __init__(self, win, title: str, icon_name: str, path: str, fav_id: str | None = None):
        super().__init__()
        self.win = win
        self.title = title
        self.icon_name = icon_name
        self.path = path
        self.fav_id = fav_id
        self.selected = False
        self.hover = False
        self.dropping = False
        self._press: QPoint | None = None
        self.setFixedHeight(30)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(path)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = look.p.r(10)
        if self.dropping:
            p.setPen(QPen(look.p.accent_border, 2))
            p.setBrush(look.p.accent_soft)
            p.drawRoundedRect(r, radius, radius)
        elif self.selected:
            p.setPen(QPen(look.p.accent_border, 1))
            p.setBrush(look.p.accent_soft)
            p.drawRoundedRect(r, radius, radius)
        elif self.hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(look.p.surface_alt)
            p.drawRoundedRect(r, radius, radius)
        exists = os.path.exists(self.path)
        tint = self.win.folder_color(self.path)
        box = QRectF(9, 7, 17, 16)
        if tint is not None and os.path.isdir(self.path):
            glyphs.folder(p, box, tint)
        else:
            name = self.icon_name if exists else "file"
            pm = look.pixmap(name, look.p.muted, 16)
            p.drawPixmap(QRectF(9, 7, 16, 16), pm, QRectF(pm.rect()))
        p.setPen(look.p.text if exists else look.p.muted)
        p.setFont(look.ui(13, look.SEMI if self.selected else look.NORMAL))
        text_r = QRectF(34, 0, self.width() - 40, self.height())
        p.drawText(text_r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideMiddle, int(text_r.width())))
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
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.position().toPoint()

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self._press is None or not (ev.buttons() & Qt.MouseButton.LeftButton):
            return
        if (ev.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        self._press = None
        data = QMimeData()
        if self.fav_id:
            data.setData(FAVORITE_MIME, self.path.encode("utf-8"))
        else:
            return
        drag = QDrag(self)
        drag.setMimeData(data)
        pm = QPixmap(self.size() * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        self.render(pm)
        drag.setPixmap(pm)
        drag.setHotSpot(QPoint(20, 15))
        drag.exec(Qt.DropAction.MoveAction)
        self.win.finish_favorite_drag()

    def mouseReleaseEvent(self, ev):  # noqa: N802
        if self._press is not None and ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()
        self._press = None

    def dragEnterEvent(self, ev):  # noqa: N802
        md = ev.mimeData()
        if md.hasFormat(FAVORITE_MIME) and self.fav_id:
            ev.acceptProposedAction()
            dragged = bytes(md.data(FAVORITE_MIME)).decode("utf-8").split("\n")[0]
            if dragged != self.path:
                self.win.reorder_favorite(dragged, self.path)
        elif md.hasUrls() and os.path.isdir(self.path):
            paths = {u.toLocalFile() for u in md.urls()}
            if self.path in paths:
                ev.ignore()
                return
            self.dropping = True
            self.update()
            ev.setDropAction(Qt.DropAction.CopyAction if ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                             else Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls() and self.dropping:
            ev.setDropAction(Qt.DropAction.CopyAction if ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                             else Qt.DropAction.MoveAction)
            ev.accept()
        elif ev.mimeData().hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()

    def dragLeaveEvent(self, _):  # noqa: N802
        self.dropping = False
        self.update()

    def dropEvent(self, ev):  # noqa: N802
        md = ev.mimeData()
        self.dropping = False
        self.update()
        if md.hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()
            return
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if paths:
            ev.setDropAction(Qt.DropAction.CopyAction)
            ev.accept()
            self.win.drop_into(paths, self.path, ev.modifiers())

    def sizeHint(self):  # noqa: N802
        return QSize(200, 30)


class SidebarPanel(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAcceptDrops(True)
        self.rows: list[SidebarRow] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inner = QWidget()
        self.lay = QVBoxLayout(self.inner)
        self.lay.setContentsMargins(12, 14, 12, 12)
        self.lay.setSpacing(2)
        self.scroll.setWidget(self.inner)
        outer.addWidget(self.scroll, 1)
        outer.addWidget(look.hairline())
        foot = QVBoxLayout()
        foot.setContentsMargins(12, 10, 12, 12)
        foot.setSpacing(6)
        add = look.quiet("Add folder…", "plus")
        add.clicked.connect(win.choose_folders_to_favorite)
        foot.addWidget(add, 0, Qt.AlignmentFlag.AlignHCenter)
        note = look.MutedLabel("Saved on this PC", 11)
        note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        foot.addWidget(note)
        outer.addLayout(foot)
        self.dropping = False
        self.rebuild()

    def rebuild(self) -> None:
        look.clear_layout(self.lay)
        self.rows = []
        w = self.win
        head = look.h_box(look.SectionLabel("Favorites"), None, look.MutedLabel(str(len(w.favorites)), 11),
                          margins=(8, 0, 6, 6))
        self.lay.addLayout(head)
        if not w.favorites:
            hint = QLabel("Press ★ Add to Favorites on any folder, or drop folders here.")
            hint.setWordWrap(True)
            hint.setFont(look.ui(12))
            hint.setStyleSheet(f"color: {look.p.hex['muted']}; border: 1px dashed {look.p.hex['border']};"
                               f"border-radius: {look.p.r(12)}px; padding: 10px;")
            self.lay.addWidget(hint)
        for f in w.favorites:
            icon_name = "folder" if os.path.isdir(f.path) else "file"
            row = SidebarRow(w, f.title, icon_name, f.path, f.id)
            row.clicked.connect(lambda path=f.path: w.show_in_browse(path))
            row.menu.connect(lambda pos, path=f.path: w.favorite_menu([path], pos))
            self._add(row)
        self.lay.addSpacing(14)
        self.lay.addLayout(look.h_box(look.SectionLabel("Locations"), margins=(8, 0, 0, 6)))
        for place in items.places():
            row = SidebarRow(w, place.title, place.icon, place.path)
            row.clicked.connect(lambda path=place.path: w.go(path))
            row.menu.connect(lambda pos, path=place.path: w.place_menu(path, pos))
            self._add(row)
        drives = items.drives()
        if drives:
            self.lay.addSpacing(14)
            self.lay.addLayout(look.h_box(look.SectionLabel("Drives"), margins=(8, 0, 0, 6)))
            for place in drives:
                row = SidebarRow(w, place.title, place.icon, place.path)
                row.clicked.connect(lambda path=place.path: w.go(path))
                row.menu.connect(lambda pos, path=place.path: w.place_menu(path, pos))
                self._add(row)
        self.lay.addStretch(1)
        self.mark()

    def _add(self, row: SidebarRow) -> None:
        self.lay.addWidget(row)
        self.rows.append(row)

    def mark(self) -> None:
        w = self.win
        current = w.current_folder if w.workspace == "browse" and not w.search_active() else None
        for row in self.rows:
            sel = current is not None and row.path == current
            if sel != row.selected:
                row.selected = sel
                row.update()

    def repaint_rows(self) -> None:
        for row in self.rows:
            row.update()

    # dropping folders on the empty part adds them as favorites
    def dragEnterEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls():
            ev.setDropAction(Qt.DropAction.LinkAction)
            ev.accept()
            self.dropping = True
            self.update()
        elif ev.mimeData().hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragLeaveEvent(self, _):  # noqa: N802
        self.dropping = False
        self.update()

    def dropEvent(self, ev):  # noqa: N802
        self.dropping = False
        self.update()
        if ev.mimeData().hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()
            return
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        ev.setDropAction(Qt.DropAction.CopyAction)
        ev.accept()
        if paths:
            self.win.add_favorites(paths)

    def paintEvent(self, e):  # noqa: N802
        super().paintEvent(e)
        if self.dropping:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(look.p.accent_border, 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), look.p.r(20), look.p.r(20))
            p.end()
