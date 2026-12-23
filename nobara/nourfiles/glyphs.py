"""Drawn icons: folders (any colour), document pages with their extension, and the favorite star."""
from __future__ import annotations

import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from . import look
from .items import fmt_size, plural


_DEFAULT_FOLDER_COLOR = "#245fb7"

_FOLDER_KINDS = (
    (("screenshots", "screenshot", "screen captures", "screen capture"), "#19804b", "camera"),
    (("videos", "video", "movies", "movie", "films"), "#157d95", "film"),
    (("images", "image", "pictures", "photos", "photographs"), "#b46413", "image"),
    (("documents", "document", "docs"), _DEFAULT_FOLDER_COLOR, "file-text"),
    (("pdf", "pdfs"), "#b93642", "file-stack"),
    (("audio", "music", "sounds", "podcasts"), "#b32463", "music"),
    (("installers", "installer", "packages", "apps"), "#515d6d", "package-open"),
    (("other", "misc", "miscellaneous"), "#646873", "ellipsis"),
    (("archives", "archive", "backups", "backup"), "#5c48b9", "archive"),
    (("downloads", "download"), "#5c48b9", "download"),
)


def _folder_kind(name: str) -> tuple[QColor, str]:
    words = " " + re.sub(r"[^\w]+|_+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)).casefold() + " "
    for aliases, color, icon in _FOLDER_KINDS:
        if any(f" {alias} " in words for alias in aliases):
            return QColor(color), icon
    return QColor(_DEFAULT_FOLDER_COLOR), "folder"


def folder(p: QPainter, rect: QRectF, color: QColor | None = None, *, name: str = "",
           stats: tuple[int, int, bool] | None = None, pictures: tuple[QPixmap | None, ...] = ()) -> None:
    """Paint file cards behind a translucent, tinted folder front."""
    base, icon = _folder_kind(name)
    if color is not None:
        base = QColor(color)
    scale = min(rect.width() / 100, rect.height() / 94)
    if scale <= 0:
        return
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.center().x() - 50 * scale, rect.center().y() - 47 * scale)
    p.scale(scale, scale)
    p.setPen(Qt.PenStyle.NoPen)

    back = QPainterPath(QPointF(1, 81))
    back.lineTo(1, 15)
    back.quadTo(1, 2, 14, 2)
    back.lineTo(34, 2)
    back.cubicTo(42, 2, 44, 13, 52, 13)
    back.lineTo(88, 13)
    back.quadTo(99, 13, 99, 24)
    back.lineTo(99, 82)
    back.quadTo(99, 93, 88, 93)
    back.lineTo(12, 93)
    back.quadTo(1, 93, 1, 81)
    back.closeSubpath()
    p.fillPath(back, base)

    if stats is None or stats[0]:
        for x, y, angle, shade in ((19, 25, 2, "#d8ddf0"), (22, 23, 5, "#edf0fa"), (26, 20, 8, "#ffffff")):
            p.save()
            p.translate(x, y)
            p.rotate(angle)
            p.setBrush(QColor(shade))
            p.drawRoundedRect(QRectF(0, 0, 65, 54), 3, 3)
            p.restore()
        if scale >= 0.58:
            p.save()
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for index, picture in enumerate(pictures or (None,)):
                card = QRectF(30 + index * 15, 39 + index * 2, 28, 35)
                clip = QPainterPath()
                clip.addRoundedRect(card, 3, 3)
                p.fillPath(clip, QColor("#f6f8fd"))
                if picture is not None:
                    p.save()
                    p.setClipPath(clip)
                    side = min(picture.width(), picture.height())
                    src = QRectF((picture.width() - side) / 2, (picture.height() - side) / 2, side, side)
                    p.drawPixmap(card, picture, src)
                    p.restore()
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor("#c2cbe0"))
                    p.drawRoundedRect(card.adjusted(4, 5, -6, -27), 1, 1)
                    p.drawRoundedRect(card.adjusted(4, 12, -4, -20), 1, 1)
                    p.drawRoundedRect(card.adjusted(4, 19, -10, -13), 1, 1)
            p.restore()

    face = QPainterPath()
    face.addRoundedRect(QRectF(1, 37, 98, 56), 11, 11)
    gradient = QLinearGradient(12, 34, 71, 93)
    for stop, tone, alpha in ((0.0, 145, 140), (0.53, 120, 176), (1.0, 108, 237)):
        glass = base.lighter(tone)
        glass.setAlpha(alpha)
        gradient.setColorAt(stop, glass)
    p.fillPath(face, gradient)
    shine = QRadialGradient(24, 47, 58)
    shine.setColorAt(0, QColor(255, 255, 255, 58))
    shine.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillPath(face, shine)
    p.setPen(QPen(QColor(255, 255, 255, 175), 0.75))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(face)

    if scale >= 0.52:
        mark = look.pixmap(icon, QColor("#f5f3ff"), 25, stroke=2.1)
        p.drawPixmap(QRectF(37.5, 53, 25, 25), mark, QRectF(mark.rect()))
    if stats is not None and scale >= 0.9:
        count, size, complete = stats
        p.setPen(QColor("#ffffff"))
        p.setFont(look.ui(8, look.BOLD))
        p.drawText(QPointF(8, 50), plural(count, "item"))
        p.setFont(look.ui(7.5, look.SEMI))
        p.drawText(QPointF(8, 87), ("" if complete else "≥ ") + fmt_size(size))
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


