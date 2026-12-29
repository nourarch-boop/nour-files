"""The Nour Standard look (soft grey, Georgia-style headlines) and the optional Photoshop Style.

Every colour in the app comes from the palettes below, the same values as the Mac version
(Theme.swift). Small building blocks used everywhere live here too: spaced-capital labels,
quiet buttons, the one card button per window, segmented switches, chips, menus and a flow layout.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLayout, QMenu, QPushButton,
                               QScrollArea, QSizePolicy, QWidget, QWidgetItem)

ASSETS = Path(__file__).resolve().parent / "assets"


class Palette:
    def __init__(self, name: str, dark: bool, corner: float, **colors: str):
        self.name = name
        self.dark = dark
        self.corner = corner
        self.hex = colors
        for key, value in colors.items():
            setattr(self, key, QColor(value))

    def r(self, value: float) -> float:
        """Corner radius: Nour Standard keeps it, Photoshop Style makes it small (3-6 px)."""
        return max(3.0, min(6.0, value * self.corner)) if self.dark else value


STANDARD = Palette(
    "standard", False, 1.0,
    bg="#f1f3f5", surface="#ffffff", surface_alt="#f7f8f9", inset="#e8ebee", quiet="#eceef1",
    border="#d3d8dd", border_strong="#b7bdc3", text="#2a2f35", muted="#6b727a",
    accent="#8f959b", accent_light="#999fa5", accent_hover="#9aa0a6", accent_pressed="#82888e",
    accent_border="#868c92", accent_text="#ffffff", accent_soft="#e3e6e9", canvas="#e4e6e8",
    selected_border="#868c92", folder="#7cc0f2", folder_back="#5eaee9", danger="#c0392b",
)

PHOTOSHOP = Palette(
    "photoshop", True, 0.3,
    bg="#262626", surface="#323232", surface_alt="#383838", inset="#2a2a2a", quiet="#3d3d3d",
    border="#4b4b4b", border_strong="#5e5e5e", text="#e1e1e1", muted="#a6a6a6",
    accent="#378ef0", accent_light="#4b9cf5", accent_hover="#4b9cf5", accent_pressed="#2680eb",
    accent_border="#2680eb", accent_text="#ffffff", accent_soft="#2b4c75", canvas="#1e1e1e",
    selected_border="#378ef0", folder="#6aaee6", folder_back="#4f97d6", danger="#e5604f",
)

THEMES = {"standard": STANDARD, "photoshop": PHOTOSHOP}
p: Palette = STANDARD
_listeners: list = []


def set_theme(name: str) -> None:
    global p
    p = THEMES.get(name, STANDARD)
    app = QApplication.instance()
    if app is not None:
        apply(app)
    for fn in list(_listeners):
        try:
            fn()
        except RuntimeError:  # widget already deleted
            _listeners.remove(fn)


def on_theme(fn, owner=None) -> None:
    """Call fn when the theme changes; forget it when `owner` (a widget) is deleted."""
    _listeners.append(fn)
    if owner is not None:
        try:
            owner.destroyed.connect(lambda *_a, fn=fn: _listeners.remove(fn) if fn in _listeners else None)
        except (RuntimeError, AttributeError):
            pass


# ---------------------------------------------------------------- fonts

_serif_family = "Georgia"
_ui_family = ""


def load_fonts() -> None:
    """Georgia when the PC has it, otherwise Gelasio (an open font drawn to Georgia's measures)."""
    global _serif_family, _ui_family
    families = set(QFontDatabase.families())
    if "Georgia" not in families:
        font_id = QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / "Gelasio.ttf"))
        loaded = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        _serif_family = loaded[0] if loaded else "serif"
    for candidate in ("Inter", "Noto Sans", "Cantarell", "Ubuntu", "Segoe UI"):
        if candidate in families:
            _ui_family = candidate
            break


