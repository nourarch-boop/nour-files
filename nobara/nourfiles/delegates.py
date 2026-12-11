"""How a file tile / row and a favorite card / row are drawn."""
from __future__ import annotations

import os

from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

from . import fileicons, glyphs, look
from .canvas import FAVORITE_MIME, Entry, elide, two_lines
from .items import fmt_date, fmt_size, plural


def _card_bg(p: QPainter, r: QRectF, state: dict, radius: float, always: bool = False) -> None:
    if state.get("drop"):
        p.setPen(QPen(look.p.accent_border, 2))
        p.setBrush(look.p.accent_soft)
    elif state.get("selected"):
        p.setPen(QPen(look.p.selected_border, 1.4))
        p.setBrush(look.p.accent_soft)
    elif state.get("hover"):
        p.setPen(QPen(look.p.border, 1) if always else Qt.PenStyle.NoPen)
        p.setBrush(look.p.surface_alt)
    elif always:
        p.setPen(QPen(look.p.border, 1))
        p.setBrush(look.p.surface)
    else:
        return
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


def _type_ring(p: QPainter, r: QRectF, state: dict, radius: float) -> None:
    """Type to find: the other matches get a dashed ring."""
    if state.get("typematch") and not state.get("selected"):
        pen = QPen(look.p.accent_border, 1.3)
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius, radius)


def _fit(pm: QPixmap, box: QRectF) -> QRectF:
    w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
    if w <= 0 or h <= 0:
        return box
    s = min(box.width() / w, box.height() / h)
    return QRectF(box.center().x() - w * s / 2, box.center().y() - h * s / 2, w * s, h * s)


def _cover(p: QPainter, pm: QPixmap, box: QRectF, radius: float) -> None:
    """Fill the box with the picture (cropped), rounded corners."""
    w, h = pm.width(), pm.height()
    s = max(box.width() / w, box.height() / h)
    src_w, src_h = box.width() / s, box.height() / s
    src = QRectF((w - src_w) / 2, (h - src_h) / 2, src_w, src_h)
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path)
    p.drawPixmap(box, pm, src)
    p.restore()


