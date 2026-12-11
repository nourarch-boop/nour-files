"""The system's own picture for a file: a program's logo (.exe, shortcuts, .ico…) and, for every other kind, the icon
File Explorer shows for it (on Nobara: the icon of the desktop theme for its type). Files with a thumbnail (photos,
PDFs, videos) keep their thumbnail; this is for all the others. When the system has only its blank "unknown file"
page (a kind no app is set for, like .json), Nour's own page with the kind written on it is drawn instead
(paint() returns False), so every format still shows what it is."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QFileInfo, QRect, QRectF, QSize
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QFileIconProvider

from . import plat

# kinds whose files each carry their own picture; any other kind has one icon for all its files
OWN_ICON = {"exe", "lnk", "ico", "cur", "ani", "scr", "url", "msc", "cpl", "appref-ms"}
SIZES = (16, 32, 48, 256)    # what Windows keeps for file icons (256 = the big "jumbo" one)
MAX_ZOOM = 2.0               # a small icon is shown at most twice its size, so it stays sharp

_provider: QFileIconProvider | None = None
_cache: dict[tuple, QPixmap | None] = {}
_blank: dict[int, bytes | None] = {}     # the system's "unknown file" page, per size


def get(item, px: float) -> QPixmap | None:
    """The icon for this file, about px device pixels big, or None."""
    want = next((s for s in SIZES if s >= px), SIZES[-1])
    own = item.ext in OWN_ICON
    key = ("file", item.path, item.modified, want) if own else ("kind", item.ext, want)
    if key not in _cache:
        if len(_cache) > 3000:
            _cache.clear()
        pm = _load(item.path, want)
        if pm is not None and _signature(pm) == _blank_page(want):
            pm = None
        _cache[key] = pm
    return _cache[key]


def _signature(pm: QPixmap) -> bytes:
    img = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    return bytes([img.width() & 255, img.height() & 255]) + bytes(img.constBits())


def _blank_page(want: int) -> bytes | None:
    """What the system shows for a kind nobody knows (asked once with a made-up kind)."""
    if want not in _blank:
        _blank[want] = None
        try:
            fd, probe = tempfile.mkstemp(prefix="nour-files-", suffix=".nourunknownkind")
            os.close(fd)
            try:
                pm = _load(probe, want)
                _blank[want] = _signature(pm) if pm is not None else None
            finally:
                os.remove(probe)
        except OSError:
            pass
    return _blank[want]


def paint(p: QPainter, box: QRectF, item) -> bool:
    """Draw the icon centred in box. False when there is none (then draw the glyph)."""
    if item.is_dir:
        return False
    dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
    side = min(box.width(), box.height())
    if side < 4:
        return False
    pm = get(item, side * dpr)
    if pm is None:
        return False
    s = min(side, pm.width() / dpr * MAX_ZOOM)
    target = QRectF(box.center().x() - s / 2, box.center().y() - s / 2, s, s)
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(target, pm, QRectF(pm.rect()))
    p.restore()
    return True


def forget() -> None:
    _cache.clear()
    _blank.clear()


def _load(path: str, want: int) -> QPixmap | None:
    global _provider
    try:
        if _provider is None:
            _provider = QFileIconProvider()
        icon = _provider.icon(QFileInfo(plat.native(path)))
        if icon.isNull():
            return None
        pm = icon.pixmap(QSize(want, want), 1.0)
    except Exception:    # an icon is never worth a crash
        return None
    if pm.isNull() or pm.width() < 8:
        return None
    pm.setDevicePixelRatio(1.0)
    return _trim(pm)


def _trim(pm: QPixmap) -> QPixmap:
    """Windows answers a request for the big icon with the small one in the top-left corner of an empty square when
    the file has no big picture: keep just that corner, so it is centred and not tiny."""
    w = pm.width()
    if w < 128 or pm.height() != w:
        return pm
    img = pm.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    if img.bytesPerLine() != w * 4:
        return pm
    alpha = bytes(img.constBits())[3::4]     # one byte per pixel, row after row

    def empty_outside(s: int) -> bool:
        if alpha[s * w:].strip(b"\x00"):
            return False
        return not b"".join(alpha[y * w + s:(y + 1) * w] for y in range(s)).strip(b"\x00")

    if not empty_outside(w // 2):
        return pm
    for s in (16, 24, 32, 48, 64, 96):
        if empty_outside(s):
            return pm.copy(QRect(0, 0, s, s))
    return pm
