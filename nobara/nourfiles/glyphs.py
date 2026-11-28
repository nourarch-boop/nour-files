"""Drawn icons: folders (any colour), document pages with their extension, and the favorite star."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen

from . import look


def folder(p: QPainter, rect: QRectF, color: QColor | None = None) -> None:
    """A folder in the shape of the Mac version's FolderGlyph: back with a tab, front body."""
    w = min(rect.width(), rect.height() * 1.22)
    h = w * 0.80
    x = rect.center().x() - w / 2
    y = rect.center().y() - h / 2
    base = QColor(color) if color is not None else look.p.folder
    back = base.darker(118) if color is not None else look.p.folder_back
    radius = max(2.0, w * 0.06)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    tab_w = w * 0.40
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y + h * 0.06, w, h * 0.94), radius, radius)
    tab = QPainterPath()
    tab.addRoundedRect(QRectF(x, y, tab_w, h * 0.22), radius, radius)
    p.setBrush(back)
    p.drawPath(path.united(tab))
    body = QRectF(x, y + h * 0.20, w, h * 0.80)
    grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    grad.setColorAt(0, base.lighter(108))
    grad.setColorAt(1, base)
    p.setBrush(grad)
    p.drawRoundedRect(body, radius, radius)
    p.setPen(QPen(QColor(255, 255, 255, 70), max(1.0, w * 0.012)))
    p.drawLine(QPointF(body.left() + radius, body.top() + 1), QPointF(body.right() - radius, body.top() + 1))
    p.restore()


def document(p: QPainter, rect: QRectF, label: str = "", tint: QColor | None = None) -> None:
    """A white page with a folded corner and the extension written near the bottom."""
    h = min(rect.height(), rect.width() * 1.28)
    w = h * 0.78
    x = rect.center().x() - w / 2
    y = rect.center().y() - h / 2
    fold = w * 0.28
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    page = QPainterPath()
    page.moveTo(x + 3, y)
    page.lineTo(x + w - fold, y)
    page.lineTo(x + w, y + fold)
    page.lineTo(x + w, y + h - 3)
    page.quadTo(x + w, y + h, x + w - 3, y + h)
    page.lineTo(x + 3, y + h)
    page.quadTo(x, y + h, x, y + h - 3)
    page.lineTo(x, y + 3)
    page.quadTo(x, y, x + 3, y)
    p.setPen(QPen(look.p.border_strong if not look.p.dark else look.p.border, 1))
    p.setBrush(QColor("#ffffff") if not look.p.dark else look.p.surface_alt)
    p.drawPath(page)
    corner = QPainterPath()
    corner.moveTo(x + w - fold, y)
    corner.lineTo(x + w - fold, y + fold - 2)
    corner.quadTo(x + w - fold, y + fold, x + w - fold + 2, y + fold)
    corner.lineTo(x + w, y + fold)
    p.setBrush(look.p.inset)
    p.drawPath(corner)
    if tint is not None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tint)
        p.drawRoundedRect(QRectF(x + w * 0.18, y + h * 0.30, w * 0.64, h * 0.05), 1, 1)
    if label and w > 26:
        f = look.ui(max(7, min(15, w * 0.17)), look.SEMI)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        p.setFont(f)
        p.setPen(look.p.muted)
        p.drawText(QRectF(x, y + h * 0.62, w, h * 0.30), Qt.AlignmentFlag.AlignCenter, label.upper()[:5])
    p.restore()


def zipper(p: QPainter, rect: QRectF) -> None:
    """An archive: a page with a zipper down the middle."""
    document(p, rect, "")
    h = min(rect.height(), rect.width() * 1.28)
    w = h * 0.78
    cx = rect.center().x()
    top = rect.center().y() - h / 2
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(look.p.border_strong)
    step = max(2.0, h * 0.045)
    yy = top + h * 0.06
    i = 0
    while yy < top + h * 0.48:
        p.drawRect(QRectF(cx - (step if i % 2 else 0), yy, step, step * 0.8))
        yy += step
        i += 1
    p.drawRoundedRect(QRectF(cx - step * 0.9, yy, step * 1.8, step * 2.4), 1.5, 1.5)
    f = look.ui(max(7, min(15, w * 0.17)), look.SEMI)
    p.setFont(f)
    p.setPen(look.p.muted)
    p.drawText(QRectF(rect.left(), top + h * 0.66, rect.width(), h * 0.26), Qt.AlignmentFlag.AlignCenter, "ZIP")
    p.restore()


def for_item(p: QPainter, rect: QRectF, category: str, ext: str, color: QColor | None = None) -> None:
    if category == "folder":
        folder(p, rect, color)
    elif category == "archive":
        zipper(p, rect)
    else:
        document(p, rect, ext)


def star(p: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pm = look.pixmap("star", color, int(size), fill=True)
    p.drawPixmap(QRectF(center.x() - size / 2, center.y() - size / 2, size, size), pm, QRectF(pm.rect()))
