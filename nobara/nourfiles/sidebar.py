"""The left side: Favorites (drag to reorder, drop files on them), Locations and Drives."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from . import glyphs, items, look, plat
from .canvas import FAVORITE_MIME


class SidebarRow(QWidget):
    clicked = Signal()
    menu = Signal(QPoint)

    def __init__(self, win, title: str, icon_name: str, path: str, fav_id: str | None = None, is_trash: bool = False):
        super().__init__()
        self.win = win
        self.title = title
        self.icon_name = icon_name
        self.path = path
        self.fav_id = fav_id
        self.is_trash = is_trash
        self.selected = False
        self.hover = False
        self.dropping = False
        self._press: QPoint | None = None
        self.setFixedHeight(30)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Drop files here to move them to the {plat.TRASH}" if is_trash else plat.native(path))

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
        exists = True if self.is_trash else os.path.exists(self.path)
        tint = None if self.is_trash else self.win.folder_color(self.path)
        box = QRectF(9, 7, 17, 16)
        if tint is not None and os.path.isdir(self.path):
            glyphs.folder(p, box, tint, name=self.title)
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
        elif md.hasUrls() and (self.is_trash or os.path.isdir(self.path)):
            paths = {u.toLocalFile() for u in md.urls() if u.isLocalFile()}
            if not paths or self.path in paths:
                ev.ignore()
                return
            if self.is_trash and all(items.is_inside(p, self.path) for p in paths):
                ev.ignore()
                return
            self.dropping = True
            self.update()
            if self.is_trash:
                ev.setDropAction(Qt.DropAction.MoveAction)
            else:
                ev.setDropAction(Qt.DropAction.CopyAction if ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                                 else Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls() and self.dropping:
            if self.is_trash:
                ev.setDropAction(Qt.DropAction.MoveAction)
            else:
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
            if self.is_trash:
                ev.setDropAction(Qt.DropAction.MoveAction)
                ev.accept()
                self.win.trash_paths(paths)
            else:
                ev.setDropAction(Qt.DropAction.CopyAction)
                ev.accept()
                self.win.drop_into(paths, self.path, ev.modifiers())

    def sizeHint(self):  # noqa: N802
        return QSize(200, 30)


class DiskStorageBar(QWidget):
    """Compact disk storage status card shown at the bottom of the sidebar."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self._label = "Disk Storage"
        self._total = 0
        self._used = 0
        self._free = 0
        self.setFixedHeight(58)
        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        look.on_theme(self.update, self)
        self.refresh()

    def _target_path(self) -> tuple[str, str]:
        cur = getattr(self.win, "action_folder", "") or str(Path.home())
        if not os.path.exists(cur):
            cur = str(Path.home())
        if plat.WIN:   # the drive the folder is on: "Local Disk (C:)"
            root = plat.norm(os.path.splitdrive(os.path.abspath(cur))[0] + "/")
            return items.drive_title(root), root
        for drive in items.drives():
            if drive.path != "/" and items.is_inside(cur, drive.path):
                return drive.title, drive.path
        return "Disk Storage", cur

    def refresh(self) -> None:
        label, path = self._target_path()
        try:
            u = shutil.disk_usage(path)
            self._label = label
            self._total, self._used, self._free = u.total, u.used, u.free
            pct = int(round(u.used * 100 / u.total)) if u.total else 0
            self.setToolTip(f"{label}: {items.fmt_size(u.used)} used of {items.fmt_size(u.total)} ({pct}%) · {items.fmt_size(u.free)} free")
        except OSError:
            self._total = self._used = self._free = 0
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(12.5, 4.5, -12.5, -6.5)
        radius = look.p.r(10)
        p.setPen(QPen(look.p.border, 1))
        p.setBrush(look.p.inset if not look.p.dark else look.p.surface_alt)
        p.drawRoundedRect(box, radius, radius)

        pad_x = 10.0
        inner_w = box.width() - pad_x * 2
        x0 = box.left() + pad_x
        y0 = box.top() + 6.0

        pct = (self._used / self._total) if self._total > 0 else 0.0
        pct = max(0.0, min(1.0, pct))

        # Top row: label on left, free space on right
        p.setFont(look.ui(11, look.SEMI))
        p.setPen(look.p.text)
        free_txt = f"{items.fmt_size(self._free)} free" if self._total else "—"
        free_w = p.fontMetrics().horizontalAdvance(free_txt) + 6
        p.drawText(QRectF(x0, y0, max(20.0, inner_w - free_w), 15),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self._label, Qt.TextElideMode.ElideRight, int(max(20.0, inner_w - free_w))))
        p.setFont(look.ui(11, look.MEDIUM))
        p.setPen(look.p.muted)
        p.drawText(QRectF(x0, y0, inner_w, 15),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, free_txt)

        # Progress bar
        bar_y = y0 + 18.0
        bar_h = 6.0
        track = QRectF(x0, bar_y, inner_w, bar_h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.p.border if not look.p.dark else look.p.bg)
        p.drawRoundedRect(track, bar_h / 2, bar_h / 2)
        if pct > 0:
            fill_w = max(bar_h, inner_w * pct)
            if pct >= 0.92:
                fill_col = QColor("#DC2626")
            elif pct >= 0.80:
                fill_col = QColor("#D97706")
            else:
                fill_col = look.p.accent
            p.setBrush(fill_col)
            p.drawRoundedRect(QRectF(x0, bar_y, min(inner_w, fill_w), bar_h), bar_h / 2, bar_h / 2)

        # Bottom row: used / total (percent)
        p.setFont(look.ui(10))
        p.setPen(look.p.muted)
        sub = (f"{items.fmt_size(self._used)} of {items.fmt_size(self._total)} used ({int(round(pct * 100))}%)"
               if self._total else "Storage unavailable")
        p.drawText(QRectF(x0, bar_y + 8.0, inner_w, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, int(inner_w)))
        p.end()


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
        # Split View: which side Favorites, Locations and Drives open on; it follows the side you click
        self.side_row = QWidget()
        side = QHBoxLayout(self.side_row)
        side.setContentsMargins(20, 12, 12, 0)
        side.setSpacing(8)
        side.addWidget(look.MutedLabel("Open on", 12))
        side.addStretch(1)
        self.side_switch = look.Segmented([("left", "Left", None), ("right", "Right", None)],
                                          on_change=lambda key: win.use_side(key == "right"))
        self.side_switch.setToolTip("Which side Favorites, Locations and Drives open on")
        side.addWidget(self.side_switch)
        self.side_row.hide()
        outer.addWidget(self.side_row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inner = QWidget()
        self.lay = QVBoxLayout(self.inner)
        self.lay.setContentsMargins(12, 14, 12, 12)
        self.lay.setSpacing(2)
        self.scroll.setWidget(self.inner)
        outer.addWidget(self.scroll, 1)
        self.storage = DiskStorageBar(win)
        outer.addWidget(self.storage)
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
            is_trash = place.icon == "trash"
            row = SidebarRow(w, place.title, place.icon, place.path, is_trash=is_trash)
            if is_trash:
                row.clicked.connect(w.open_trash)
                row.menu.connect(w.trash_menu)
            else:
                row.clicked.connect(lambda path=place.path: w.open_on_side(path))
                row.menu.connect(lambda pos, path=place.path: w.place_menu(path, pos))
            self._add(row)
        drives = items.drives()
        if drives:
            self.lay.addSpacing(14)
            self.lay.addLayout(look.h_box(look.SectionLabel("Drives"), margins=(8, 0, 0, 6)))
            for place in drives:
                row = SidebarRow(w, place.title, place.icon, place.path)
                row.clicked.connect(lambda path=place.path: w.open_on_side(path))
                row.menu.connect(lambda pos, path=place.path: w.place_menu(path, pos))
                self._add(row)
        self.lay.addStretch(1)
        self.mark()

    def show_path(self, path: str) -> None:
        """Scrolls to a row (a drive that was just connected), once the new rows are laid out."""
        def go():
            row = next((r for r in self.rows if r.path == path), None)
            if row is not None:
                self.scroll.ensureWidgetVisible(row, 0, 12)
        QTimer.singleShot(50, go)

    def _add(self, row: SidebarRow) -> None:
        self.lay.addWidget(row)
        self.rows.append(row)

    def mark(self) -> None:
        w = self.win
        right = w.second_panel() == "split" and w.right_active
        self.side_row.setVisible(w.second_panel() == "split")
        self.side_switch.choose("right" if right else "left")
        current = w.action_folder if right or (w.workspace == "browse" and not w.search_active()) else None
        for row in self.rows:
            sel = current is not None and row.path == current
            if sel != row.selected:
                row.selected = sel
                row.update()
        self.storage.refresh()

    def repaint_rows(self) -> None:
        for row in self.rows:
            row.update()
        self.storage.refresh()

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
