"""The floating action dock: one rounded panel over the bottom of the list with what is selected, every action
for it, and one size slider for the files and folders above. It always stays on one row: full labels when there
is room, short labels, then tight short labels, then icons only (the names in the tooltips)."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMenu, QPushButton, QSlider

from . import look


@dataclass
class DockItem:
    id: str
    title: str
    icon: str
    fn: object
    short: str = ""
    help: str = ""
    enabled: bool = True


STYLES = ("full", "short", "tight", "icons", "mini")


class FloatingDock(QFrame):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(10, 8, 10, 8)
        self.lay.setSpacing(6)
        self.label = QLabel("")
        self.items: list[DockItem] = []
        self.buttons: list[QPushButton] = []
        self.more = QPushButton()
        self.more.setAccessibleName("More actions")
        self.more.setToolTip("More actions")
        self.more.setFixedWidth(30)
        self.more.clicked.connect(self._show_more)
        self.more.hide()
        self.line = QFrame()
        self.line.setFixedSize(1, 22)
        self.small, self.large = QLabel(), QLabel()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setFixedWidth(96)
        self.slider.valueChanged.connect(self._slid)
        self.on_size = None
        self.style_name = "full"
        self.label_text = ""
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 36))
        self.setGraphicsEffect(shadow)
        look.on_theme(self.restyle, self)
        self.restyle()
        page.installEventFilter(self)   # the page changed size (window or divider): fit again

    def eventFilter(self, obj, ev):  # noqa: N802
        if obj is self.page and ev.type() == QEvent.Type.Resize and self.items and self.isVisible():
            self.fit()
        return super().eventFilter(obj, ev)

    def restyle(self) -> None:
        h = look.p.hex
        self.setStyleSheet(
            f"FloatingDock {{ background: {h['surface']}; border: 1px solid {h['border']}; border-radius: {look.p.r(16)}px; }}"
            f"QPushButton {{ background: {h['inset']}; border: none; border-radius: {look.p.r(9)}px; font-weight: 600;"
            f" padding: 4px 10px; min-height: 22px; }}"
            f"QPushButton:hover {{ background: {h['accent_soft']}; }}"
            f"QPushButton:disabled {{ color: {h['muted']}; }}"
            f"QPushButton[tight=\"true\"] {{ padding: 4px 7px; }}")
        self.line.setStyleSheet(f"background: {h['border']}; border: none;")
        self.small.setPixmap(look.pixmap("image", look.p.muted, 11))
        self.large.setPixmap(look.pixmap("image", look.p.muted, 17))
        if self.items:
            self._build()

    # ------------------------------------------------------------ content

    def set_items(self, label: str, items: list[DockItem], size: int, lo: int, hi: int, on_size, size_help: str) -> None:
        self.label_text = label
        self.items = items
        self.on_size = None
        self.slider.blockSignals(True)
        self.slider.setRange(lo, hi)
        self.slider.setValue(int(size))
        self.slider.blockSignals(False)
        self.slider.setToolTip(size_help)
        self.on_size = on_size
        self._build()
        self.fit()

    def _slid(self, value: int) -> None:
        if self.on_size:
            self.on_size(value)

    def _build(self) -> None:
        while self.lay.count():
            item = self.lay.takeAt(0)
            w = item.widget()
            if w is not None and w not in (self.label, self.line, self.small, self.slider, self.large, self.more):
                w.deleteLater()
        self.buttons = []
        self.lay.addWidget(self.label)
        for it in self.items:
            b = QPushButton()
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setEnabled(it.enabled)
            b.setToolTip(it.help or it.title)
            b.clicked.connect(lambda _=False, fn=it.fn: fn())
            b.setProperty("dockIcon", it.icon)
            self.lay.addWidget(b)
            b.show()   # shown now, so the dock measures it before choosing a style
            self.buttons.append(b)
        self.lay.addWidget(self.more)
        self.lay.addSpacing(2)
        self.lay.addWidget(self.line)
        self.lay.addSpacing(2)
        self.lay.addWidget(self.small)
        self.lay.addWidget(self.slider)
        self.lay.addWidget(self.large)
        self._apply(self.style_name)

    def _show_more(self) -> None:
        menu = QMenu(self)
        for item in self.items:
            action = menu.addAction(look.icon(item.icon, look.p.text, 14), item.title)
            action.setEnabled(item.enabled)
            action.triggered.connect(lambda _checked=False, fn=item.fn: fn())
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def _apply(self, style: str) -> None:
        self.style_name = style
        tight = style in ("tight", "icons", "mini")
        mini = style in ("mini", "overflow")
        if mini:
            tight = True
        overflow = style == "overflow"
        self.more.setIcon(look.icon("ellipsis", look.p.text, 14))
        self.more.setVisible(overflow)
        self.lay.setSpacing(2 if mini else (4 if tight else 6))
        self.small.setVisible(not mini)
        self.large.setVisible(not mini)
        if tight:
            self.label.setText(self.label_text.split(" ")[0])
            self.label.setFont(look.ui(11, look.BOLD))
            self.label.setStyleSheet(f"color: {look.p.hex['muted']}; background: {look.p.hex['inset']};"
                                     f" border-radius: 10px; padding: 2px 7px;")
        else:
            self.label.setText(self.label_text.upper())
            self.label.setFont(look.caps(10.5))
            self.label.setStyleSheet(f"color: {look.p.hex['muted']}; padding-right: 2px;")
        self.label.setToolTip(self.label_text.capitalize())
        for b, it in zip(self.buttons, self.items):
            b.setVisible(not overflow)
            text = it.title if style == "full" else ("" if style in ("icons", "mini") else (it.short or it.title))
            b.setText((" " + text.replace("&", "&&")) if text else "")
            b.setFont(look.ui(11.5 if tight else 12, look.SEMI))
            b.setProperty("tight", "true" if tight else "false")
            b.style().unpolish(b)
            b.style().polish(b)
            b.setIcon(look.icon(it.icon, look.p.text if it.enabled else look.p.muted, 14))
            b.setIconSize(QSize(14, 14))
            if text:
                b.setMinimumWidth(0)
                b.setMaximumWidth(16777215)
            else:
                b.setFixedWidth(26 if mini else 30)
        self.slider.setFixedWidth(56 if mini else (72 if tight else 96))
        self.adjustSize()

    # ------------------------------------------------------------ size and place

    def fit(self) -> None:
        """The widest style that fits the page, then sit centred near the bottom."""
        room = max(200, self.page.width() - 24)
        for style in (*STYLES, "overflow"):
            self._apply(style)
            if self.sizeHint().width() <= room:
                break
        self.place()

    def place(self) -> None:
        self.adjustSize()
        w, h = self.sizeHint().width(), self.sizeHint().height()
        self.resize(w, h)
        self.move(max(12, (self.page.width() - w) // 2), self.page.height() - h - 12)
        self.raise_()
        self.show()