def draw_picture(p: QPainter, ctx, item, box: QRectF, framed: bool = True) -> None:
    """Thumbnail when there is one, otherwise the file's own icon (a program's logo, its kind's icon), otherwise
    the drawn icon for its kind."""
    pm = None
    if not item.is_dir:
        pm = ctx.thumbs.get(item.path, max(box.width(), box.height()) * 2)
    if pm is not None and not pm.isNull():
        r = _fit(pm, box)
        if item.category in ("video", "audio"):
            radius = max(2.0, min(6.0, min(r.width(), r.height()) * 0.12))
            path = QPainterPath()
            path.addRoundedRect(r, radius, radius)
            p.save()
            p.setClipPath(path)
            p.drawPixmap(r, pm, QRectF(pm.rect()))
            p.restore()
            if framed:
                p.setPen(QPen(QColor(0, 0, 0, 36), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            if item.category == "video":
                glyphs.play_badge(p, r)
        else:
            p.drawPixmap(r, pm, QRectF(pm.rect()))
            if framed:
                p.setPen(QPen(QColor(0, 0, 0, 28), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        return
    if fileicons.paint(p, box, item):
        return
    glyphs.for_item(p, box, item.category, item.ext, ctx.folder_color(item.path) if item.is_dir else None)


class BrowseDelegate:
    def __init__(self, ctx):
        self.ctx = ctx

    # tiles
    def tile_height(self, w: float) -> float:
        return 10 + w * 0.60 + 8 + 34 + 16 + 8

    def paint_tile(self, p: QPainter, r: QRectF, e: Entry, state: dict) -> None:
        it = e.item
        faded = self.ctx.is_cut(it.path)
        if faded:
            p.setOpacity(0.42)
        _card_bg(p, r, state, look.p.r(14))
        _type_ring(p, r, state, look.p.r(14))
        img = QRectF(r.left() + 10, r.top() + 10, r.width() - 20, r.width() * 0.60)
        if it.is_dir:
            glyphs.folder(p, img.adjusted(img.width() * 0.16, img.height() * 0.08, -img.width() * 0.16, -img.height() * 0.04),
                          self.ctx.folder_color(it.path))
        else:
            draw_picture(p, self.ctx, it, img)
        p.setPen(look.p.text)
        p.setFont(look.ui(13, look.SEMI if state.get("selected") else look.MEDIUM))
        name_r = QRectF(r.left() + 8, img.bottom() + 8, r.width() - 16, 34)
        used = two_lines(p, it.name, name_r)
        p.setFont(look.ui(11))
        p.setPen(look.p.muted)
        sub = e.sub or (fmt_date(it.modified) if it.is_dir else fmt_size(it.size))
        p.drawText(QRectF(r.left() + 6, name_r.top() + used + 1, r.width() - 12, 16),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, elide(p, sub, r.width() - 12))
        p.setOpacity(1.0)

    # rows
    def row_height(self) -> float:
        return max(46.0 if self.ctx.searching() else 36.0, self.ctx.list_size() + 12.0)

    def _columns(self, r: QRectF) -> dict:
        kind_w = 160 if r.width() > 720 else 0
        size_w = 84
        date_w = 140 if r.width() > 460 else 0
        right = r.right() - 10
        cols = {}
        if kind_w:
            cols["kind"] = QRectF(right - kind_w, r.top(), kind_w, r.height())
            right -= kind_w + 10
        cols["size"] = QRectF(right - size_w, r.top(), size_w, r.height())
        right -= size_w + 12
        if date_w:
            cols["date"] = QRectF(right - date_w, r.top(), date_w, r.height())
            right -= date_w + 10
        gap = max(44.0, self.ctx.list_size() + 20.0)
        cols["name"] = QRectF(r.left() + gap, r.top(), right - r.left() - gap, r.height())
        return cols

    def paint_list_header(self, p: QPainter, r: QRectF) -> None:
        cols = self._columns(r)
        p.setFont(look.caps(10))
        p.setPen(look.p.muted)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for key, title, align in (("name", "Name", left), ("date", "Modified", left),
                                  ("size", "Size", Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                                  ("kind", "Kind", left)):
            if key in cols:
                p.drawText(cols[key], align, title.upper())
        p.setPen(QPen(look.p.border, 1))
        p.drawLine(QPointF(r.left(), r.bottom()), QPointF(r.right(), r.bottom()))

    def paint_row(self, p: QPainter, r: QRectF, e: Entry, state: dict) -> None:
        it = e.item
        faded = self.ctx.is_cut(it.path)
        if faded:
            p.setOpacity(0.42)
        _card_bg(p, r.adjusted(0, 1, 0, -1), state, look.p.r(9))
        _type_ring(p, r.adjusted(0, 1, 0, -1), state, look.p.r(9))
        s = max(22.0, float(self.ctx.list_size()))
        icon_box = QRectF(r.left() + 10, r.center().y() - s / 2, s, s)
        if it.is_dir:
            glyphs.folder(p, icon_box.adjusted(1, 3, -1, -2), self.ctx.folder_color(it.path))
        else:
            draw_picture(p, self.ctx, it, icon_box)
        cols = self._columns(r)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.setPen(look.p.text)
        p.setFont(look.ui(13, look.SEMI if state.get("selected") else look.NORMAL))
        if e.sub:
            top = QRectF(cols["name"].left(), r.top() + 5, cols["name"].width(), 20)
            p.drawText(top, left, elide(p, it.name, top.width()))
            p.setFont(look.ui(11))
            p.setPen(look.p.muted)
            bottom = QRectF(cols["name"].left(), r.top() + 24, cols["name"].width(), 16)
            p.drawText(bottom, left, elide(p, e.sub, bottom.width(), Qt.TextElideMode.ElideLeft))
        else:
            p.drawText(cols["name"], left, elide(p, it.name, cols["name"].width()))
        p.setFont(look.ui(12))
        p.setPen(look.p.muted)
        if "date" in cols:
            p.drawText(cols["date"], left, fmt_date(it.modified, True))
        p.drawText(cols["size"], Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   "—" if it.is_dir else fmt_size(it.size))
        if "kind" in cols:
            p.drawText(cols["kind"], left, elide(p, it.kind, cols["kind"].width(), Qt.TextElideMode.ElideRight))
        p.setOpacity(1.0)

    # drag and drop
    def is_drop_folder(self, e: Entry | None) -> bool:
        return bool(e and e.item and e.item.is_dir)

    def background_accepts(self, dragging: set) -> bool:
        return self.ctx.background_accepts(dragging)

    def drag_mime(self, entries) -> QMimeData:
        data = QMimeData()
        paths = [e.item.path for e in entries]
        data.setUrls([QUrl.fromLocalFile(x) for x in paths])
        data.setText("\n".join(paths))
        return data

    def paint_drag(self, p: QPainter, r: QRectF, e: Entry) -> None:
        if e.item.is_dir:
            glyphs.folder(p, r, self.ctx.folder_color(e.item.path))
        else:
            draw_picture(p, self.ctx, e.item, r)


class FavoriteDelegate:
    def __init__(self, ctx):
        self.ctx = ctx
        self.counts: dict[str, int | None] = {}

    def count(self, path: str) -> int | None:
        if path not in self.counts:
            try:
                with os.scandir(path) as it:
                    self.counts[path] = sum(1 for x in it if not x.name.startswith("."))
            except OSError:
                self.counts[path] = None
        return self.counts[path]

    def _info(self, fav) -> str:
        path = fav.path
        if not os.path.exists(path):
            return "Not found — moved or on a drive that is not connected"
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            mtime = None
        if os.path.isdir(path):
            n = self.count(path)
            return f"{plural(n, 'item') if n is not None else '—'} · {fmt_date(mtime)}"
        return f"{fmt_size(os.path.getsize(path))} · {fmt_date(mtime)}"

    def tile_height(self, w: float) -> float:
        return 8 + w * 0.56 + 10 + 18 + 16 + 16 + 10

    def _art(self, p: QPainter, fav, box: QRectF) -> None:
        radius = look.p.r(10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.p.inset)
        p.drawRoundedRect(box, radius, radius)
        path = fav.path
        if not os.path.exists(path):
            p.drawPixmap(QRectF(box.center().x() - 14, box.center().y() - 14, 28, 28), look.pixmap("file", look.p.muted, 28),
                         QRectF(0, 0, 56, 56))
            return
        if not os.path.isdir(path):
            item = self.ctx.item_for(path)
            if item is not None:
                draw_picture(p, self.ctx, item, box.adjusted(10, 10, -10, -10))
            return
        pics = self.ctx.thumbs.mosaic(path) or []
        pms = [self.ctx.thumbs.get(x, box.width()) for x in pics]
        pms = [x for x in pms if x is not None and not x.isNull()]
        if not pms:
            glyphs.folder(p, box.adjusted(box.width() * 0.3, box.height() * 0.22, -box.width() * 0.3, -box.height() * 0.2),
                          self.ctx.folder_color(path))
            return
        gap = 3
        if len(pms) == 1:
            _cover(p, pms[0], box, radius)
        elif len(pms) == 2:
            half = (box.width() - gap) / 2
            _cover(p, pms[0], QRectF(box.left(), box.top(), half, box.height()), radius)
            _cover(p, pms[1], QRectF(box.left() + half + gap, box.top(), half, box.height()), radius)
        else:
            half_w = (box.width() - gap) / 2
            half_h = (box.height() - gap) / 2
            cells = [QRectF(box.left(), box.top(), half_w, half_h), QRectF(box.left() + half_w + gap, box.top(), half_w, half_h),
                     QRectF(box.left(), box.top() + half_h + gap, half_w, half_h),
                     QRectF(box.left() + half_w + gap, box.top() + half_h + gap, half_w, half_h)]
            if len(pms) == 3:
                cells = cells[:2] + [QRectF(box.left(), box.top() + half_h + gap, box.width(), half_h)]
            for pm, cell in zip(pms, cells):
                _cover(p, pm, cell, radius * 0.6)

    def _star(self, p: QPainter, fav, center: QPointF, size: float) -> None:
        col = self.ctx.folder_color(fav.path) or look.p.muted
        glyphs.star(p, center, size, col)

    def paint_tile(self, p: QPainter, r: QRectF, e: Entry, state: dict) -> None:
        fav = e.fav
        if not fav.exists:
            p.setOpacity(0.6)
        _card_bg(p, r, state, look.p.r(16), always=True)
        _type_ring(p, r, state, look.p.r(16))
        art = QRectF(r.left() + 8, r.top() + 8, r.width() - 16, r.width() * 0.56)
        self._art(p, fav, art)
        y = art.bottom() + 10
        self._star(p, fav, QPointF(r.left() + 18, y + 9), 13)
        p.setPen(look.p.text)
        p.setFont(look.ui(13, look.SEMI))
        p.drawText(QRectF(r.left() + 30, y, r.width() - 40, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   elide(p, fav.title, r.width() - 40, Qt.TextElideMode.ElideRight))
        p.setFont(look.ui(11))
        p.setPen(look.p.muted)
        folder = os.path.dirname(fav.path.rstrip("/"))
        p.drawText(QRectF(r.left() + 12, y + 18, r.width() - 24, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   elide(p, self.ctx.short_path(folder), r.width() - 24, Qt.TextElideMode.ElideLeft))
        p.drawText(QRectF(r.left() + 12, y + 34, r.width() - 24, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   elide(p, self._info(fav), r.width() - 24, Qt.TextElideMode.ElideRight))
        p.setOpacity(1.0)

    def row_height(self) -> float:
        return max(52.0, self.ctx.list_size() + 22.0)

    def paint_list_header(self, p: QPainter, r: QRectF) -> None:
        p.setFont(look.caps(10))
        p.setPen(look.p.muted)
        p.drawText(r.adjusted(54, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "FAVORITE")
        p.drawText(r.adjusted(0, 0, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "CONTENTS")
        p.setPen(QPen(look.p.border, 1))
        p.drawLine(QPointF(r.left(), r.bottom()), QPointF(r.right(), r.bottom()))

    def paint_row(self, p: QPainter, r: QRectF, e: Entry, state: dict) -> None:
        fav = e.fav
        if not fav.exists:
            p.setOpacity(0.6)
        _card_bg(p, r.adjusted(0, 1, 0, -1), state, look.p.r(10))
        _type_ring(p, r.adjusted(0, 1, 0, -1), state, look.p.r(10))
        art = QRectF(r.left() + 10, r.top() + 7, 52, r.height() - 14)
        self._art(p, fav, art)
        x = art.right() + 12
        info_w = 210 if r.width() > 520 else 0
        self._star(p, fav, QPointF(x + 6, r.top() + 16), 12)
        p.setPen(look.p.text)
        p.setFont(look.ui(13, look.SEMI))
        p.drawText(QRectF(x + 16, r.top() + 6, r.width() - x - info_w - 20, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   elide(p, fav.title, r.width() - x - info_w - 20, Qt.TextElideMode.ElideRight))
        p.setFont(look.ui(11))
        p.setPen(look.p.muted)
        p.drawText(QRectF(x, r.top() + 26, r.right() - x - info_w - 10, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   elide(p, self.ctx.short_path(fav.path), r.right() - x - info_w - 10, Qt.TextElideMode.ElideLeft))
        if info_w:
            p.drawText(QRectF(r.right() - info_w - 12, r.top(), info_w, r.height()),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._info(fav))
        p.setOpacity(1.0)

    def is_drop_folder(self, e: Entry | None) -> bool:
        return bool(e and e.fav and os.path.isdir(e.fav.path))

    def background_accepts(self, dragging: set) -> bool:
        return False

    def drag_mime(self, entries) -> QMimeData:
        data = QMimeData()
        data.setData(FAVORITE_MIME, "\n".join(e.key for e in entries).encode("utf-8"))
        return data

    def paint_drag(self, p: QPainter, r: QRectF, e: Entry) -> None:
        p.setPen(QPen(look.p.border, 1))
        p.setBrush(look.p.surface)
        p.drawRoundedRect(r, 10, 10)
        self._art(p, e.fav, r.adjusted(4, 4, -4, -4))
