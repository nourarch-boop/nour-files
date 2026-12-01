"""Type to find: letters typed on the file list open a small search box and pick matching items in the place
you are in (the list you see, never subfolders).

Ranking: 1. the name starts with what you typed, 2. a word in the name starts with it, 3. the name contains it,
4. the letters appear in that order ("tpr" → "Technical Progress Report"). The best match is selected, the others
get a dashed ring. ↑ ↓ (or Tab) go through them, Return opens, Esc or 3 quiet seconds close the box.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel

from . import look
from .items import type_rank


class TypeFindBox(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.text = QLabel("")
        self.text.setFont(look.ui(15, look.SEMI))
        self.caret = QFrame()
        self.caret.setFixedSize(2, 17)
        self.line = QFrame()
        self.line.setFixedSize(1, 18)
        self.count = QLabel("")
        self.count.setFont(look.ui(12, look.MEDIUM))
        self.hint = QLabel("↑ ↓ next · Return opens · Esc")
        self.hint.setFont(look.ui(11))
        lay.addWidget(self.icon)
        text_row = QHBoxLayout()
        text_row.setSpacing(1)
        text_row.addWidget(self.text)
        text_row.addWidget(self.caret)
        lay.addLayout(text_row)
        lay.addWidget(self.line)
        lay.addWidget(self.count)
        lay.addWidget(self.hint)
        self.setFixedHeight(38)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 34))
        self.setGraphicsEffect(shadow)
        look.on_theme(self.restyle)
        self.restyle()
        self.hide()

    def restyle(self) -> None:
        h = look.p.hex
        self.setStyleSheet(f"TypeFindBox {{ background: {h['surface']}; border: 1.2px solid {h['accent_border']};"
                           f" border-radius: {look.p.r(12)}px; }}")
        self.icon.setPixmap(look.pixmap("search", look.p.muted, 14))
        self.caret.setStyleSheet(f"background: {h['accent']}; border: none;")
        self.line.setStyleSheet(f"background: {h['border']}; border: none;")
        self.hint.setStyleSheet(f"color: {h['muted']};")

    def show_state(self, text: str, index: int, total: int) -> None:
        self.text.setText(text)
        if total:
            self.count.setText(f"{index + 1} of {total}")
            self.count.setStyleSheet(f"color: {look.p.hex['muted']};")
        else:
            self.count.setText("No match here")
            self.count.setStyleSheet(f"color: {look.p.hex['text']};")
        self.hint.setVisible(total > 0)
        self.adjustSize()


class TypeFind:
    """The logic, kept by the window: what was typed, the ranked matches, which one is shown."""

    def __init__(self, win):
        self.win = win
        self.text = ""
        self.matches: list[str] = []
        self.index = 0
        self.box = TypeFindBox()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(3000)
        self.timer.timeout.connect(self.close)

    @property
    def active(self) -> bool:
        return bool(self.text)

    def type(self, ch: str) -> None:
        self.text += ch
        self._refresh()

    def key(self, what: str) -> None:
        if what == "backspace":
            self.text = self.text[:-1]
            if not self.text:
                self.close()
                return
            self._refresh()
        elif what in ("next", "prev") and self.matches:
            self.index = (self.index + (1 if what == "next" else -1)) % len(self.matches)
            self._pick()
        elif what == "open":
            canvas = self.win.active_canvas()
            key = canvas.focus_key
            self.close()
            if key:
                canvas.activated.emit(key, Qt.KeyboardModifier(0))
        elif what == "close":
            self.close()

    def close(self) -> None:
        self.timer.stop()
        self.text = ""
        self.matches = []
        self.index = 0
        self.box.hide()
        for canvas in (self.win.canvas, self.win.fav_canvas):
            if canvas.type_matches:
                canvas.type_matches = set()
                canvas.viewport().update()

    def _refresh(self) -> None:
        canvas = self.win.active_canvas()
        ranked = []
        for i, e in enumerate(canvas.flat):
            name = e.item.name if e.item is not None else (e.fav.title if e.fav is not None else e.key)
            r = type_rank(name, self.text)
            if r is not None:
                ranked.append((r, i, e.key))
        ranked.sort()
        self.matches = [k for _, _, k in ranked]
        self.index = 0
        canvas.type_matches = set(self.matches)
        if self.matches:
            self._pick()
        else:
            canvas.viewport().update()
            self._show()

    def _pick(self) -> None:
        canvas = self.win.active_canvas()
        canvas.select([self.matches[self.index]], self.matches[self.index])
        self._show()

    def _show(self) -> None:
        page = self.win.browse_page if self.win.workspace == "browse" else self.win.fav_page
        if self.box.parent() is not page:
            self.box.setParent(page)
        self.box.show_state(self.text, self.index, len(self.matches))
        self.place()
        self.box.show()
        self.box.raise_()
        self.timer.start()

    def place(self) -> None:
        page = self.box.parentWidget()
        if page is not None:
            top = 12 if self.win.workspace == "browse" else 18
            self.box.move(max(8, page.width() - self.box.width() - 16), top)
