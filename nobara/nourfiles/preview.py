"""The preview panel: a big picture (photo, PDF page by page, video, text, archive contents) plus the file's details."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from . import fileicons, glyphs, look, ops, plat
from .delegates import _cover
from .items import TEXT_EXTS, Item, fmt_date, fmt_size, plural
from .thumbs import can_picture, pdf_page_image

PAPER = {(841, 1189): "A0", (594, 841): "A1", (420, 594): "A2", (297, 420): "A3", (210, 297): "A4", (148, 210): "A5",
         (216, 279): "Letter", (216, 356): "Legal", (279, 432): "Tabloid"}


def paper_name(w_mm: float, h_mm: float) -> str:
    a, b = sorted((w_mm, h_mm))
    for (x, y), name in PAPER.items():
        if abs(a - x) <= 3 and abs(b - y) <= 3:
            return name + (" landscape" if w_mm > h_mm else "")
    return ""


class _Signals(QObject):
    page = Signal(str, int, int, object)    # path, page index, longest, QImage
    info = Signal(str, list)                # path, rows
    folder = Signal(str, str)               # path, size text


class Stage(QWidget):
    """Paints a picture (or a drawn icon) centred in the rounded grey box.
    For photos (`zoomable`), the mouse over it shows the photo 4× larger, following the mouse:
    the spot under the pointer stays under the pointer, inside the same rounded box."""
    ZOOM = 4.0

    def __init__(self):
        super().__init__()
        self.pixmap: QPixmap | None = None
        self.painter_fn = None
        self.mosaic: list[QPixmap] = []
        self.zoomable = False
        self.hover: QPointF | None = None
        self.zoom = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._zoom_step)
        self.setMouseTracking(True)
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def reset_zoom(self) -> None:
        self._anim.stop()
        self.hover = None
        self.zoom = 1.0

    def _zoom_to(self, target: float) -> None:
        if abs(self.zoom - target) < 1e-3 and self._anim.state() != QVariantAnimation.State.Running:
            return
        self._anim.stop()
        self._anim.setStartValue(self.zoom)
        self._anim.setEndValue(target)
        self._anim.start()

    def _zoom_step(self, value) -> None:
        self.zoom = float(value)
        if self.zoom <= 1.001 and self._anim.endValue() == 1.0:
            self.zoom = 1.0
        self.update()

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self.zoomable and self.pixmap is not None:
            self.hover = ev.position()
            if self.zoom < self.ZOOM and self._anim.endValue() != self.ZOOM:
                self._zoom_to(self.ZOOM)
            self.update()
        super().mouseMoveEvent(ev)

    def enterEvent(self, ev):  # noqa: N802
        if self.zoomable and self.pixmap is not None:
            self.hover = ev.position()
            self._zoom_to(self.ZOOM)
        super().enterEvent(ev)

    def leaveEvent(self, ev):  # noqa: N802
        if self.zoom > 1.0 or self._anim.state() == QVariantAnimation.State.Running:
            self._zoom_to(1.0)
        super().leaveEvent(ev)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        if self.pixmap is not None and not self.pixmap.isNull():
            pm = self.pixmap
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            s = min(box.width() / w, box.height() / h)
            r = QRectF(box.center().x() - w * s / 2, box.center().y() - h * s / 2, w * s, h * s)
            if self.zoom > 1.0 and self.hover is not None:
                clip = QPainterPath()
                clip.addRoundedRect(QRectF(self.rect()), look.p.r(14), look.p.r(14))
                p.setClipPath(clip)
                c = self.hover   # scale around the pointer: that spot stays where it is
                p.translate(c)
                p.scale(self.zoom, self.zoom)
                p.translate(-c)
            p.drawPixmap(r, pm, QRectF(pm.rect()))
            if self.zoom <= 1.0:
                p.setPen(QPen(QColor(0, 0, 0, 30), 1))
                p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        elif self.mosaic:
            gap = 4
            n = len(self.mosaic)
            if n == 1:
                cells = [box]
            elif n == 2:
                half = (box.width() - gap) / 2
                cells = [QRectF(box.left(), box.top(), half, box.height()), QRectF(box.left() + half + gap, box.top(), half, box.height())]
            else:
                hw, hh = (box.width() - gap) / 2, (box.height() - gap) / 2
                cells = [QRectF(box.left(), box.top(), hw, hh), QRectF(box.left() + hw + gap, box.top(), hw, hh),
                         QRectF(box.left(), box.top() + hh + gap, hw, hh), QRectF(box.left() + hw + gap, box.top() + hh + gap, hw, hh)]
                if n == 3:
                    cells = cells[:2] + [QRectF(box.left(), box.top() + hh + gap, box.width(), hh)]
            for pm, cell in zip(self.mosaic, cells):
                _cover(p, pm, cell, look.p.r(8))
        elif self.painter_fn is not None:
            side = min(box.width(), box.height()) * 0.62
            self.painter_fn(p, QRectF(box.center().x() - side / 2, box.center().y() - side / 2, side, side))
        p.end()


class PdfBar(QFrame):
    def __init__(self, step):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 8)
        lay.setSpacing(6)
        self.up = look.plain_button("chevron-up", "Previous page (Page Up)", 15, 26)
        self.down = look.plain_button("chevron-down", "Next page (Page Down)", 15, 26)
        self.label = QLabel("")
        self.label.setFont(look.ui(12, look.MEDIUM))
        self.up.clicked.connect(lambda: step(-1))
        self.down.clicked.connect(lambda: step(1))
        lay.addStretch(1)
        lay.addWidget(self.up)
        lay.addWidget(self.label)
        lay.addWidget(self.down)
        lay.addStretch(1)


class VideoBox(QWidget):
    """A small player for video and sound (Qt Multimedia); falls back to an icon if it can't load."""

    def __init__(self):
        super().__init__()
        self.player = None
        self.audio = None
        self.duration_cb = None
        self.on_prev = None
        self.on_next = None
        self.autoplay_enabled = False
        self._autoplay_once = False
        self._muted = False
        self._dur_ms = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 8)
        lay.setSpacing(6)
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget()
            self.video.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video)
            lay.addWidget(self.video, 1)
            self.player.durationChanged.connect(self._duration)
            self.player.positionChanged.connect(self._position)
            self.player.playbackStateChanged.connect(lambda _s: self._play_icon())
            self.player.mediaStatusChanged.connect(self._media_status)
        except Exception:  # Qt Multimedia missing: show nothing here, the stage icon is used instead
            self.video = QLabel("")
            lay.addWidget(self.video, 1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.prev_btn = look.plain_button("skip-back", "Previous audio / video", 15, 26)
        self.prev_btn.clicked.connect(lambda: self.on_prev and self.on_prev(self.is_playing() or self.autoplay_enabled))
        self.play = look.plain_button("play", "Play / pause", 16, 28)
        self.play.clicked.connect(self.toggle)
        self.next_btn = look.plain_button("skip-forward", "Next audio / video", 15, 26)
        self.next_btn.clicked.connect(lambda: self.on_next and self.on_next(self.is_playing() or self.autoplay_enabled))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(lambda v: self.player and self.player.setPosition(v))
        self.time = QLabel("0:00")
        self.time.setFont(look.ui(11))
        self.autoplay_btn = look.plain_button("repeat", "Auto-play: Off (click to auto-play next)", 15, 26)
        self.autoplay_btn.setCheckable(True)
        self.autoplay_btn.toggled.connect(self._set_autoplay)
        self.mute_btn = look.plain_button("volume-2", "Mute", 15, 26)
        self.mute_btn.setCheckable(True)
        self.mute_btn.toggled.connect(self._set_muted)
        row.addWidget(self.prev_btn)
        row.addWidget(self.play)
        row.addWidget(self.next_btn)
        row.addSpacing(4)
        row.addWidget(self.slider, 1)
        row.addSpacing(4)
        row.addWidget(self.time)
        row.addSpacing(4)
        row.addWidget(self.autoplay_btn)
        row.addWidget(self.mute_btn)
        lay.addLayout(row)
        look.on_theme(self._restyle, self)
        self._restyle()

    @property
    def ok(self) -> bool:
        return self.player is not None

    def is_playing(self) -> bool:
        if not self.player:
            return False
        from PySide6.QtMultimedia import QMediaPlayer
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def arm_autoplay(self) -> None:
        self._autoplay_once = True

    def set_nav(self, has_prev: bool, has_next: bool) -> None:
        self.prev_btn.setEnabled(has_prev)
        self.next_btn.setEnabled(has_next)

    def load(self, path: str) -> None:
        if not self.player:
            return
        want_play = self.autoplay_enabled or self._autoplay_once
        self._autoplay_once = False
        self._dur_ms = 0
        self.slider.setRange(0, 0)
        self.time.setText("0:00")
        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(path))
        if self.audio is not None:
            self.audio.setMuted(self._muted)
        if want_play:
            self.player.play()
        else:
            self.player.pause()  # shows the first picture without playing

    def stop(self) -> None:
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())

    def toggle(self) -> None:
        if not self.player:
            return
        if self.is_playing():
            self.player.pause()
        else:
            self.player.play()

    def _set_autoplay(self, on: bool) -> None:
        self.autoplay_enabled = bool(on)
        self.autoplay_btn.setToolTip("Auto-play: On (plays next automatically)" if on else "Auto-play: Off (click to auto-play next)")
        self._style_toggle(self.autoplay_btn, "repeat", on)

    def _set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        if self.audio is not None:
            self.audio.setMuted(self._muted)
        self.mute_btn.setToolTip("Unmute" if muted else "Mute")
        self._style_toggle(self.mute_btn, "volume-x" if muted else "volume-2", muted)

    def _style_toggle(self, btn: QPushButton, icon_name: str, active: bool) -> None:
        look.themed_icon(btn, icon_name, 15, "accent" if active else "muted")
        if active:
            btn.setStyleSheet(f"QPushButton {{ background: {look.p.hex['accent_soft']}; border-radius: {look.p.r(7)}px; }}")
        else:
            btn.setStyleSheet("")

    def _restyle(self) -> None:
        self.time.setStyleSheet(f"color: {look.p.hex['muted']};")
        self._play_icon()
        self._style_toggle(self.autoplay_btn, "repeat", self.autoplay_enabled)
        self._style_toggle(self.mute_btn, "volume-x" if self._muted else "volume-2", self._muted)

    def _play_icon(self) -> None:
        playing = self.is_playing()
        look.themed_icon(self.play, "pause" if playing else "play", 16, "text" if playing else "muted")
        self.play.setToolTip("Pause" if playing else "Play")

    def _media_status(self, status) -> None:
        from PySide6.QtMultimedia import QMediaPlayer
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self.autoplay_enabled and self.on_next:
            QTimer.singleShot(0, lambda: self.on_next(True))

    def _duration(self, ms: int) -> None:
        self._dur_ms = max(0, ms)
        self.slider.setRange(0, self._dur_ms)
        self._update_time(self.player.position() if self.player else 0)
        if self.duration_cb:
            self.duration_cb(ms)

    def _position(self, ms: int) -> None:
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self._update_time(ms)

    def _update_time(self, ms: int) -> None:
        cur = fmt_duration(max(0, ms))
        self.time.setText(f"{cur} / {fmt_duration(self._dur_ms)}" if self._dur_ms > 0 else cur)