def ui(size: float = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(_ui_family) if _ui_family else QFont(QApplication.font())
    font.setPixelSize(round(size))
    font.setWeight(weight)
    return font


def serif(size: float = 22) -> QFont:
    font = QFont(_serif_family)
    font.setPixelSize(round(size))
    font.setStyleHint(QFont.StyleHint.Serif)
    return font


def caps(size: float = 11) -> QFont:
    font = ui(size, QFont.Weight.DemiBold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.9)
    return font


SEMI = QFont.Weight.DemiBold
BOLD = QFont.Weight.Bold
MEDIUM = QFont.Weight.Medium
NORMAL = QFont.Weight.Normal


# ---------------------------------------------------------------- line icons (Lucide, ISC licence)

_svg_cache: dict[str, str] = {}
_pix_cache: dict[tuple, QPixmap] = {}


def _svg(name: str) -> str:
    if name not in _svg_cache:
        path = ASSETS / "ui" / f"{name}.svg"
        _svg_cache[name] = path.read_text(encoding="utf-8") if path.exists() else ""
    return _svg_cache[name]


def pixmap(name: str, color: QColor | str | None = None, size: int = 16, stroke: float = 1.8,
           fill: bool = False) -> QPixmap:
    col = QColor(color) if color is not None else p.text
    app = QApplication.instance()
    dpr = max(1.0, app.devicePixelRatio() if app else 1.0, 2.0)
    key = (name, col.name(QColor.NameFormat.HexArgb), size, stroke, fill, dpr)
    cached = _pix_cache.get(key)
    if cached is not None:
        return cached
    text = _svg(name)
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    if text:
        hexcol = col.name()
        text = text.replace('stroke-width="2"', f'stroke-width="{stroke}"').replace("currentColor", hexcol)
        if fill:
            text = text.replace('fill="none"', f'fill="{hexcol}"', 1)
        renderer = QSvgRenderer(QByteArray(text.encode("utf-8")))
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(0, 0, size * dpr, size * dpr))
        painter.end()
    pm.setDevicePixelRatio(dpr)
    _pix_cache[key] = pm
    return pm


def icon(name: str, color: QColor | str | None = None, size: int = 16, fill: bool = False) -> QIcon:
    return QIcon(pixmap(name, color, size, fill=fill))


def app_icon() -> QIcon:
    result = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256, 512):
        f = ASSETS / "icons" / f"nour-files-{s}.png"
        if f.exists():
            result.addFile(str(f), QSize(s, s))
    return result


# ---------------------------------------------------------------- stylesheet

def apply(app: QApplication) -> None:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, p.bg)
    pal.setColor(QPalette.ColorRole.Base, p.surface)
    pal.setColor(QPalette.ColorRole.AlternateBase, p.surface_alt)
    pal.setColor(QPalette.ColorRole.Text, p.text)
    pal.setColor(QPalette.ColorRole.WindowText, p.text)
    pal.setColor(QPalette.ColorRole.ButtonText, p.text)
    pal.setColor(QPalette.ColorRole.Button, p.surface)
    pal.setColor(QPalette.ColorRole.Highlight, p.accent)
    pal.setColor(QPalette.ColorRole.HighlightedText, p.accent_text)
    pal.setColor(QPalette.ColorRole.ToolTipBase, p.surface)
    pal.setColor(QPalette.ColorRole.ToolTipText, p.text)
    pal.setColor(QPalette.ColorRole.PlaceholderText, p.muted)
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())


