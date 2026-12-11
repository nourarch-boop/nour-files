"""Nour dialogs: white card, spaced-capital eyebrow, Georgia headline, quiet Cancel + one card button."""
from __future__ import annotations

import colorsys
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QLinearGradient, QPainter, QPen
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from . import VERSION, apps, look, ops, plat

PALETTES = [
    ("Architectural", ["#E11D48", "#EA580C", "#D97706", "#CA8A04", "#16A34A", "#0D9488", "#0284C7", "#2563EB",
                       "#4F46E5", "#7C3AED", "#9F1239", "#78350F", "#1E293B", "#475569", "#94A3B8", "#FFFFFF"]),
    ("Copic Render", ["#F4E1D2", "#E6BE9A", "#C88A65", "#9E5A3C", "#D9E6D5", "#95B89C", "#4E7D63", "#2A4B3C",
                      "#D4E5F2", "#8BB8D9", "#427AA1", "#1E3F5A", "#E5E7EB", "#9CA3AF", "#4B5563", "#111827"]),
    ("Modern Vivid", ["#FF2E63", "#FF5722", "#FF9F1C", "#FFBF00", "#A3E635", "#10B981", "#06B6D4", "#3B82F6",
                      "#6366F1", "#8B5CF6", "#D946EF", "#EC4899", "#F43F5E", "#14B8A6", "#FACC15", "#18181B"]),
    ("Earth · Studio", ["#333D36", "#567866", "#A1AF85", "#CBB57B", "#D49C89", "#819AA7", "#A297B2", "#C1857E",
                        "#F0E8D5", "#D6AD56", "#B45D48", "#794D67", "#355E72", "#417B70", "#858344", "#FFFFFF"]),
    ("Ink · Mono", ["#000000", "#14171A", "#24292E", "#374151", "#4B5563", "#6B7280", "#9CA3AF", "#D1D5DB",
                    "#E5E7EB", "#F3F4F6", "#FFFFFF", "#2C2523", "#4A3F3B", "#7D6E68", "#B8ABA3", "#EFECE6"]),
]