def play_badge(p: QPainter, rect: QRectF) -> None:
    """Small translucent play-button badge centered on a video thumbnail."""
    side = min(rect.width(), rect.height())
    d = max(12.0, min(36.0, side * 0.42))
    cx, cy = rect.center().x(), rect.center().y()
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(255, 255, 255, 190), max(1.0, d * 0.06)))
    p.setBrush(QColor(18, 20, 24, 155))
    p.drawEllipse(QPointF(cx, cy), d / 2, d / 2)
    tri = QPainterPath()
    r = d * 0.22
    tri.moveTo(cx - r * 0.65, cy - r)
    tri.lineTo(cx + r * 1.15, cy)
    tri.lineTo(cx - r * 0.65, cy + r)
    tri.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 240))
    p.drawPath(tri)
    p.restore()


def video(p: QPainter, rect: QRectF, ext: str = "") -> None:
    """A dark rounded media frame with a play triangle (fallback while loading or when no frame exists)."""
    side = min(rect.width(), rect.height())
    w = min(rect.width(), side * 1.18) if rect.width() > rect.height() * 1.1 else side * 0.92
    h = min(rect.height(), w * 0.78) if rect.width() > rect.height() * 1.1 else side * 0.92
    box = QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h)
    radius = max(3.0, min(10.0, min(w, h) * 0.16))
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(box.topLeft(), box.bottomLeft())
    if look.p.dark:
        grad.setColorAt(0, QColor("#3A3E48"))
        grad.setColorAt(1, QColor("#262930"))
    else:
        grad.setColorAt(0, QColor("#3D424D"))
        grad.setColorAt(1, QColor("#272B33"))
    p.setPen(QPen(QColor(0, 0, 0, 50), 1))
    p.setBrush(grad)
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    play_box = box.adjusted(0, 0, 0, -h * 0.18) if (ext and w > 40) else box
    play_badge(p, play_box)
    if ext and w > 40:
        f = look.ui(max(7, min(12, w * 0.14)), look.SEMI)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 185))
        p.drawText(QRectF(box.left(), box.bottom() - h * 0.28, w, h * 0.24), Qt.AlignmentFlag.AlignCenter, ext.upper()[:5])
    p.restore()


def audio(p: QPainter, rect: QRectF, ext: str = "") -> None:
    """A soft rounded audio card with a crisp waveform glyph (fallback when no embedded cover art exists)."""
    side = min(rect.width(), rect.height()) * 0.92
    box = QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2, side, side)
    radius = max(3.0, min(10.0, side * 0.18))
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(box.topLeft(), box.bottomLeft())
    if look.p.dark:
        grad.setColorAt(0, QColor("#363B47"))
        grad.setColorAt(1, QColor("#282C36"))
        fg = QColor("#DCE2F0")
    else:
        grad.setColorAt(0, QColor("#ECEFF5"))
        grad.setColorAt(1, QColor("#DDE2EC"))
        fg = QColor("#3B4254")
    p.setPen(QPen(look.p.border_strong if not look.p.dark else look.p.border, 1))
    p.setBrush(grad)
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    has_label = bool(ext and side > 40)
    icon_sz = max(12, int(side * (0.44 if has_label else 0.58)))
    pm = look.pixmap("audio-waveform", fg, icon_sz)
    iy = box.center().y() - (side * 0.10 if has_label else 0)
    p.drawPixmap(QRectF(box.center().x() - icon_sz / 2, iy - icon_sz / 2, icon_sz, icon_sz), pm, QRectF(pm.rect()))
    if has_label:
        f = look.ui(max(7, min(12, side * 0.14)), look.SEMI)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        p.setFont(f)
        p.setPen(look.p.muted)
        p.drawText(QRectF(box.left(), box.bottom() - side * 0.28, side, side * 0.24), Qt.AlignmentFlag.AlignCenter, ext.upper()[:5])
    p.restore()


def for_item(p: QPainter, rect: QRectF, category: str, ext: str, color: QColor | None = None) -> None:
    if category == "folder":
        folder(p, rect, color)
    elif category == "archive":
        zipper(p, rect)
    elif category == "video":
        video(p, rect, ext)
    elif category == "audio":
        audio(p, rect, ext)
    else:
        document(p, rect, ext)


def star(p: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pm = look.pixmap("star", color, int(size), fill=True)
    p.drawPixmap(QRectF(center.x() - size / 2, center.y() - size / 2, size, size), pm, QRectF(pm.rect()))