def stylesheet() -> str:
    h = p.hex
    r = p.r
    return f"""
    QWidget {{ color: {h['text']}; }}
    QMainWindow, QWidget#root {{ background: {h['bg']}; }}
    QFrame#panel {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(20)}px; }}
    QFrame#bar {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(16)}px; }}
    QFrame#hairline {{ background: {h['border']}; border: none; }}
    QFrame#segbox {{ background: {h['inset']}; border: 1px solid {h['border']}; border-radius: {r(11)}px; }}
    QFrame#inset {{ background: {h['inset']}; border: none; border-radius: {r(14)}px; }}
    QLabel {{ background: transparent; }}
    QToolTip {{ background: {h['surface']}; color: {h['text']}; border: 1px solid {h['border']}; padding: 4px 6px; }}

    QPushButton {{ background: {h['quiet']}; color: {h['text']}; border: none; border-radius: {r(8)}px;
                  padding: 4px 10px; font-weight: 500; min-height: 18px; }}
    QPushButton:hover {{ background: {h['accent_soft']}; }}
    QPushButton:pressed {{ background: {h['border']}; }}
    QPushButton:disabled {{ color: {h['muted']}; background: {h['surface_alt']}; }}
    QPushButton[kind="card"] {{ background: {h['accent']}; color: {h['accent_text']}; border: 1px solid {h['accent_border']};
                  border-radius: {r(11)}px; padding: 5px 14px 5px 6px; font-weight: 600; }}
    QPushButton[kind="card"]:hover {{ background: {h['accent_hover']}; }}
    QPushButton[kind="card"]:pressed {{ background: {h['accent_pressed']}; }}
    QPushButton[kind="card"]:disabled {{ background: {h['accent_soft']}; color: {h['surface']}; border-color: {h['border']}; }}
    QPushButton[kind="seg"] {{ background: transparent; border: none; border-radius: {r(8)}px; padding: 4px 12px; font-weight: 500; }}
    QPushButton[kind="seg"]:hover {{ background: {h['accent_soft']}; }}
    QPushButton[kind="seg"]:checked {{ background: {h['accent']}; color: {h['accent_text']}; font-weight: 600; }}
    QPushButton[kind="chip"] {{ background: {h['surface_alt']}; border: 1px solid {h['border']}; border-radius: {r(8)}px;
                  padding: 3px 10px; font-weight: 600; }}
    QPushButton[kind="chip"]:hover {{ background: {h['accent_soft']}; }}
    QPushButton[kind="chip"]:checked {{ background: {h['accent']}; color: {h['accent_text']}; border-color: {h['accent_border']}; }}
    QPushButton[kind="nav"] {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(9)}px; padding: 0; }}
    QPushButton[kind="nav"]:hover {{ background: {h['surface_alt']}; }}
    QPushButton[kind="nav"]:disabled {{ background: {h['surface']}; border-color: {h['inset']}; }}
    QPushButton[kind="drop"] {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(10)}px;
                  padding: 4px 10px; font-weight: 400; text-align: left; }}
    QPushButton[kind="drop"]:hover {{ background: {h['surface_alt']}; }}
    QPushButton[kind="crumb"] {{ background: transparent; border: none; padding: 2px 4px; border-radius: {r(6)}px; font-weight: 500; }}
    QPushButton[kind="crumb"]:hover {{ background: {h['accent_soft']}; }}
    QPushButton[kind="link"] {{ background: transparent; border: none; padding: 0 4px; color: {h['text']}; font-weight: 600;
                  text-decoration: underline; }}
    QPushButton[kind="plain"] {{ background: transparent; border: none; padding: 2px; border-radius: {r(6)}px; }}
    QPushButton[kind="plain"]:hover {{ background: {h['accent_soft']}; }}

    QLineEdit {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(10)}px; padding: 5px 9px;
                selection-background-color: {h['accent']}; selection-color: {h['accent_text']}; }}
    QLineEdit:focus {{ border: 1px solid {h['accent_border']}; }}
    QLineEdit#search {{ padding-left: 30px; border-radius: {r(11)}px; }}
    QPlainTextEdit, QTextEdit {{ background: {h['surface']}; border: none; selection-background-color: {h['accent']}; }}
    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {h['border_strong']}; border-radius: 4px;
                background: {h['surface']}; }}
    QCheckBox::indicator:checked {{ background: {h['accent']}; border-color: {h['accent_border']};
                image: url({_check_png()}); }}

    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {h['border']}; border-radius: 3px; min-height: 30px; margin: 0 1px; }}
    QScrollBar::handle:vertical:hover {{ background: {h['border_strong']}; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {h['border']}; border-radius: 3px; min-width: 30px; margin: 1px 0; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

    QSlider::groove:horizontal {{ height: 4px; background: {h['inset']}; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {h['accent']}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {h['surface']}; border: 1px solid {h['border_strong']}; width: 14px; height: 14px;
                margin: -6px 0; border-radius: 7px; }}
    QSplitter::handle {{ background: transparent; }}

    QMenu {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(12)}px; padding: 6px; }}
    QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: {r(7)}px; color: {h['text']}; }}
    QMenu::item:selected {{ background: {h['accent']}; color: {h['accent_text']}; }}
    QMenu::item:disabled {{ color: {h['muted']}; }}
    QMenu::separator {{ height: 1px; background: {h['border']}; margin: 5px 8px; }}
    QMenu::indicator {{ width: 14px; height: 14px; left: 6px; }}
    QMenu::icon {{ padding-left: 8px; }}
    QMenu::right-arrow {{ image: url({_chevron_png()}); width: 10px; height: 10px; right: 8px; }}

    QListWidget {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {r(12)}px; padding: 4px; outline: none; }}
    QListWidget::item {{ padding: 6px; border-radius: {r(8)}px; color: {h['text']}; }}
    QListWidget::item:hover {{ background: {h['surface_alt']}; }}
    QListWidget::item:selected {{ background: {h['accent_soft']}; color: {h['text']}; }}
    """


def _asset_png(name: str, color: QColor, size: int = 14) -> str:
    """Stylesheets need a file: draw the icon once into the user's cache folder."""
    from .plat import cache_dir
    cache = cache_dir() / "ui"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{name}-{color.name()[1:]}.png"
    if not target.exists():
        pixmap(name, color, size, stroke=2.6).toImage().save(str(target))
    return target.as_posix()


def _check_png() -> str:
    return _asset_png("check", p.accent_text)


def _chevron_png() -> str:
    return _asset_png("chevron-right", p.muted)


