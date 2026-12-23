"""Pictures of files, made in the background: photos (QImageReader), PDF first pages (PyMuPDF), video frames and audio cover art (ffmpeg)."""
from __future__ import annotations

import heapq
import os
import shutil
import subprocess
import time
from collections import OrderedDict

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap

from . import ops, plat
from .items import AUDIO_EXTS, IMAGE_EXTS, VIDEO_EXTS, ext_of

READABLE = None
_FFMPEG: str | None | bool = False


def _ffmpeg() -> str | None:
    global _FFMPEG
    if _FFMPEG is False:
        _FFMPEG = shutil.which("ffmpeg")
        if not _FFMPEG:
            try:   # the Windows Setup brings its own ffmpeg (imageio-ffmpeg)
                import imageio_ffmpeg
                _FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                _FFMPEG = None
    return _FFMPEG or None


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
    if ext == "pdf" or (ext in IMAGE_EXTS and ext in qt_readable()):
        return True
    if ext in VIDEO_EXTS or ext in AUDIO_EXTS:
        return _ffmpeg() is not None
    return False


def _ffmpeg_frame(path: str, longest: int, seek: str | None) -> QImage | None:
    ff = _ffmpeg()
    if not ff:
        return None
    cmd = [ff, "-nostdin", "-loglevel", "error"]
    if seek is not None:
        cmd += ["-ss", seek]
    cmd += ["-i", path, "-an", "-sn", "-dn", "-frames:v", "1"]
    if longest > 0:
        cmd += ["-vf", f"scale='if(gt(iw,ih),min(iw,{longest}),-1)':'if(gt(iw,ih),-1,min(ih,{longest}))'"]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "pipe:1"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8,
                             **plat.quiet())
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout:
        return None
    img = QImage.fromData(res.stdout, "PNG")
    return None if img.isNull() else img


def video_frame_image(path: str, longest: int) -> QImage | None:
    """Extract a representative video frame using ffmpeg (fast keyframe seek, falls back to start)."""
    img = _ffmpeg_frame(path, longest, seek="2")
    if img is not None:
        return img
    return _ffmpeg_frame(path, longest, seek=None)


def audio_cover_image(path: str, longest: int) -> QImage | None:
    """Extract embedded album art from an audio file using ffmpeg, if present."""
    return _ffmpeg_frame(path, longest, seek=None)


def load_image(path: str, longest: int) -> QImage | None:
    """A picture of the file, longest side about `longest` px (photo, PDF page, video frame, or audio cover art)."""
    ext = ext_of(os.path.basename(path))
    if ext == "pdf":
        return pdf_page_image(path, 0, longest)
    if ext in VIDEO_EXTS:
        return video_frame_image(path, longest)
    if ext in AUDIO_EXTS:
        return audio_cover_image(path, longest)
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


def recent_folder_files(folder: str, limit: int = 3) -> list[str]:
    """Pick nearby files, preferring recognizable photo and PDF thumbnails."""
    recent = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if plat.hidden(entry.name, info):
                    continue
                ext = ext_of(entry.name)
                previewable = ext == "pdf" or (ext in IMAGE_EXTS and ext in qt_readable())
                candidate = (previewable, info.st_mtime, plat.norm(entry.path))
                if len(recent) < limit:
                    heapq.heappush(recent, candidate)
                else:
                    heapq.heappushpop(recent, candidate)
    except OSError:
        return []
    return [path for _, _, path in sorted(recent, reverse=True)]


class _Emitter(QObject):
    done = Signal(str, int, QImage)
    mosaic = Signal(str, list)
    folder = Signal(str, object, object)


class _Job(QRunnable):
    def __init__(self, emitter: _Emitter, path: str, bucket: int, kind: str = "thumb"):
        super().__init__()
        self.emitter, self.path, self.bucket, self.kind = emitter, path, bucket, kind

    def run(self):
        if self.kind == "mosaic":
            self.emitter.mosaic.emit(self.path, recent_folder_files(self.path))
            return
        img = load_image(self.path, self.bucket)
        self.emitter.done.emit(self.path, self.bucket, img if img is not None else QImage())


class _FolderJob(QRunnable):
    def __init__(self, emitter: _Emitter, path: str, modified: float | None):
        super().__init__()
        self.emitter = emitter
        self.path = path
        self.modified = modified

    def run(self):
        try:
            with os.scandir(self.path) as entries:
                count = sum(1 for entry in entries if not entry.name.startswith("."))
            size, _, complete = ops.folder_size(self.path, limit_seconds=0.5)
            stats = (count, size, complete)
        except OSError:
            stats = None
        self.emitter.folder.emit(self.path, self.modified, stats)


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
        self.folder_pool = QThreadPool()
        self.folder_pool.setMaxThreadCount(2)
        self.folders: OrderedDict[str, tuple] = OrderedDict()
        self.folder_pending: set[str] = set()
        self.limit = limit
        self.budget = 600_000_000   # bytes of pictures kept in memory (big preview pictures count for more)
        self.bytes = 0
        self.emitter = _Emitter()
        self.emitter.done.connect(self._done)
        self.emitter.mosaic.connect(self._mosaic_done)
        self.emitter.folder.connect(self._folder_done)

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
        if folder not in self.mosaic_pending and len(self.mosaic_pending) < 24:
            self.mosaic_pending.add(folder)
            self.pool.start(_Job(self.emitter, folder, 0, "mosaic"))
        return None

    def folder_pictures(self, folder: str, size: int = 96) -> tuple[QPixmap | None, ...]:
        return tuple(self.get(path, size) for path in (self.mosaic(folder) or ()))

    def _mosaic_done(self, folder: str, paths: list):
        self.mosaic_pending.discard(folder)
        self.mosaics[folder] = paths
        self.ready.emit(folder)

    def folder_stats(self, path: str, modified: float | None) -> tuple[int, int, bool] | None:
        previous = self.folders.get(path)
        if previous is not None:
            self.folders.move_to_end(path)
            old_modified, refreshed, stats = previous
            if old_modified == modified and time.monotonic() - refreshed < 60:
                return stats
        if path not in self.folder_pending and len(self.folder_pending) < 24:
            self.folder_pending.add(path)
            self.folder_pool.start(_FolderJob(self.emitter, path, modified))
        return None

    def _folder_done(self, path: str, modified: float | None, stats) -> None:
        self.folder_pending.discard(path)
        self.folders[path] = (modified, time.monotonic(), stats)
        self.folders.move_to_end(path)
        while len(self.folders) > 700:
            self.folders.popitem(last=False)
        self.ready.emit(path)

    def forget_mosaics(self) -> None:
        self.mosaics.clear()


thumbs: Thumbs | None = None


def shared() -> Thumbs:
    global thumbs
    if thumbs is None:
        thumbs = Thumbs()
    return thumbs