class NourDialog(QDialog):
    def __init__(self, parent, eyebrow: str, headline: str, ok_text: str = "OK", ok_icon: str = "check",
                 cancel: bool = True, width: int = 460):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        self.card = QFrame()
        self.card.setObjectName("panel")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 60))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        self.eyebrow = look.SectionLabel(eyebrow)
        self.headline = QLabel(headline)
        self.headline.setFont(look.serif(24))
        self.headline.setWordWrap(True)
        lay.addWidget(self.eyebrow)
        lay.addWidget(self.headline)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        lay.addLayout(self.body)
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.extra = QHBoxLayout()
        row.addLayout(self.extra)
        row.addStretch(1)
        if cancel:
            self.cancel_btn = look.quiet("Cancel")
            self.cancel_btn.clicked.connect(self.reject)
            row.addWidget(self.cancel_btn)
        self.ok_btn = look.card_button(ok_text, ok_icon)
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self.accept)
        row.addWidget(self.ok_btn)
        lay.addLayout(row)
        self.setFixedWidth(width + 48)
        self._drag = None

    # move the card by dragging its empty part
    def mousePressEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self._drag = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self._drag is not None and ev.buttons() & Qt.MouseButton.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):  # noqa: N802
        self._drag = None

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        par = self.parentWidget()
        if par is not None:
            g = par.window().frameGeometry()
            self.adjustSize()
            self.move(g.center().x() - self.width() // 2, g.top() + max(60, (g.height() - self.height()) // 3))


class TextDialog(NourDialog):
    """New Folder…, Rename…, One PDF name."""

    def __init__(self, parent, eyebrow: str, headline: str, text: str, ok_text: str, ok_icon: str = "check",
                 note: str = "", select_stem: bool = True):
        super().__init__(parent, eyebrow, headline, ok_text, ok_icon)
        self.field = QLineEdit(text)
        self.field.setFont(look.ui(14))
        self.field.setMinimumHeight(34)
        self.body.addWidget(self.field)
        if note:
            self.body.addWidget(look.MutedLabel(note))
        stem = os.path.splitext(text)[0] if select_stem and "." in text[1:] else text
        self.field.setSelection(0, len(stem))
        self.field.textChanged.connect(lambda t: self.ok_btn.setEnabled(bool(t.strip())))
        self.field.setFocus()

    def value(self) -> str:
        return self.field.text().strip()


class MessageDialog(NourDialog):
    def __init__(self, parent, eyebrow: str, headline: str, text: str, ok_text: str = "OK", ok_icon: str = "check",
                 cancel: bool = False):
        super().__init__(parent, eyebrow, headline, ok_text, ok_icon, cancel=cancel)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setFont(look.ui(13))
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setOpenExternalLinks(False)
        self.body.addWidget(label)


def about(parent) -> None:
    d = MessageDialog(parent, "About", f"Nour Files V{VERSION}",
                      "Your folders, favorites and previews in the Nour look.<br><br>"
                      f"{plat.EDITION} · made by Richmind with Claude.<br>"
                      f"Settings and favorites are kept in {plat.config_label()}.")
    d.exec()


class WelcomeDialog(NourDialog):
    def __init__(self, parent):
        super().__init__(parent, "Welcome", "Nour Files on Nobara", "Start", "chevron-right", cancel=False, width=500)
        for text in ("★ Favorites: your important folders as cards or a list. Add one with the card button, "
                     "a right-click, or by dropping a folder on the left side.",
                     "Browse: every folder, with a big preview and the details on the right. "
                     "Double-click the window's title bar to fill the screen.",
                     "Drag files onto a folder to move them in (Ctrl copies). Cut and Paste move files, like Windows.",
                     "Search: this folder, all its subfolders, all favorites, or the whole PC."):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setFont(look.ui(13))
            self.body.addWidget(label)


# ---------------------------------------------------------------- Rename in a series

class SeriesDialog(NourDialog):
    """One name for all the selected items, numbered in the order of the list, with a live preview."""

    def __init__(self, parent, paths: list[str]):
        super().__init__(parent, "Rename in a series", "", f"Rename {len(paths)}", "pencil", width=500)
        self.paths = paths
        intro = look.MutedLabel(f"{len(paths)} items, numbered in the order of the list. "
                                "Each keeps its own type (.jpg, .pdf…).", 12)
        intro.setWordWrap(True)
        self.body.addWidget(intro)
        self.body.addWidget(look.SectionLabel("Name"))
        self.field = QLineEdit(ops.suggested_series_name(paths))
        self.field.setFont(look.ui(14))
        self.field.setMinimumHeight(34)
        self.field.selectAll()
        self.body.addWidget(self.field)
        row = QHBoxLayout()
        row.setSpacing(8)
        start_label = QLabel("Start at")
        start_label.setFont(look.ui(13))
        self.start = QLineEdit("1")
        self.start.setValidator(QIntValidator(0, 999999, self))
        self.start.setFixedWidth(64)
        self.start.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pad = QCheckBox()
        self.pad.setFont(look.ui(13))
        row.addWidget(start_label)
        row.addWidget(self.start)
        row.addSpacing(14)
        row.addWidget(self.pad)
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addWidget(look.SectionLabel("Preview"))
        self.preview = QFrame()
        self.preview.setObjectName("inset")
        self.preview.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.rows = QGridLayout(self.preview)
        self.rows.setContentsMargins(12, 10, 12, 10)
        self.rows.setHorizontalSpacing(10)
        self.rows.setVerticalSpacing(4)
        self.body.addWidget(self.preview)
        self.note = look.MutedLabel("", 12)
        self.note.setWordWrap(True)
        self.body.addWidget(self.note)
        for w in (self.field, self.start):
            w.textChanged.connect(self.refresh)
        self.pad.toggled.connect(self.refresh)
        self.refresh()
        self.field.setFocus()

    def values(self) -> tuple[str, int, bool]:
        try:
            start = int(self.start.text() or "1")
        except ValueError:
            start = 1
        return self.field.text().strip(), start, self.pad.isChecked() and not self.pad.isHidden()

    def plan(self) -> list[tuple[str, str]]:
        name, start, pad = self.values()
        return ops.series_plan(self.paths, name, start, pad)

    def refresh(self) -> None:
        name, start, pad = self.values()
        last = start + len(self.paths) - 1
        self.headline.setText(f"One name, numbered {start} to {last}.")
        digits = len(str(last))
        self.pad.setVisible(last >= 10)
        self.pad.setText(f"Leading zeros ({'1'.zfill(digits)}, {'2'.zfill(digits)} … {last})")
        plan = self.plan()
        look.clear_layout(self.rows)
        shown = plan if len(plan) <= 6 else plan[:4] + [None] + plan[-1:]
        fm_old = QLabel().fontMetrics()
        for r, pair in enumerate(shown):
            if pair is None:
                dots = QLabel("…")
                dots.setStyleSheet(f"color: {look.p.hex['muted']};")
                self.rows.addWidget(dots, r, 0)
                continue
            old = QLabel(fm_old.elidedText(os.path.basename(pair[0]), Qt.TextElideMode.ElideMiddle, 190))
            old.setFont(look.ui(12))
            old.setStyleSheet(f"color: {look.p.hex['muted']};")
            arrow = QLabel("→")
            arrow.setStyleSheet(f"color: {look.p.hex['muted']};")
            new = QLabel(os.path.basename(pair[1]))
            new.setFont(look.ui(12.5, look.SEMI))
            self.rows.addWidget(old, r, 0)
            self.rows.addWidget(arrow, r, 1)
            self.rows.addWidget(new, r, 2)
        self.rows.setColumnStretch(0, 1)
        self.rows.setColumnStretch(2, 1)
        if not plan:
            hint = QLabel("Type a name above.")
            hint.setStyleSheet(f"color: {look.p.hex['muted']};")
            self.rows.addWidget(hint, 0, 0)
        clash = ops.series_clash(plan) if plan else None
        if clash:
            self.note.setText(f"⚠  “{clash}” is already used by another file here · choose another name or start number")
            self.note.setStyleSheet(f"color: {look.p.hex['text']};")
        else:
            self.note.setText("Undo rename in the status line puts every old name back.")
            self.note.setStyleSheet(f"color: {look.p.hex['muted']};")
        self.ok_btn.setEnabled(bool(plan) and not clash)


# ---------------------------------------------------------------- Open With…

class AppRow(QWidget):
    def __init__(self, app: apps.App, default: bool):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(10)
        ic = QLabel()
        icon = apps.app_icon(app)
        pm = icon.pixmap(QSize(28, 28)) if not icon.isNull() else look.pixmap("app-window", look.p.muted, 28)
        ic.setPixmap(pm)
        ic.setFixedSize(30, 30)
        name = QLabel(app.name)
        name.setFont(look.ui(13, look.MEDIUM))
        lay.addWidget(ic)
        lay.addWidget(name, 1)
        if default:
            lay.addWidget(look.Pill("Default"))


class OpenWithDialog(NourDialog):
    def __init__(self, parent, path: str, current: str = ""):
        name = os.path.basename(path)
        super().__init__(parent, "Open with", name, "Open", "external-link", width=480)
        self.path = path
        self.ext = os.path.splitext(name)[1].lstrip(".").lower()
        self.default = apps.default_app(path)
        self.matching = apps.apps_for(path)
        self.showing_all = False
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find an app")
        self.search.textChanged.connect(self._fill)
        self.list = QListWidget()
        self.list.setMinimumHeight(120)
        self.list.itemSelectionChanged.connect(self._changed)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        self.body.addWidget(self.search)
        self.body.addWidget(self.list)
        self.all_btn = look.quiet("Show every app", "layout-grid")
        self.all_btn.clicked.connect(self._toggle_all)
        self.extra.addWidget(self.all_btn)
        self.use_windows = False
        if plat.WIN:   # Windows' own list: every app, the Store apps, and "Always use this app" for File Explorer
            more = look.quiet("More apps…", "external-link")
            more.setToolTip("Windows' own Open with list — tick “Always” there to make it the default in File Explorer too")
            more.clicked.connect(self._windows_list)
            self.extra.addWidget(more)
        self.always = QCheckBox()
        self.always.setFont(look.ui(13))
        self.always.setVisible(bool(self.ext))
        self.body.addWidget(self.always)
        if not self.matching:
            self.showing_all = True
            self.all_btn.setText("Only matching apps")
        self._fill()
        want = current or (self.default.id if self.default else "")
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == want:
                self.list.setCurrentRow(i)
                break
        else:
            if self.list.count():
                self.list.setCurrentRow(0)
        self._changed()

    def _windows_list(self) -> None:
        self.use_windows = True
        self.reject()

    def _toggle_all(self) -> None:
        self.showing_all = not self.showing_all
        self.all_btn.setText("Only matching apps" if self.showing_all else "Show every app")
        self._fill()

    def _fill(self) -> None:
        keep = self.chosen().id if self.chosen() else ""
        self.list.clear()
        source = apps.every_app() if self.showing_all else self.matching
        if self.showing_all and self.default:
            source = [self.default] + [a for a in source if a.id != self.default.id]
        needle = self.search.text().strip().casefold()
        self._apps = {}
        for app in source:
            if needle and needle not in app.name.casefold():
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, app.id)
            row = AppRow(app, self.default is not None and app.id == self.default.id)
            item.setSizeHint(QSize(100, 40))
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
            self._apps[app.id] = app
            if app.id == keep:
                self.list.setCurrentItem(item)
        rows = min(self.list.count(), 7)
        self.list.setFixedHeight(max(1, rows) * 42 + 12)
        if self.list.count() == 0:
            self.list.setFixedHeight(60)

    def chosen(self) -> apps.App | None:
        item = self.list.currentItem()
        if item is None:
            return None
        return getattr(self, "_apps", {}).get(item.data(Qt.ItemDataRole.UserRole))

    def _changed(self) -> None:
        app = self.chosen()
        self.ok_btn.setEnabled(app is not None)
        if self.ext:
            self.always.setText(f"Always open .{self.ext} files with {app.name if app else 'this app'}")