# ---------------------------------------------------------------- building blocks

def themed_icon(button, name: str, size: int = 15, color_key: str = "text", fill: bool = False) -> None:
    """Set an icon that follows the theme (redrawn when the theme changes)."""
    button.setProperty("uiIcon", name)

    def refresh():
        col = getattr(p, color_key)
        button.setIcon(icon(name, col, size, fill=fill))
        button.setIconSize(QSize(size, size))

    refresh()
    on_theme(refresh, button)


def quiet(text: str = "", icon_name: str | None = None, tip: str = "", size: int = 14) -> QPushButton:
    text = text.replace("&", "&&")
    b = QPushButton((" " + text) if (icon_name and text) else text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(ui(13, MEDIUM))
    if icon_name:
        themed_icon(b, icon_name, size)
    if tip:
        b.setToolTip(tip)
    return b


def card_button(text: str, icon_name: str = "star") -> QPushButton:
    """The one solid grey card button of a window (white disc with an icon, then the label)."""
    b = QPushButton(" " + text)
    b.setProperty("kind", "card")
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(ui(13, SEMI))
    b.setMinimumHeight(34)

    def refresh():
        b.setIcon(QIcon(_disc(icon_name)))
        b.setIconSize(QSize(22, 22))

    refresh()
    on_theme(refresh, b)
    b.setProperty("discIcon", icon_name)
    return b


def set_card_icon(b: QPushButton, icon_name: str) -> None:
    b.setProperty("discIcon", icon_name)
    b.setIcon(QIcon(_disc(icon_name)))


def _disc(icon_name: str) -> QPixmap:
    dpr = 2.0
    pm = QPixmap(int(22 * dpr), int(22 * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 235))
    painter.drawEllipse(QRectF(0, 0, 22 * dpr, 22 * dpr))
    inner = pixmap(icon_name, p.accent, 13, stroke=2.2)
    painter.drawPixmap(QRectF(4.5 * dpr, 4.5 * dpr, 13 * dpr, 13 * dpr), inner, QRectF(inner.rect()))
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def nav_button(icon_name: str, tip: str) -> QPushButton:
    b = QPushButton()
    b.setProperty("kind", "nav")
    b.setFixedSize(30, 30)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tip)
    themed_icon(b, icon_name, 15)
    return b


def plain_button(icon_name: str, tip: str, size: int = 14, box: int = 22) -> QPushButton:
    b = QPushButton()
    b.setProperty("kind", "plain")
    b.setFixedSize(box, box)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tip)
    themed_icon(b, icon_name, size, "muted")
    return b


def chip(text: str, count: int | None = None, icon_name: str | None = None) -> QPushButton:
    label = (f"{text}  {count}" if count is not None else text).replace("&", "&&")
    b = QPushButton((" " + label) if icon_name else label)
    b.setProperty("kind", "chip")
    b.setCheckable(True)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(ui(12, SEMI))
    if icon_name:
        themed_icon(b, icon_name, 13)
    return b


class SectionLabel(QLabel):
    """Spaced capitals in muted grey: section labels and eyebrows."""

    def __init__(self, text: str = "", size: float = 11):
        super().__init__(text.upper())
        self.setFont(caps(size))
        self._refresh()
        on_theme(self._refresh, self)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        super().setText(text.upper())

    def _refresh(self):
        self.setStyleSheet(f"color: {p.hex['muted']};")


class MutedLabel(QLabel):
    def __init__(self, text: str = "", size: float = 12):
        super().__init__(text)
        self.setFont(ui(size))
        self._refresh()
        on_theme(self._refresh, self)

    def _refresh(self):
        self.setStyleSheet(f"color: {p.hex['muted']};")


class Pill(QLabel):
    def __init__(self, text: str):
        super().__init__(text.upper())
        self.setFont(caps(10))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._refresh()
        on_theme(self._refresh, self)

    def _refresh(self):
        self.setStyleSheet(f"background: {p.hex['inset']}; color: {p.hex['text']}; border: 1px solid {p.hex['border']};"
                           f"border-radius: {p.r(7)}px; padding: 2px 8px;")


def hairline(vertical: bool = False) -> QFrame:
    line = QFrame()
    line.setObjectName("hairline")
    if vertical:
        line.setFixedWidth(1)
    else:
        line.setFixedHeight(1)
    return line


def panel(name: str = "panel") -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    f.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return f


