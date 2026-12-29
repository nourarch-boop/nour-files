"""The white work area that shows items as tiles or rows, with groups, selection box, drag and drop.

One widget serves Browse (files) and Favorites (cards); a small delegate draws each kind.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QFontMetricsF, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QLineEdit

from . import look

FAVORITE_MIME = "application/x-nour-files-favorite"


@dataclass
class Entry:
    key: str
    item: object = None      # items.Item
    fav: object = None       # store.Favorite
    sub: str = ""            # second line for search results (folder)


@dataclass
class Section:
    title: str | None
    entries: list = field(default_factory=list)


class NameEditor(QLineEdit):
    """The name of an item, typed in the list itself. Return or a click elsewhere keeps it, Esc does not."""

    def __init__(self, canvas: "ItemCanvas", key: str, name: str, is_dir: bool):
        super().__init__(name, canvas.viewport())
        self.canvas, self.key = canvas, key
        self.stem = len(name) if is_dir else len(os.path.splitext(name)[0])
        self.setFont(look.ui(13, look.MEDIUM))
        if canvas.mode == "icons":
            self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h = look.p.hex
        self.setStyleSheet(f"QLineEdit {{ background: {h['surface']}; color: {h['text']}; border: 1px solid {h['accent_border']};"
                           f" border-radius: {look.p.r(7):.0f}px; padding: 0 6px; min-height: 0;"
                           f" selection-background-color: {h['accent']}; selection-color: {h['accent_text']}; }}")

    def begin(self) -> None:
        self.setFocus()
        self.setSelection(0, self.stem)

    def event(self, ev):
        if ev.type() == QEvent.Type.ShortcutOverride:       # every key is for the name while it is typed
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):  # noqa: N802
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.canvas.end_rename(keep=True)
        elif ev.key() == Qt.Key.Key_Escape:
            self.canvas.end_rename()
        else:
            super().keyPressEvent(ev)
            ev.accept()                                     # nothing goes on to the list

    def focusOutEvent(self, ev):  # noqa: N802
        super().focusOutEvent(ev)
        if self.canvas.editor is self and ev.reason() != Qt.FocusReason.PopupFocusReason:
            self.canvas.end_rename(keep=True)


class ItemCanvas(QAbstractScrollArea):
    activated = Signal(str, object)          # key, keyboard modifiers
    renamed = Signal(str, str)               # key, new name typed in the list (click, wait, click again)
    selectionChanged = Signal()
    menuRequested = Signal(object, QPoint)   # key (or None for empty space), global position
    dropFiles = Signal(list, str, object)    # paths, target folder ('' = this folder), modifiers
    reorder = Signal(str, str)               # favorite dragged, favorite it goes before
    reorderDone = Signal()
    spacePressed = Signal()
    emptyDoubleClicked = Signal()
    typed = Signal(str)            # a letter typed on the list (type to find)
    typeKey = Signal(str)          # backspace / next / prev / open / close while the type box is open

    def __init__(self, delegate, parent=None):
        super().__init__(parent)
        self.d = delegate
        self.mode = "icons"
        self.tile_min = 150
        self.sections: list[Section] = []
        self.flat: list[Entry] = []
        self.rects: list[tuple[QRectF, Entry]] = []
        self.headers: list[tuple[QRectF, str, int]] = []
        self.index: dict[str, int] = {}
        self.selected: set[str] = set()
        self.anchor: str | None = None
        self.focus_key: str | None = None
        self.hover_key: str | None = None
        self.drop_key: str | None = None
        self.drop_background = False
        self.type_matches: set[str] = set()
        self.cols = 1
        self.content_h = 0
        self.accept_background_drops = True
        self.bottom_room = 72          # space under the last row so the floating dock never hides it
        self.list_header = True
        self._edge = None            # the line between two headings that is being dragged
        self._over_edge = False
        self.empty_text = ""
        self._press: QPoint | None = None
        self._press_key: str | None = None
        self._band: QRectF | None = None
        self._band_base: set[str] = set()
        self._release_select: str | None = None
        self._dragging_favs: list[str] = []
        self._last_reorder = None
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.verticalScrollBar().setSingleStep(24)
        self._auto = QTimer(self)
        self._auto.setInterval(40)
        self._auto.timeout.connect(self._auto_scroll)
        self._auto_dy = 0
        self.type_active = lambda: False   # set by the window
        self.editor: NameEditor | None = None
        self._rename_key: str | None = None
        self._focus_at = 0.0
        self._rename_timer = QTimer(self)
        self._rename_timer.setSingleShot(True)
        self._rename_timer.timeout.connect(self._rename_due)
        look.on_theme(self.viewport().update)

    # ------------------------------------------------------------ data

    def set_sections(self, sections: list[Section], keep: bool = True) -> None:
        self.sections = sections
        self.flat = [e for s in sections for e in s.entries]
        self.index = {e.key: i for i, e in enumerate(self.flat)}
        if keep:
            self.selected &= set(self.index)
        else:
            self.selected = set()
        if self.anchor not in self.index:
            self.anchor = None
        if self.focus_key not in self.index:
            self.focus_key = None
        self.relayout()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.relayout()

    def set_tile_min(self, size: int) -> None:
        self.tile_min = size
        self.relayout()

    def selected_keys(self) -> list[str]:
        """The selection in list order."""
        return [e.key for e in self.flat if e.key in self.selected]

    def select(self, keys, focus: str | None = None, notify: bool = True) -> None:
        self.selected = {k for k in keys if k in self.index}
        if focus is None and self.selected:
            focus = next((e.key for e in self.flat if e.key in self.selected), None)
        self.focus_key = focus
        self.anchor = focus
        if focus:
            self.ensure_visible(focus)
        self.viewport().update()
        if notify:
            self.selectionChanged.emit()

    def select_all(self) -> None:
        self.select([e.key for e in self.flat], self.focus_key)

    def entry(self, key: str) -> Entry | None:
        i = self.index.get(key)
        return self.flat[i] if i is not None else None

    # ------------------------------------------------------------ layout

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.relayout()

    def relayout(self) -> None:
        width = max(200, self.viewport().width())
        self.rects, self.headers = [], []
        y = 12.0
        if self.mode == "icons":
            pad, gap = 16.0, 12.0
            cols = max(1, int((width - 2 * pad + gap) // (self.tile_min + gap)))
            tile_w = (width - 2 * pad - (cols - 1) * gap) / cols
            tile_h = self.d.tile_height(tile_w)
            self.cols = cols
            for s in self.sections:
                if not s.entries:
                    continue
                if s.title:
                    self.headers.append((QRectF(pad, y, width - 2 * pad, 30), s.title, len(s.entries)))
                    y += 36
                for i, e in enumerate(s.entries):
                    r, c = divmod(i, cols)
                    self.rects.append((QRectF(pad + c * (tile_w + gap), y + r * (tile_h + gap), tile_w, tile_h), e))
                rows = (len(s.entries) + cols - 1) // cols
                y += rows * (tile_h + gap) + 8
        else:
            pad = 10.0
            self.cols = 1
            if self.list_header and self.flat:
                self.headers.append((QRectF(pad, y - 4, width - 2 * pad, 24), "\x00columns", 0))
                y += 24
            row_h = self.d.row_height()
            for s in self.sections:
                if not s.entries:
                    continue
                if s.title:
                    self.headers.append((QRectF(pad, y + 4, width - 2 * pad, 28), s.title, len(s.entries)))
                    y += 34
                for e in s.entries:
                    self.rects.append((QRectF(pad, y, width - 2 * pad, row_h), e))
                    y += row_h
                y += 6
        self.content_h = int(y + 16 + self.bottom_room)
        sb = self.verticalScrollBar()
        sb.setPageStep(self.viewport().height())
        sb.setRange(0, max(0, self.content_h - self.viewport().height()))
        self.place_editor()
        self.viewport().update()

    def scrollContentsBy(self, dx, dy):  # noqa: N802
        self.place_editor()
        self.viewport().update()

    def _off(self) -> int:
        return self.verticalScrollBar().value()

    def rect_of(self, key: str) -> QRectF | None:
        i = self.index.get(key)
        if i is None or i >= len(self.rects):
            return None
        return self.rects[i][0]

    def ensure_visible(self, key: str) -> None:
        r = self.rect_of(key)
        if r is None:
            return
        sb = self.verticalScrollBar()
        top, h = sb.value(), self.viewport().height()
        if r.top() - 8 < top:
            sb.setValue(int(r.top() - 8))
        elif r.bottom() + 8 > top + h:
            sb.setValue(int(r.bottom() + 8 - h))

    def key_at(self, pos: QPointF) -> str | None:
        y = pos.y() + self._off()
        for r, e in self.rects:
            if r.top() <= y <= r.bottom() and r.left() <= pos.x() <= r.right():
                return e.key
        return None

    # ------------------------------------------------------------ painting

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        off = self._off()
        vh = self.viewport().height()
        if self.drop_background:
            p.setPen(QPen(look.p.accent_border, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.viewport().rect()).adjusted(3, 3, -3, -3), look.p.r(14), look.p.r(14))
        p.translate(0, -off)
        for r, title, count in self.headers:
            if r.bottom() < off or r.top() > off + vh:
                continue
            if title == "\x00columns":
                self.d.paint_list_header(p, r)
                continue
            p.setFont(look.caps(11))
            p.setPen(look.p.muted)
            label = f"{title.upper()}   {count}"
            p.drawText(r.adjusted(4, 0, 0, -8), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, label)
            p.setPen(QPen(look.p.border, 1))
            p.drawLine(QPointF(r.left(), r.bottom() - 2), QPointF(r.right(), r.bottom() - 2))
        for r, e in self.rects:
            if r.bottom() < off or r.top() > off + vh:
                continue
            state = {
                "selected": e.key in self.selected,
                "hover": e.key == self.hover_key,
                "drop": e.key == self.drop_key,
                "focus": e.key == self.focus_key and self.hasFocus(),
                "typematch": e.key in self.type_matches,
            }
            if self.mode == "icons":
                self.d.paint_tile(p, r, e, state)
            else:
                self.d.paint_row(p, r, e, state)
        if self._band is not None:
            p.setPen(QPen(look.p.accent_border, 1))
            fill = QColor(look.p.accent_soft)
            fill.setAlphaF(0.45)
            p.setBrush(fill)
            p.drawRoundedRect(self._band, 3, 3)
        p.translate(0, off)
        if not self.flat and self.empty_text:
            p.setPen(look.p.muted)
            p.setFont(look.ui(13))
            p.drawText(QRectF(self.viewport().rect()).adjusted(30, 0, -30, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self.empty_text)
        p.end()

    # ------------------------------------------------------------ mouse

    # ------------------------------------------------------------ list headings: drag the line between two of them

    def _edge_at(self, pos: QPointF):
        """(heading row, column on the right of the line) under the mouse."""
        find = getattr(self.d, "column_edges", None)
        if self.mode == "icons" or find is None:
            return None
        at = QPointF(pos.x(), pos.y() + self._off())
        for r, title, _n in self.headers:
            if title == "\x00columns" and r.contains(at):
                return next(((r, key) for key, x in find(r) if abs(x - at.x()) <= 6), None)
        return None

    def _drag_edge(self, pos: QPointF) -> None:
        r, key, x, start = self._edge
        self.d.move_edge(r, key, pos.x() - x, start)
        self.viewport().update()

    def mousePressEvent(self, ev: QMouseEvent):  # noqa: N802
        edge = self._edge_at(ev.position()) if ev.button() == Qt.MouseButton.LeftButton else None
        if edge:
            self.cancel_rename_click()
            self._edge = (*edge, ev.position().x(), list(self.d.ctx.columns()))
            return
        self.cancel_rename_click()
        mine = self.hasFocus() and time.monotonic() - self._focus_at > 0.4      # not the click that only brings you here
        self.setFocus()                                                         # (a name being typed is kept)
        pos = ev.position()
        key = self.key_at(pos)
        mods = ev.modifiers()
        if (ev.button() == Qt.MouseButton.LeftButton and mine and key and self.selected == {key}
                and not mods & ~Qt.KeyboardModifier.KeypadModifier and self._on_name(key, pos)):
            self._rename_key = key
        if ev.button() == Qt.MouseButton.RightButton:
            if key and key not in self.selected:
                self.select([key], key)
            self.menuRequested.emit(key, ev.globalPosition().toPoint())
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        self._press = pos.toPoint()
        self._press_key = key
        self._release_select = None
        if key:
            if mods & Qt.KeyboardModifier.ControlModifier:
                self.selected ^= {key}
                self.anchor = key
                self.focus_key = key
            elif mods & Qt.KeyboardModifier.ShiftModifier and self.anchor in self.index:
                a, b = sorted((self.index[self.anchor], self.index[key]))
                self.selected = {e.key for e in self.flat[a:b + 1]}
                self.focus_key = key
            elif key in self.selected and len(self.selected) > 1:
                self._release_select = key  # keep the group for a drag; a plain click selects only it
                self.focus_key = key
            else:
                self.selected = {key}
                self.anchor = key
                self.focus_key = key
            self.viewport().update()
            self.selectionChanged.emit()
        else:
            self._band_base = set(self.selected) if mods & (Qt.KeyboardModifier.ControlModifier |
                                                            Qt.KeyboardModifier.ShiftModifier) else set()
            if not self._band_base and self.selected:
                self.selected = set()
                self.viewport().update()
                self.selectionChanged.emit()

    def mouseMoveEvent(self, ev: QMouseEvent):  # noqa: N802
        pos = ev.position()
        if self._edge:
            self._drag_edge(pos)
            return
        if not ev.buttons():
            over = self._edge_at(pos) is not None
            if over != self._over_edge:
                self._over_edge = over
                self.viewport().setCursor(Qt.CursorShape.SplitHCursor if over else Qt.CursorShape.ArrowCursor)
        if not (ev.buttons() & Qt.MouseButton.LeftButton) or self._press is None:
            key = self.key_at(pos)
            if key != self.hover_key:
                self.hover_key = key
                self.viewport().update()
            return
        if (pos.toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        if self._press_key:
            self.cancel_rename_click()
            keys = self.selected_keys() or [self._press_key]
            self._press = None
            self._release_select = None
            self._start_drag(keys)
            return
        off = self._off()
        start = QPointF(self._press.x(), self._press.y() + off) if self._band is None else self._band_origin
        if self._band is None:
            self._band_origin = start
        cur = QPointF(pos.x(), pos.y() + off)
        self._band = QRectF(start, cur).normalized()
        hit = {e.key for r, e in self.rects if r.intersects(self._band)}
        new = self._band_base | hit
        if new != self.selected:
            self.selected = new
            if hit:
                first = next(e.key for e in self.flat if e.key in hit)
                self.anchor = self.anchor if self.anchor in new else first
                self.focus_key = next(e.key for e in reversed(self.flat) if e.key in hit)
            self.selectionChanged.emit()
        self._auto_dy = -18 if pos.y() < 24 else 18 if pos.y() > self.viewport().height() - 24 else 0
        if self._auto_dy and not self._auto.isActive():
            self._auto.start()
        self.viewport().update()

    def mouseReleaseEvent(self, ev: QMouseEvent):  # noqa: N802
        if self._edge:
            self._edge = None
            return
        if self._release_select and self._press is not None:
            self.selected = {self._release_select}
            self.anchor = self._release_select
            self.viewport().update()
            self.selectionChanged.emit()
        self._press = None
        self._release_select = None
        self._band = None
        self._auto.stop()
        self.viewport().update()
        if self._rename_key and ev.button() == Qt.MouseButton.LeftButton:
            self._rename_timer.start(QApplication.doubleClickInterval())        # a double-click still opens

    # ------------------------------------------------------------ click, wait, click again: rename in place

    def _name_rect(self, key: str) -> QRectF | None:
        r, e, find = self.rect_of(key), self.entry(key), getattr(self.d, "name_rect", None)
        return find(r, e, self.mode).translated(0, -self._off()) if r is not None and find else None

    def _on_name(self, key: str, pos: QPointF) -> bool:
        r = self._name_rect(key)
        if r is None:
            return False
        name = self.entry(key).item.name
        wide = QFontMetricsF(look.ui(13, look.SEMI)).horizontalAdvance(name) + 16
        if wide < r.width():
            r = QRectF(r.center().x() - wide / 2, r.top(), wide, r.height()) if self.mode == "icons" else QRectF(r.left() - 8, r.top(), wide, r.height())
        return r.contains(pos)

    def cancel_rename_click(self) -> None:
        self._rename_key = None
        self._rename_timer.stop()

    def _rename_due(self) -> None:
        key, self._rename_key = self._rename_key, None
        if key and self.selected == {key} and self.hasFocus() and self.isVisible():
            self.start_rename(key)

    def start_rename(self, key: str) -> None:
        self.end_rename()
        e = self.entry(key)
        if e is None or self._name_rect(key) is None:
            return
        self.ensure_visible(key)
        self.editor = NameEditor(self, key, e.item.name, e.item.is_dir)
        self.place_editor()
        self.editor.show()
        self.editor.begin()

    def place_editor(self) -> None:
        if self.editor is None:
            return
        r = self._name_rect(self.editor.key)
        if r is None:                       # the item left the list
            self.end_rename()
            return
        h = 26
        top = r.top() - 4 if self.mode == "icons" else r.center().y() - h / 2
        self.editor.setGeometry(int(r.left() - (0 if self.mode == "icons" else 9)), int(top), int(r.width()), h)

    def end_rename(self, keep: bool = False) -> None:
        ed, self.editor = self.editor, None
        if ed is None:
            return
        key, name = ed.key, ed.text()
        had = ed.hasFocus()
        ed.hide()
        ed.deleteLater()
        if had:
            self.setFocus()
        if keep:
            self.renamed.emit(key, name)

    def focusInEvent(self, ev):  # noqa: N802
        self._focus_at = time.monotonic()
        super().focusInEvent(ev)

    def mouseDoubleClickEvent(self, ev: QMouseEvent):  # noqa: N802
        self.cancel_rename_click()
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        if self._edge_at(ev.position()):          # back to the standard widths
            self.d.ctx.reset_columns()
            self.viewport().update()
            return
        key = self.key_at(ev.position())
        if key:
            self.activated.emit(key, ev.modifiers())
        else:
            self.emptyDoubleClicked.emit()

    def leaveEvent(self, _):  # noqa: N802
        if self.hover_key:
            self.hover_key = None
            self.viewport().update()

    def _auto_scroll(self):
        if not self._auto_dy:
            self._auto.stop()
            return
        sb = self.verticalScrollBar()
        sb.setValue(sb.value() + self._auto_dy)

    # ------------------------------------------------------------ dragging out

    def _start_drag(self, keys: list[str]) -> None:
        entries = [self.entry(k) for k in keys if self.entry(k)]
        data: QMimeData = self.d.drag_mime(entries)
        if data is None:
            return
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self._drag_pixmap(entries))
        drag.setHotSpot(QPoint(30, 30))
        self._dragging_favs = keys if data.hasFormat(FAVORITE_MIME) else []
        self._last_reorder = None
        drag.exec(Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, Qt.DropAction.MoveAction)
        if self._dragging_favs:
            self._dragging_favs = []
            self.reorderDone.emit()
        self.drop_key = None
        self.drop_background = False
        self.viewport().update()

    def _drag_pixmap(self, entries) -> QPixmap:
        dpr = 2.0
        pm = QPixmap(int(64 * dpr), int(64 * dpr))
        pm.fill(Qt.GlobalColor.transparent)
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.d.paint_drag(p, QRectF(4, 4, 52, 52), entries[0])
        if len(entries) > 1:
            p.setBrush(look.p.accent)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(38, 0, 24, 24))
            p.setPen(look.p.accent_text)
            p.setFont(look.ui(11, look.BOLD))
            p.drawText(QRectF(38, 0, 24, 24), Qt.AlignmentFlag.AlignCenter, str(len(entries)))
        p.end()
        return pm

    # ------------------------------------------------------------ dropping in

    def dragEnterEvent(self, ev):  # noqa: N802
        md = ev.mimeData()
        if md.hasUrls() or md.hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):  # noqa: N802
        md = ev.mimeData()
        pos = ev.position()
        self._auto_dy = -16 if pos.y() < 30 else 16 if pos.y() > self.viewport().height() - 30 else 0
        if self._auto_dy and not self._auto.isActive():
            self._auto.start()
        key = self.key_at(pos)
        if md.hasFormat(FAVORITE_MIME):
            dragged = bytes(md.data(FAVORITE_MIME)).decode("utf-8").split("\n")[0]
            if key and key != dragged and self._last_reorder != (dragged, key):
                self._last_reorder = (dragged, key)
                self.reorder.emit(dragged, key)
            elif not key:
                self._last_reorder = None
            ev.acceptProposedAction()
            return
        dragging = {u.toLocalFile() for u in md.urls()}
        target = key if key and key not in dragging and self.d.is_drop_folder(self.entry(key)) else None
        background = target is None and self.accept_background_drops and self.d.background_accepts(dragging)
        if target != self.drop_key or background != self.drop_background:
            self.drop_key, self.drop_background = target, background
            self.viewport().update()
        if target or background:
            copy = bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier)
            ev.setDropAction(Qt.DropAction.CopyAction if copy else Qt.DropAction.MoveAction)
            ev.accept()
        else:
            ev.ignore()

    def dragLeaveEvent(self, _):  # noqa: N802
        self.drop_key = None
        self.drop_background = False
        self._auto.stop()
        self.viewport().update()

    def dropEvent(self, ev):  # noqa: N802
        self._auto.stop()
        md = ev.mimeData()
        if md.hasFormat(FAVORITE_MIME):
            ev.acceptProposedAction()
            self.reorderDone.emit()
            return
        target, background = self.drop_key, self.drop_background
        self.drop_key = None
        self.drop_background = False
        self.viewport().update()
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if not paths or not (target or background):
            ev.ignore()
            return
        # We do the move ourselves; the app the files came from is told "copy", so it never deletes anything.
        ev.setDropAction(Qt.DropAction.CopyAction)
        ev.accept()
        self.dropFiles.emit(paths, target or "", ev.modifiers())

    # ------------------------------------------------------------ keys

    def event(self, ev):  # noqa: A003
        if ev.type() == QEvent.Type.KeyPress and ev.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and self.type_active():
            self.typeKey.emit("prev" if ev.key() == Qt.Key.Key_Backtab else "next")
            return True
        return super().event(ev)

    def keyPressEvent(self, ev: QKeyEvent):  # noqa: N802
        self.cancel_rename_click()
        k = ev.key()
        mods = ev.modifiers()
        plain = not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier |
                             Qt.KeyboardModifier.MetaModifier))
        active = self.type_active()
        if active:
            special = {Qt.Key.Key_Backspace: "backspace", Qt.Key.Key_Down: "next", Qt.Key.Key_Up: "prev",
                       Qt.Key.Key_Return: "open", Qt.Key.Key_Enter: "open", Qt.Key.Key_Escape: "close",
                       Qt.Key.Key_Delete: "close"}
            if k in special:
                self.typeKey.emit(special[k])
                return
            if k in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
                self.typeKey.emit("close")
        text = ev.text()
        if plain and len(text) == 1 and text.isprintable() and (text != " " or active):
            self.typed.emit(text)
            return
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.focus_key:
                self.activated.emit(self.focus_key, ev.modifiers())
            return
        if k == Qt.Key.Key_Space and not ev.modifiers():
            self.spacePressed.emit()
            return
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1,
                Qt.Key.Key_Up: -self.cols, Qt.Key.Key_Down: self.cols}.get(k)
        if self.mode == "list" and k in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = None
        if k == Qt.Key.Key_Home:
            self._move_to(0, ev)
            return
        if k == Qt.Key.Key_End:
            self._move_to(len(self.flat) - 1, ev)
            return
        if step is not None and self.flat and not (ev.modifiers() & Qt.KeyboardModifier.AltModifier):
            cur = self.index.get(self.focus_key, -1)
            nxt = 0 if cur < 0 else max(0, min(len(self.flat) - 1, cur + step))
            self._move_to(nxt, ev)
            return
        super().keyPressEvent(ev)

    def _move_to(self, i: int, ev: QKeyEvent) -> None:
        if not self.flat:
            return
        key = self.flat[i].key
        if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.anchor in self.index:
            a, b = sorted((self.index[self.anchor], i))
            self.selected = {e.key for e in self.flat[a:b + 1]}
        else:
            self.selected = {key}
            self.anchor = key
        self.focus_key = key
        self.ensure_visible(key)
        self.viewport().update()
        self.selectionChanged.emit()

    def sizeHint(self):  # noqa: N802
        return QSize(500, 400)


def elide(painter: QPainter, text: str, width: float, mode=Qt.TextElideMode.ElideMiddle) -> str:
    return painter.fontMetrics().elidedText(text, mode, int(max(10, width)))


def two_lines(painter: QPainter, text: str, rect: QRectF, align=Qt.AlignmentFlag.AlignHCenter) -> float:
    """Draw a name on up to two lines (wrapping anywhere), the rest elided in the middle. Returns height used."""
    fm = painter.fontMetrics()
    width = int(rect.width())
    if fm.horizontalAdvance(text) <= width:
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), fm.height()), align | Qt.AlignmentFlag.AlignTop, text)
        return fm.height()
    # find how much fits on line one
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fm.horizontalAdvance(text[:mid]) <= width:
            lo = mid
        else:
            hi = mid - 1
    cut = lo
    space = text.rfind(" ", 0, cut + 1)
    if space > cut * 0.5:
        cut = space + 1
    first, rest = text[:cut].rstrip(), text[cut:].lstrip()
    second = fm.elidedText(rest, Qt.TextElideMode.ElideMiddle, width)
    lh = fm.height()
    painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), lh), align | Qt.AlignmentFlag.AlignTop, first)
    painter.drawText(QRectF(rect.left(), rect.top() + lh, rect.width(), lh), align | Qt.AlignmentFlag.AlignTop, second)
    return lh * 2


__all__ = ["ItemCanvas", "Entry", "Section", "FAVORITE_MIME", "elide", "two_lines", "QRect"]