# ---------------------------------------------------------------- Folder colour

class SBField(QWidget):
    """Saturation (across) and brightness (down) for one hue."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.h, self.s, self.v = 0.58, 0.55, 0.75
        self.setFixedHeight(120)
        self.setMinimumWidth(200)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        base = QColor.fromHsvF(self.h, 1, 1)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor("white"))
        g.setColorAt(1, base)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 8, 8)
        g2 = QLinearGradient(r.topLeft(), r.bottomLeft())
        g2.setColorAt(0, QColor(0, 0, 0, 0))
        g2.setColorAt(1, QColor(0, 0, 0, 255))
        p.setBrush(g2)
        p.drawRoundedRect(r, 8, 8)
        x = r.left() + self.s * r.width()
        y = r.top() + (1 - self.v) * r.height()
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x, y), 6, 6)
        p.end()

    def _set(self, pos):
        self.s = max(0.0, min(1.0, pos.x() / max(1, self.width())))
        self.v = max(0.0, min(1.0, 1 - pos.y() / max(1, self.height())))
        self.update()
        self.changed.emit()

    def mousePressEvent(self, ev):  # noqa: N802
        self._set(ev.position())

    def mouseMoveEvent(self, ev):  # noqa: N802
        self._set(ev.position())


class HueSlider(QWidget):
    changed = Signal()

    def __init__(self, field: SBField):
        super().__init__()
        self.field = field
        self.setFixedHeight(18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        g = QLinearGradient(r.topLeft(), r.topRight())
        for i in range(13):
            g.setColorAt(i / 12, QColor.fromHsvF((i / 12) % 1.0, 0.85, 0.95))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 6, 6)
        x = r.left() + self.field.h * r.width()
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QColor.fromHsvF(self.field.h, 0.85, 0.95))
        p.drawEllipse(QPointF(x, r.center().y()), 7, 7)
        p.end()

    def _set(self, pos):
        self.field.h = max(0.0, min(0.999, pos.x() / max(1, self.width())))
        self.field.update()
        self.update()
        self.changed.emit()

    def mousePressEvent(self, ev):  # noqa: N802
        self._set(ev.position())

    def mouseMoveEvent(self, ev):  # noqa: N802
        self._set(ev.position())


class Swatch(QPushButton):
    def __init__(self, hex_code: str, on_pick):
        super().__init__()
        self.hex = hex_code
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(hex_code)
        self.chosen = False
        self.clicked.connect(lambda: on_pick(hex_code))

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        p.setPen(QPen(look.p.border_strong, 1))
        p.setBrush(QColor(self.hex))
        p.drawEllipse(r)
        if self.chosen:
            p.setPen(QPen(look.p.accent_border, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.end()


class ColorDialog(NourDialog):
    """Color Studio: the five Nour palettes, recent colours, any colour, hex code; No color removes it."""

    def __init__(self, parent, names: list[str], current: str | None, recent: list[str]):
        title = names[0] if len(names) == 1 else f"{len(names)} folders"
        super().__init__(parent, "Folder color", title, "Apply", "palette", width=470)
        self.result_hex: str | None = current
        self.none_chosen = False
        chips_host = QWidget()
        chips = look.FlowLayout(chips_host, 5)
        self.chip_btns = {}
        for name, _ in PALETTES:
            b = look.chip(name)
            b.clicked.connect(lambda _=False, n=name: self._palette(n))
            chips.addWidget(b)
            self.chip_btns[name] = b
        self.body.addWidget(chips_host)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        self.body.addWidget(self.grid_host)
        self.swatches: list[Swatch] = []
        if recent:
            self.body.addWidget(look.SectionLabel("Recent"))
            rl = QHBoxLayout()
            rl.setSpacing(4)
            for hx in recent[:12]:
                s = Swatch(hx, self.pick)
                rl.addWidget(s)
                self.swatches.append(s)
            rl.addStretch(1)
            self.body.addLayout(rl)
        self.body.addWidget(look.SectionLabel("Any color"))
        self.field = SBField()
        self.hue = HueSlider(self.field)
        self.field.changed.connect(self._from_field)
        self.hue.changed.connect(self._from_field)
        self.body.addWidget(self.field)
        self.body.addWidget(self.hue)
        hexrow = QHBoxLayout()
        self.preview = QLabel()
        self.preview.setFixedSize(34, 34)
        self.hex_field = QLineEdit()
        self.hex_field.setPlaceholderText("#2563EB")
        self.hex_field.setMaximumWidth(120)
        self.hex_field.editingFinished.connect(self._from_hex)
        hexrow.addWidget(self.preview)
        hexrow.addWidget(self.hex_field)
        hexrow.addStretch(1)
        self.body.addLayout(hexrow)
        none = look.quiet("No color", "x")
        none.clicked.connect(self._no_color)
        self.extra.addWidget(none)
        self._palette(PALETTES[0][0])
        if current:
            self.pick(current, move_field=True)
        else:
            self._show(None)

    def _palette(self, name: str) -> None:
        for n, b in self.chip_btns.items():
            b.setChecked(n == name)
        for s in [s for s in self.swatches if s.parent() is self.grid_host]:
            self.swatches.remove(s)
        look.clear_layout(self.grid)
        colors = dict(PALETTES)[name]
        for i, hx in enumerate(colors):
            s = Swatch(hx, self.pick)
            s.setParent(self.grid_host)
            self.grid.addWidget(s, i // 8, i % 8)
            self.swatches.append(s)
        self._mark()

    def pick(self, hx: str, move_field: bool = True) -> None:
        self.result_hex = hx.upper()
        self.none_chosen = False
        if move_field:
            c = QColor(hx)
            h, s, v, _ = c.getHsvF()
            self.field.h = h if h >= 0 else self.field.h
            self.field.s, self.field.v = s, v
            self.field.update()
            self.hue.update()
        self._show(self.result_hex)

    def _from_field(self) -> None:
        c = QColor.fromHsvF(self.field.h, self.field.s, self.field.v)
        self.pick(c.name().upper(), move_field=False)

    def _from_hex(self) -> None:
        t = self.hex_field.text().strip()
        if not t.startswith("#"):
            t = "#" + t
        if QColor.isValidColorName(t) and len(t) == 7:
            self.pick(t)

    def _no_color(self) -> None:
        self.result_hex = None
        self.none_chosen = True
        self.accept()

    def _show(self, hx: str | None) -> None:
        self.preview.setStyleSheet(f"background: {hx or look.p.hex['inset']}; border: 1px solid {look.p.hex['border_strong']};"
                                   "border-radius: 8px;")
        if hx and self.hex_field.text().upper() != hx:
            self.hex_field.setText(hx)
        self.ok_btn.setEnabled(bool(hx))
        self._mark()

    def _mark(self) -> None:
        for s in self.swatches:
            s.chosen = bool(self.result_hex) and s.hex.upper() == (self.result_hex or "").upper()
            s.update()


__all__ = ["NourDialog", "TextDialog", "MessageDialog", "OpenWithDialog", "ColorDialog", "WelcomeDialog", "about",
           "QConicalGradient", "colorsys"]