class Segmented(QFrame):
    """A segmented switch: one choice out of a few, the chosen one in solid grey."""

    def __init__(self, options: list[tuple[str, str, str | None]], compact: bool = False, on_change=None):
        super().__init__()
        self.setObjectName("segbox")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.buttons: dict[str, QPushButton] = {}
        self.on_change = on_change
        for key, label, icon_name in options:
            b = QPushButton((" " + label) if (icon_name and label) else label)
            b.setProperty("kind", "seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFont(ui(13, MEDIUM))
            if compact:
                b.setFixedSize(32, 24)
                b.setToolTip(key.capitalize())
            if icon_name:
                self._icon(b, icon_name)
            b.clicked.connect(lambda _=False, k=key: self.choose(k, notify=True))
            lay.addWidget(b)
            self.buttons[key] = b
        self.value = options[0][0]
        self.choose(self.value)

    def _icon(self, b: QPushButton, name: str) -> None:
        def refresh():
            col = p.accent_text if b.isChecked() else p.text
            b.setIcon(icon(name, col, 15))
            b.setIconSize(QSize(15, 15))
        b.toggled.connect(lambda _=False: refresh())
        refresh()
        on_theme(refresh, b)

    def choose(self, key: str, notify: bool = False) -> None:
        self.value = key
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        if notify and self.on_change:
            self.on_change(key)


class NourMenu(QMenu):
    """A menu whose actions with the property "danger" are written in red (Properties…)."""

    def paintEvent(self, ev):  # noqa: N802
        super().paintEvent(ev)
        red = [a for a in self.actions() if a.property("danger")]
        if not red:
            return
        q = QPainter(self)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        for a in red:
            r = QRectF(self.actionGeometry(a))
            on = a is self.activeAction()
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(p.surface)
            q.drawRect(r)
            if on:
                q.setBrush(p.danger)
                q.drawRoundedRect(r, p.r(7), p.r(7))
            q.setPen(QColor("#ffffff") if on else p.danger)
            q.setFont(ui(13, SEMI))
            q.drawText(r.adjusted(12, 0, -8, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, a.text())
        q.end()


def nour_menu(parent: QWidget | None = None) -> QMenu:
    """A menu in the Nour look (rounded white card)."""
    m = NourMenu(parent)
    m.setWindowFlags(m.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    m.setFont(ui(13))
    return m


def drop_button(label: str, value: str) -> QPushButton:
    b = QPushButton()
    b.setProperty("kind", "drop")
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFont(ui(13))
    set_drop_text(b, label, value)
    return b


def set_drop_text(b: QPushButton, label: str, value: str) -> None:
    b.setText(f"{label}   {value}  ⌄" if label else f"{value}  ⌄")


class SideScroll(QScrollArea):
    """One line of chips at the right end of a title row; the wheel moves it sideways when there are too many."""

    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        self.setFixedHeight(32)
        self.setMinimumWidth(120)

    def holds(self, w) -> bool:
        return self.widget() is w

    def hold(self, w) -> None:
        self.setWidget(w)
        w.setAutoFillBackground(False)
        self.fit()

    def release(self):
        w = self.takeWidget()
        w.setMinimumSize(0, 0)
        w.setMaximumSize(16777215, 16777215)
        return w

    def fit(self) -> None:
        w = self.widget()
        if w is None:
            return
        flow = w.layout()
        sizes = [flow.itemAt(i).sizeHint() for i in range(flow.count())]
        w.setFixedSize(sum(s.width() for s in sizes) + 6 * max(0, len(sizes) - 1) + 2, max([s.height() for s in sizes], default=28))
        w.show()

    def wheelEvent(self, e):  # noqa: N802
        d = e.angleDelta()
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - (d.x() or d.y()))
        e.accept()


class FlowLayout(QLayout):
    """Lays children left to right and wraps onto the next line (the bottom selection strip)."""

    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def clear(self) -> None:
        while self._items:
            item = self._items.pop()
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _do_layout(self, rect, test_only):
        m = self.contentsMargins()
        x, y = rect.x() + m.left(), rect.y() + m.top()
        right = rect.right() - m.right()
        line_h = 0
        for item in self._items:
            w = item.widget()
            if w is not None and not w.isVisible() and not test_only:
                continue
            hint = item.sizeHint()
            if x + hint.width() > right and line_h > 0:
                x = rect.x() + m.left()
                y += line_h + self._spacing
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def h_box(*widgets, spacing: int = 6, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, int):
            lay.addSpacing(w)
        elif isinstance(w, QLayout):
            lay.addLayout(w)
        else:
            lay.addWidget(w)
    return lay


def fixed(widget: QWidget) -> QWidget:
    widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return widget


__all__ = ["p", "set_theme", "on_theme", "ui", "serif", "caps", "icon", "pixmap", "QWidgetItem"]