def fmt_duration(ms: int) -> str:
    s = ms // 1000
    h, m, sec = s // 3600, (s // 60) % 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


class PreviewPanel(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.items: list[Item] = []
        self.current: Item | None = None
        self.pdf_page = 0
        self.pdf_pages = 0
        self.pdf_cache: dict[str, int] = {}
        self.expanded = False
        self.sig = _Signals()
        self.sig.page.connect(self._page_ready)
        self.sig.info.connect(self._info_ready)
        self.sig.folder.connect(self._folder_ready)
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.page_pool = ThreadPoolExecutor(max_workers=1)
        self._want_page = None

        self.box = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.box.setContentsMargins(14, 14, 14, 14)
        self.box.setSpacing(14)

        # the grey stage
        self.frame = QFrame()
        self.frame.setObjectName("inset")
        self.frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        fl = QVBoxLayout(self.frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        self.stack = QStackedWidget()
        self.stage = Stage()
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.video = VideoBox()
        self.video.duration_cb = self._duration
        self.video.on_prev = lambda play: self.win.step_media(-1, play)
        self.video.on_next = lambda play: self.win.step_media(1, play)
        self.stack.addWidget(self.stage)
        self.stack.addWidget(self.text)
        self.stack.addWidget(self.video)
        fl.addWidget(self.stack, 1)
        self.pdf_bar = PdfBar(self.pdf_step)
        self.pdf_bar.hide()
        fl.addWidget(self.pdf_bar)
        self.box.addWidget(self.frame, 5)
        self.frame.installEventFilter(self)
        self.stage.installEventFilter(self)
        self.video.video.installEventFilter(self)

        # the details
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.details = QVBoxLayout(inner)
        self.details.setContentsMargins(2, 0, 4, 0)
        self.details.setSpacing(8)
        self.eyebrow = look.SectionLabel("")
        self.title = QLabel("")
        self.title.setFont(look.serif(22))
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.buttons_host = QWidget()
        self.buttons = look.FlowLayout(self.buttons_host, 6)
        self.info_label = look.SectionLabel("Information")
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(0)
        self.grid.setColumnStretch(1, 1)
        self.details.addWidget(self.eyebrow)
        self.details.addWidget(self.title)
        self.details.addWidget(self.buttons_host)
        self.details.addSpacing(8)
        self.details.addWidget(self.info_label)
        self.details.addWidget(self.grid_host)
        self.details.addStretch(1)
        self.scroll.setWidget(inner)
        self.box.addWidget(self.scroll, 6)
        self.rows: dict[str, QLabel] = {}
        look.on_theme(self._restyle)
        self._restyle()
        win.thumbs.ready.connect(self._thumb_ready)

    def _restyle(self):
        self.title.setStyleSheet(f"color: {look.p.hex['text']};")
        self.text.setStyleSheet(f"background: {look.p.hex['surface']}; color: {look.p.hex['text']}; border-radius: {look.p.r(12)}px;"
                                "padding: 8px;")
        self.pdf_bar.label.setStyleSheet(f"color: {look.p.hex['muted']};")

    # ------------------------------------------------------------ showing things

    def show_items(self, items: list[Item], folder: Item | None = None) -> None:
        """One item: its preview and details. Several: a summary. None: the folder itself."""
        self.items = items
        target = items[0] if len(items) == 1 else (folder if not items else None)
        if self.current is not None and target is not None and self.current.path == target.path and self.current.modified == target.modified:
            self._buttons(target)  # same file: keep the PDF page, the playing video
            return
        self.video.stop()
        self.current = target
        self.pdf_bar.hide()
        self.stage.pixmap = None
        self.stage.mosaic = []
        self.stage.painter_fn = None
        self.stage.reset_zoom()
        self.stage.zoomable = False
        self.stack.setCurrentWidget(self.stage)
        self._clear_rows()
        if target is None:
            self._show_many(items)
        else:
            self._show_one(target)
        self.stage.update()

    def refresh(self) -> None:
        cur, self.current = self.current, None
        if cur is not None:
            items = self.items
            folder = cur if not items else None
            self.show_items(items, folder)

    def _show_many(self, items: list[Item]) -> None:
        self.eyebrow.setText("Selection")
        self.title.setText(plural(len(items), "item"))
        pics = [i for i in items if can_picture(i.path)][:4]
        pms = [self.win.thumbs.get(i.path, 300) for i in pics]
        self.stage.mosaic = [pm for pm in pms if pm is not None]
        if not self.stage.mosaic:
            self.stage.painter_fn = lambda p, r: glyphs.document(p, r, str(len(items)))
        files = [i for i in items if not i.is_dir]
        folders = len(items) - len(files)
        self._row("Items", f"{plural(len(files), 'file')}, {plural(folders, 'folder')}")
        self._row("Size", fmt_size(sum(i.size or 0 for i in files)) + (" + folders" if folders else ""))
        kinds = sorted({i.kind for i in items})
        self._row("Kinds", ", ".join(kinds[:6]) + ("…" if len(kinds) > 6 else ""))
        where = {i.parent for i in items}
        self._row("Where", plat.native(next(iter(where))) if len(where) == 1 else plural(len(where), "folder"))
        self._buttons(None)

    def _show_one(self, it: Item) -> None:
        self.eyebrow.setText(it.kind)
        self.title.setText(it.name)
        cat = it.category
        if it.is_dir:
            pics = self.win.thumbs.mosaic(it.path)
            self._folder_art(it, pics)
        elif it.ext == "pdf":
            self.pdf_page = self.pdf_cache.get(it.path, 0)
            self.pdf_pages = 0
            self.pdf_bar.show()
            self.pdf_bar.label.setText("Opening…")
            self._request_page()
        elif cat in ("video", "audio") and self.video.ok:
            self.stack.setCurrentWidget(self.video)
            has_prev, has_next = self.win.media_nav(it.path)
            self.video.set_nav(has_prev, has_next)
            self.video.load(it.path)
        elif can_picture(it.path):
            self._load_picture(it)
        elif it.ext in TEXT_EXTS and (it.size or 0) < 8_000_000:
            self.stack.setCurrentWidget(self.text)
            try:
                with open(it.path, "rb") as fh:
                    raw = fh.read(200_000)
                self.text.setPlainText(raw.decode("utf-8", "replace"))
                mono = it.ext not in ("txt", "md", "rtf")
                f = look.ui(12)
                if mono:
                    f = QFont("monospace")
                    f.setStyleHint(QFont.StyleHint.Monospace)
                    f.setPixelSize(12)
                self.text.setFont(f)
            except OSError as exc:
                self.text.setPlainText(str(exc))
        else:
            self.stage.painter_fn = lambda p, r, it=it: (fileicons.paint(p, r, it)
                                                         or glyphs.for_item(p, r, it.category, it.ext))
        self._details(it)
        self._buttons(it)

    def _folder_art(self, it: Item, pics) -> None:
        pms = [self.win.thumbs.get(x, 400) for x in (pics or [])]
        pms = [x for x in pms if x is not None]
        self.stage.mosaic = pms
        if not pms:
            color = self.win.folder_color(it.path)
            self.stage.painter_fn = lambda p, r: glyphs.folder(p, r, color)

    def _uses_stage_picture(self, it: Item | None) -> bool:
        if it is None or it.is_dir or it.ext == "pdf":
            return False
        if it.category in ("video", "audio") and self.video.ok:
            return False
        return can_picture(it.path)

    def _load_picture(self, it: Item) -> None:
        self.stage.zoomable = it.category == "image"   # photos magnify 4× under the mouse, so load more detail
        need = max(self.stage.width(), self.stage.height(), 300) * 2 * (Stage.ZOOM if self.stage.zoomable else 1)
        pm = self.win.thumbs.get(it.path, need)
        self.stage.pixmap = pm

    def _thumb_ready(self, path: str) -> None:
        cur = self.current
        if cur is None:
            if self.items:
                self._show_many_refresh()
            return
        if cur.is_dir and path == cur.path:
            self._folder_art(cur, self.win.thumbs.mosaics.get(cur.path))
            self.stage.update()
        elif cur.is_dir and path in (self.win.thumbs.mosaics.get(cur.path) or []):
            self._folder_art(cur, self.win.thumbs.mosaics.get(cur.path))
            self.stage.update()
        elif path == cur.path and self._uses_stage_picture(cur):
            self._load_picture(cur)
            self.stage.update()

    def _show_many_refresh(self) -> None:
        pics = [i for i in self.items if can_picture(i.path)][:4]
        pms = [self.win.thumbs.get(i.path, 300) for i in pics]
        pms = [pm for pm in pms if pm is not None]
        if pms:
            self.stage.mosaic = pms
            self.stage.painter_fn = None
            self.stage.update()

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        cur = self.current
        if cur is not None and cur.ext == "pdf":
            QTimer.singleShot(60, self._request_page)
        elif self._uses_stage_picture(cur):
            QTimer.singleShot(60, lambda: (self._load_picture(cur) if self.current is cur else None, self.stage.update()))

    # ------------------------------------------------------------ PDF pages

    def _request_page(self) -> None:
        cur = self.current
        if cur is None or cur.ext != "pdf":
            return
        longest = int(max(self.stage.width(), self.stage.height(), 300) * 2)
        key = (cur.path, self.pdf_page, longest)
        self._want_page = key
        sig = self.sig

        def work(path=cur.path, index=self.pdf_page, longest=longest):
            count = 0
            try:
                import pymupdf
                with pymupdf.open(path) as doc:
                    count = doc.page_count
            except Exception:
                pass
            img = pdf_page_image(path, index, longest) if count else None
            sig.page.emit(path, index, count, img)
        self.page_pool.submit(work)

    def _page_ready(self, path: str, index: int, count: int, img) -> None:
        cur = self.current
        if cur is None or cur.path != path or index != self.pdf_page:
            return
        self.pdf_pages = count
        if img is None:
            self.pdf_bar.label.setText("Can't show this PDF" if count == 0 else f"Page {index + 1} of {count}")
            self.stage.painter_fn = lambda p, r: glyphs.document(p, r, "PDF")
        else:
            self.stage.pixmap = QPixmap.fromImage(img)
            self.pdf_bar.label.setText(f"Page {index + 1} of {count}")
        self.pdf_bar.up.setEnabled(index > 0)
        self.pdf_bar.down.setEnabled(index < count - 1)
        self.stage.update()

    def pdf_step(self, delta: int) -> bool:
        cur = self.current
        if cur is None or cur.ext != "pdf" or self.pdf_pages == 0:
            return False
        new = max(0, min(self.pdf_pages - 1, self.pdf_page + delta))
        if new != self.pdf_page:
            self.pdf_page = new
            self.pdf_cache[cur.path] = new
            self.pdf_bar.label.setText(f"Page {new + 1} of {self.pdf_pages}")
            self._request_page()
        return True

    def eventFilter(self, obj, ev):  # noqa: N802
        if ev.type() == ev.Type.Wheel and self.current is not None and self.current.ext == "pdf" and self.pdf_pages:
            dy = ev.angleDelta().y()
            if abs(dy) >= 60:
                self.pdf_step(-1 if dy > 0 else 1)
            return True
        if ev.type() == ev.Type.MouseButtonDblClick and obj is self.stage:
            self.win.toggle_expanded()
            return True
        if ev.type() == ev.Type.ContextMenu and obj in (self.stage, self.frame, self.video.video):
            self.win.preview_menu(self.current, ev.globalPos())
            return True
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------ details

    def _clear_rows(self) -> None:
        look.clear_layout(self.grid)
        self.rows = {}

    def _row(self, title: str, value: str) -> None:
        if title in self.rows:
            self.rows[title].setText(value)
            return
        r = self.grid.rowCount()
        t = QLabel(title)
        t.setFont(look.ui(12))
        t.setStyleSheet(f"color: {look.p.hex['muted']}; padding: 6px 0; border-bottom: 1px solid {look.p.hex['inset']};")
        t.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v = QLabel(value)
        v.setFont(look.ui(12))
        v.setWordWrap(True)
        v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.setStyleSheet(f"color: {look.p.hex['text']}; padding: 6px 0; border-bottom: 1px solid {look.p.hex['inset']};")
        self.grid.addWidget(t, r, 0)
        self.grid.addWidget(v, r, 1)
        self.rows[title] = v

    def _details(self, it: Item) -> None:
        self._row("Kind", it.kind)
        if it.is_dir:
            try:
                names = [n for n in os.listdir(it.path) if not n.startswith(".")]
                dirs = sum(1 for n in names if os.path.isdir(os.path.join(it.path, n)))
                self._row("Items", f"{plural(len(names), 'item')} ({plural(dirs, 'folder')}, {plural(len(names) - dirs, 'file')})")
            except OSError:
                self._row("Items", "Can't open this folder")
            self._row("Size", "Counting…")
            sig = self.sig

            def count(path=it.path):
                total, files, complete = ops.folder_size(path)
                text = f"{fmt_size(total)}  ·  {plural(files, 'file')} in all" + ("" if complete else " (still more)")
                sig.folder.emit(path, text)
            self.pool.submit(count)
        else:
            self._row("Size", f"{fmt_size(it.size)}  ({it.size:,} bytes)" if it.size is not None and it.size >= 1000 else fmt_size(it.size))
        if it.category == "image":
            reader = QImageReader(it.path)
            reader.setAutoTransform(True)
            s = reader.size()
            if s.isValid():
                mp = s.width() * s.height() / 1e6
                self._row("Dimensions", f"{s.width()} × {s.height()} px  ·  {mp:.1f} MP")
        if it.ext == "pdf" or it.category == "archive":
            self._row("Pages" if it.ext == "pdf" else "Contents", "Reading…")
            sig = self.sig
            path = it.path

            def read(path=path, is_pdf=it.ext == "pdf"):
                rows = []
                if is_pdf:
                    try:
                        import pymupdf
                        with pymupdf.open(path) as doc:
                            rows.append(("Pages", str(doc.page_count)))
                            if doc.page_count:
                                r = doc.load_page(0).rect
                                w_mm, h_mm = r.width / 72 * 25.4, r.height / 72 * 25.4
                                name = paper_name(w_mm, h_mm)
                                rows.append(("Paper", f"{w_mm:.0f} × {h_mm:.0f} mm" + (f"  ·  {name}" if name else "")))
                            meta = doc.metadata or {}
                            if meta.get("title"):
                                rows.append(("Title", meta["title"]))
                            if meta.get("author"):
                                rows.append(("Author", meta["author"]))
                    except Exception:
                        rows.append(("Pages", "Can't read this PDF"))
                else:
                    info = ops.archive_contents(path, 12)
                    if "error" in info:
                        rows.append(("Contents", info["error"]))
                    else:
                        rows.append(("Contents", f"{plural(info['files'], 'file')}  ·  {fmt_size(info['size'])} unpacked"))
                        rows.append(("Unzips to", f"Folder “{info['folder']}” here"))
                        rows.append(("Inside", "\n".join(n.split('/')[-1] for n in info["names"][:12])
                                     + ("\n…" if info["files"] > 12 else "")))
                sig.info.emit(path, rows)
            self.pool.submit(read)
            if it.category == "archive":
                self.stage.painter_fn = lambda p, r: glyphs.zipper(p, r)
        if it.created:
            self._row("Created", fmt_date(it.created, True))
        self._row("Modified", fmt_date(it.modified, True))
        self._row("Where", plat.native(it.parent))

    def _info_ready(self, path: str, rows: list) -> None:
        if self.current is None or self.current.path != path:
            return
        for title, value in rows:
            self._row(title, value)
        self._move_row_last("Created")
        self._move_row_last("Modified")
        self._move_row_last("Where")

    def _move_row_last(self, title: str) -> None:
        if title not in self.rows:
            return
        value = self.rows[title].text()
        idx = self.grid.indexOf(self.rows[title])
        row, _, _, _ = self.grid.getItemPosition(idx)
        for c in (0, 1):
            item = self.grid.itemAtPosition(row, c)
            if item and item.widget():
                w = item.widget()
                self.grid.removeWidget(w)
                w.deleteLater()
        del self.rows[title]
        self._row(title, value)

    def _folder_ready(self, path: str, text: str) -> None:
        if self.current is not None and self.current.path == path:
            self._row("Size", text)

    def _duration(self, ms: int) -> None:
        if self.current is not None and ms > 0:
            self._row("Duration", fmt_duration(ms))

    # ------------------------------------------------------------ buttons

    def _buttons(self, it: Item | None) -> None:
        self.buttons.clear()
        w = self.win
        items = self.items or ([it] if it else [])
        paths = [i.path for i in items]

        def add(text, icon_name, fn, tip=""):
            b = look.quiet(text, icon_name, tip)
            b.clicked.connect(fn)
            self.buttons.addWidget(b)
            b.show()
            return b

        if it is not None and it.category == "archive" and ops.can_unzip(it.path):
            b = look.card_button("Unzip here", "package-open")
            b.clicked.connect(lambda: w.unzip([it.path]))
            self.buttons.addWidget(b)
            b.show()
        if it is not None and it.is_dir and it in self.items:
            add("Open", "folder-open", lambda: w.open_paths([it.path]))
            add("Open in New Tab", "plus", lambda: w.new_tab(it.path))
        elif it is not None and not it.is_dir:
            add("Open", "external-link", lambda: w.open_paths([it.path]))
            add("Open With…", "layout-grid", lambda: w.show_open_with([it.path]))
        elif items:
            add("Open", "external-link", lambda: w.open_paths(paths))
        add("Smaller" if self.expanded else "Enlarge", "minimize-2" if self.expanded else "maximize-2", w.toggle_expanded,
            "Space bar")
        if items or it is not None:
            target = paths or [it.path]
            if all(w.is_favorite(x) for x in target):
                add("Remove from Favorites", "star", lambda: w.remove_favorites(target))
            else:
                add("Add to Favorites", "star", lambda: w.add_favorites(target))
            add("Show in Folder", "folder-search", lambda: w.reveal(target), f"Show it in {plat.FILE_MANAGER}")
        self.buttons_host.updateGeometry()

    def set_expanded(self, expanded: bool) -> None:
        self.expanded = expanded
        self.box.setDirection(QBoxLayout.Direction.LeftToRight if expanded else QBoxLayout.Direction.TopToBottom)
        self.box.setStretch(0, 3 if expanded else 5)
        self.box.setStretch(1, 1 if expanded else 6)
        self.scroll.setMaximumWidth(400 if expanded else 16777215)
        self.scroll.setMinimumWidth(320 if expanded else 0)
        self._buttons(self.current)
        QTimer.singleShot(50, self.resizeEvent_refresh)

    def resizeEvent_refresh(self) -> None:  # noqa: N802
        cur = self.current
        if cur is not None and cur.ext == "pdf":
            self._request_page()
        elif self._uses_stage_picture(cur):
            self._load_picture(cur)
            self.stage.update()

    def sizeHint(self):  # noqa: N802
        return QSize(380, 600)


__all__ = ["PreviewPanel", "QPushButton"]
