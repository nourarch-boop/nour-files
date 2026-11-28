"""Pictures of files, made in the background: photos (QImageReader) and PDF first pages (PyMuPDF)."""
from __future__ import annotations

import os
from collections import OrderedDict

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap

from .items import IMAGE_EXTS, ext_of

READABLE = None


def qt_readable() -> set[str]:
    global READABLE
    if READABLE is None:
        READABLE = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
        if "jpeg" in READABLE:
            READABLE |= {"jpg", "jfif"}
        if "tiff" in READABLE:
            READABLE.add("tif")
    return READABLE


def can_picture(path: str) -> bool:
    ext = ext_of(os.path.basename(path))
    return ext == "pdf" or (ext in IMAGE_EXTS and ext in qt_readable())


def load_image(path: str, longest: int) -> QImage | None:
    """A picture of the file, longest side about `longest` px (photo, or first page of a PDF)."""
    ext = ext_of(os.path.basename(path))
    if ext == "pdf":
        return pdf_page_image(path, 0, longest)
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and longest > 0 and max(size.width(), size.height()) > longest:
        scaled = size.scaled(QSize(longest, longest), Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(scaled)
    img = reader.read()
    return None if img.isNull() else img


def pdf_page_image(path: str, index: int, longest: int) -> QImage | None:
    try:
        import pymupdf
    except ImportError:
        return None
    try:
        with pymupdf.open(path) as doc:
            if doc.page_count == 0:
                return None
            page = doc.load_page(max(0, min(index, doc.page_count - 1)))
            rect = page.rect
            zoom = longest / max(rect.width, rect.height, 1)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
            return img.copy()
    except Exception:  # damaged or locked PDF
        return None


def recent_pictures(folder: str, limit: int = 4) -> list[str]:
    """The newest pictures inside a folder (for favorite cards)."""
    found = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name.startswith(".") or not e.is_file():
                    continue
                ext = ext_of(e.name)
                if ext in IMAGE_EXTS and ext in qt_readable():
                    try:
                        found.append((e.stat().st_mtime, e.path))
                    except OSError:
                        pass
    except OSError:
        return []
    found.sort(reverse=True)
    return [p for _, p in found[:limit]]


class _Emitter(QObject):
    done = Signal(str, int, QImage)
    mosaic = Signal(str, list)


class _Job(QRunnable):
    def __init__(self, emitter: _Emitter, path: str, bucket: int, kind: str = "thumb"):
        super().__init__()
        self.emitter, self.path, self.bucket, self.kind = emitter, path, bucket, kind

    def run(self):
        if self.kind == "mosaic":
            self.emitter.mosaic.emit(self.path, recent_pictures(self.path))
            return
        img = load_image(self.path, self.bucket)
        self.emitter.done.emit(self.path, self.bucket, img if img is not None else QImage())


class Thumbs(QObject):
    """Cache of thumbnails. `get` returns a pixmap at once if known; otherwise asks for it and emits `ready`."""
    ready = Signal(str)

    def __init__(self, limit: int = 700):
        super().__init__()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, min(4, (os.cpu_count() or 4) // 2)))
        self.cache: OrderedDict[tuple, QPixmap | None] = OrderedDict()
        self.pending: set[tuple] = set()
        self.mosaics: dict[str, list[str]] = {}
        self.mosaic_pending: set[str] = set()
        self.limit = limit
        self.budget = 600_000_000   # bytes of pictures kept in memory (big preview pictures count for more)
        self.bytes = 0
        self.emitter = _Emitter()
        self.emitter.done.connect(self._done)
        self.emitter.mosaic.connect(self._mosaic_done)

    @staticmethod
    def bucket(size: float) -> int:
        for b in (96, 192, 384, 768, 1536, 3072):
            if size <= b:
                return b
        return 4096

    def _key(self, path: str, bucket: int) -> tuple:
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            mtime = 0
        return (path, bucket, mtime)

    def get(self, path: str, size: float) -> QPixmap | None:
        if not can_picture(path):
            return None
        b = self.bucket(size)
        key = self._key(path, b)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        # a smaller one already known is better than nothing while the right one loads
        fallback = None
        for smaller in (96, 192, 384, 768, 1536, 3072):
            if smaller >= b:
                break
            k2 = self._key(path, smaller)
            if self.cache.get(k2) is not None:
                fallback = self.cache[k2]
        if key not in self.pending:
            self.pending.add(key)
            self.pool.start(_Job(self.emitter, path, b))
        return fallback

    def known_none(self, path: str, size: float) -> bool:
        key = self._key(path, self.bucket(size))
        return key in self.cache and self.cache[key] is None

    def _done(self, path: str, bucket: int, img: QImage):
        key = self._key(path, bucket)
        self.pending.discard(key)
        self.pending = {k for k in self.pending if not (k[0] == path and k[1] == bucket)}
        pm = None if img.isNull() else QPixmap.fromImage(img)
        old = self.cache.pop(key, None)
        if old is not None:
            self.bytes -= old.width() * old.height() * 4
        self.cache[key] = pm
        if pm is not None:
            self.bytes += pm.width() * pm.height() * 4
        while len(self.cache) > 1 and (len(self.cache) > self.limit or self.bytes > self.budget):
            _, gone = self.cache.popitem(last=False)
            if gone is not None:
                self.bytes -= gone.width() * gone.height() * 4
        self.ready.emit(path)

    def mosaic(self, folder: str) -> list[str] | None:
        if folder in self.mosaics:
            return self.mosaics[folder]
        if folder not in self.mosaic_pending:
            self.mosaic_pending.add(folder)
            self.pool.start(_Job(self.emitter, folder, 0, "mosaic"))
        return None

    def _mosaic_done(self, folder: str, paths: list):
        self.mosaic_pending.discard(folder)
        self.mosaics[folder] = paths
        self.ready.emit(folder)

    def forget_mosaics(self) -> None:
        self.mosaics.clear()


thumbs: Thumbs | None = None


def shared() -> Thumbs:
    global thumbs
    if thumbs is None:
        thumbs = Thumbs()
    return thumbs
