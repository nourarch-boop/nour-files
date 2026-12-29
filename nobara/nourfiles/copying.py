"""Copying with a progress window (the same as Copying.swift on the Mac).

Paste, drag to another drive and Ctrl + drag all run here, piece by piece, so the window can show a true percentage of
the bytes, the speed and the time left. It goes away by itself when the copy is finished and stays only when something
could not be copied. Stop removes the half-copied item and keeps the ones that are already complete.
"""
from __future__ import annotations

import errno
import os
import shutil
import stat
import sys
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import look, plat
from .items import fmt_size, is_inside, plural, same_device
from .ops import unique_path

PIECE = 4 << 20
SLOW = 0.0          # the self-test makes copies slower to see the window


class Stopped(Exception):
    pass


class Job:
    """One copy or move. `run` works on a background thread; the window only reads the numbers."""

    def __init__(self, sources: list[str], dest: str, mode: str = "auto"):
        self.sources, self.dest, self.mode = sources, dest, mode
        self.to_copy = [s for s in sources if not (mode != "copy" and same_device(os.path.dirname(s) or "/", dest))]
        self.phase = "counting"        # counting, copying, done, stopped, problem
        self.bytes = self.total = 0
        self.files = self.all_files = 0
        self.current = self.problem = ""
        self.stop = False

    def fraction(self) -> float:
        if self.phase == "done":
            return 1.0
        if self.total:
            return min(1.0, self.bytes / self.total)
        return self.files / self.all_files if self.all_files else 0.0

    def percent(self) -> int:
        """100 % is only said when it is really finished."""
        return 100 if self.phase == "done" else min(99, int(self.fraction() * 100))

    # ---- the worker

    def run(self) -> dict:
        r = {"moved": [], "copied": [], "failed": [], "dest": self.dest, "stopped": False}
        for src in self.sources:
            if src in self.to_copy:
                continue
            target = unique_path(self.dest, os.path.basename(src.rstrip("/")))
            try:
                os.rename(src, target)
                r["moved"].append((src, target))
            except OSError as exc:
                if exc.errno == errno.EXDEV:           # looked like the same drive, but is not
                    self.to_copy.append(src)
                else:
                    r["failed"].append(f"{os.path.basename(src)}: {exc.strerror or exc}")
        if not self.to_copy:
            return r
        for src in self.to_copy:
            self._count(src)
        self.phase = "copying"
        try:
            free = shutil.disk_usage(self.dest).free
        except OSError:
            free = None
        if free is not None and self.total > free and any(not same_device(s, self.dest) for s in self.to_copy):
            r["failed"].append(f"Not enough room: {fmt_size(self.total)} to copy, {fmt_size(free)} free on that drive")
            return r
        for src in self.to_copy:
            target = unique_path(self.dest, os.path.basename(src.rstrip("/")))
            before = len(r["failed"])
            try:
                self._copy(src, target, r["failed"])
            except Stopped:
                self._remove(target)                   # only our own, half-made copy
                r["stopped"] = True
                break
            clean = len(r["failed"]) == before
            if self.mode == "move" and clean:
                self._remove(src, r["failed"])         # everything is safely on the other drive
                r["moved"].append((src, target))
            elif clean or os.path.lexists(target):
                r["copied"].append(target)
        return r

    def _check(self) -> None:
        if self.stop:
            raise Stopped

    def _count(self, path: str) -> None:
        if self.stop:
            return
        try:
            if _plain_dir(path):
                for name in os.listdir(path):
                    self._count(os.path.join(path, name))
            else:
                self.all_files += 1
                st = os.lstat(path)
                if stat.S_ISREG(st.st_mode):
                    self.total += st.st_size
        except OSError:
            pass

    def _copy(self, src: str, dst: str, failed: list[str]) -> None:
        self._check()
        name = os.path.basename(src)
        try:
            if _plain_dir(src):
                os.mkdir(dst)
                for child in sorted(os.listdir(src)):
                    self._copy(os.path.join(src, child), os.path.join(dst, child), failed)
                shutil.copystat(src, dst, follow_symlinks=False)
                return
            self.current = name
            if os.path.islink(src):
                os.symlink(os.readlink(src), dst)
            elif not stat.S_ISREG(os.stat(src).st_mode):
                return                                 # sockets and the like are not files
            else:
                self._data(src, dst)
            self.files += 1
        except OSError as exc:
            failed.append(f"“{name}”: {exc.strerror or exc}")

    def _data(self, src: str, dst: str) -> None:
        start = self.bytes
        size = os.stat(src).st_size
        try:
            with open(src, "rb", buffering=0) as a, open(dst, "xb", buffering=0) as b:
                fast = sys.platform.startswith("linux") and hasattr(os, "copy_file_range")   # shares the blocks on btrfs
                buf = memoryview(bytearray(PIECE))
                while True:
                    self._check()
                    if fast:
                        try:
                            n = os.copy_file_range(a.fileno(), b.fileno(), PIECE * 4)
                        except OSError as exc:
                            if exc.errno in (errno.ENOSPC, errno.EIO, errno.EDQUOT):
                                raise
                            fast, n = False, -1
                        if n == 0 and b.tell() < size:       # some file systems say "0" for files they make on the fly
                            fast, n = False, -1
                        if n < 0:
                            a.seek(b.tell())
                            continue
                    else:
                        n = a.readinto(buf)
                        done = 0
                        while done < n:
                            done += b.write(buf[done:n])
                    if not n:
                        break
                    self.bytes += n
                    if SLOW:
                        time.sleep(SLOW)
            shutil.copystat(src, dst)
        except BaseException as exc:
            if not isinstance(exc, FileExistsError):
                self._remove(dst)
            self.bytes = start + (size if isinstance(exc, OSError) else 0)
            raise

    @staticmethod
    def _remove(path: str, failed: list[str] | None = None) -> None:
        try:
            if _plain_dir(path):
                shutil.rmtree(path)
            elif os.path.lexists(path):
                os.unlink(path)
        except OSError as exc:
            if failed is not None:
                failed.append(f"“{os.path.basename(path)}” was copied, but could not be removed from its old place: {exc.strerror or exc}")


def _plain_dir(path: str) -> bool:
    return os.path.isdir(path) and not os.path.islink(path) and not os.path.isjunction(path)


# ---------------------------------------------------------------- the window (you can go on working around it)

class _Bar(QWidget):
    def __init__(self, job: Job):
        super().__init__()
        self.job = job
        self.setFixedHeight(10)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(look.p.inset)
        p.drawRoundedRect(QRectF(self.rect()), 5, 5)
        p.setBrush(look.p.accent)
        p.drawRoundedRect(QRectF(0, 0, max(10.0, self.width() * self.job.fraction()), 10), 5, 5)


class CopyCard(QFrame):
    def __init__(self, layer: "CopyLayer", job: Job):
        super().__init__(layer.win)
        self.layer, self.job = layer, job
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(shadow)
        self.setFixedWidth(460)
        self._drag: QPoint | None = None
        self.moved = False
        h = look.p.hex
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)
        head = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(4)
        words.addWidget(look.SectionLabel("Nour Files  /  " + ("Move" if job.mode == "move" else "Copy")))
        self.title = QLabel()
        self.title.setFont(look.serif(21))
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        words.addWidget(self.title)
        self.where = QLabel()
        self.where.setFont(look.ui(12))
        self.where.setTextFormat(Qt.TextFormat.PlainText)
        self.where.setStyleSheet(f"color: {h['muted']};")
        words.addWidget(self.where)
        head.addLayout(words, 1)
        self.percent = QLabel()
        self.percent.setFont(look.ui(34, look.SEMI))
        self.percent.setStyleSheet(f"color: {h['text']};")
        head.addWidget(self.percent)
        lay.addLayout(head)
        self.bar = _Bar(job)
        lay.addSpacing(4)
        lay.addWidget(self.bar)
        self.problem = QLabel()
        self.problem.setFont(look.ui(12.5))
        self.problem.setTextFormat(Qt.TextFormat.PlainText)
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet(f"color: {h['danger']};")
        self.problem.hide()
        lay.addWidget(self.problem)
        self.left, self.right, self.file = QLabel(), QLabel(), QLabel()
        for x in (self.left, self.right, self.file):
            x.setFont(look.ui(12))
            x.setTextFormat(Qt.TextFormat.PlainText)
        self.file.setStyleSheet(f"color: {h['muted']};")
        row = QHBoxLayout()
        row.addWidget(self.left, 1)
        row.addWidget(self.right)
        lay.addLayout(row)
        foot = QHBoxLayout()
        foot.addWidget(self.file, 1)
        self.button = look.quiet("Stop")
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.clicked.connect(self._button)
        foot.addWidget(self.button)
        lay.addLayout(foot)
        self._mark, self._speed = (time.monotonic(), 0), 0.0
        self.refresh()

    def _button(self) -> None:
        if self.job.phase == "problem":
            self.layer.close(self.job)
        else:
            self.job.stop = True
            self.button.setEnabled(False)

    @staticmethod
    def _fit(label: QLabel, text: str, width: int) -> None:
        label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, width))

    def refresh(self) -> None:
        j = self.job
        copying = "Moving" if j.mode == "move" else "Copying"
        what = f"“{os.path.basename(j.to_copy[0])}”" if len(j.to_copy) == 1 else plural(len(j.to_copy), "item")
        title = {"done": f"{'Moved' if j.mode == 'move' else 'Copied'} {what}", "stopped": "Stopped",
                 "problem": "Not everything was " + ("moved" if j.mode == "move" else "copied")}.get(j.phase, f"{copying} {what}")
        self._fit(self.title, title, 300)
        self._fit(self.where, "to " + plat.native(j.dest), 300)
        self.percent.setText(f"{j.percent()}%")
        bad = j.phase == "problem"
        for w in (self.percent, self.bar, self.left, self.right):
            w.setVisible(not bad)
        self.problem.setVisible(bad)
        if bad:
            self.problem.setText(j.problem)
            self.file.setText("")
            self.button.setText("Close")
            self.button.setEnabled(True)
        elif j.phase == "done":
            self.left.setText(f"{fmt_size(j.total)}  ·  {plural(j.all_files, 'file')}")
            self.right.setText("Finished")
            self.file.setText("")
            self.button.setEnabled(False)
        elif j.phase == "counting":
            self.left.setText("Counting…")
        else:
            now = time.monotonic()
            if now - self._mark[0] > 0.5:
                v = (j.bytes - self._mark[1]) / (now - self._mark[0])
                self._speed = v if not self._speed else self._speed * 0.7 + v * 0.3
                self._mark = (now, j.bytes)
            of = f"  ·  file {min(j.files + 1, j.all_files):,} of {j.all_files:,}" if j.all_files > 1 else ""
            self.left.setText(f"{fmt_size(j.bytes)} of {fmt_size(j.total)}{of}")
            if self._speed > 0:
                s = (j.total - j.bytes) / self._speed
                left = f"{max(1, round(s))} s left" if s < 60 else f"{round(s / 60)} min left" if s < 3600 else f"{s / 3600:.1f} h left"
                self.right.setText(f"{fmt_size(int(self._speed))}/s  ·  {left}")
            self._fit(self.file, j.current, 320)
        self.bar.update()
        self.adjustSize()

    def mousePressEvent(self, ev):  # noqa: N802
        self._drag = ev.position().toPoint()

    def mouseMoveEvent(self, ev):  # noqa: N802
        if self._drag is not None:
            self.moved = True
            self.move(self.mapToParent(ev.position().toPoint()) - self._drag)

    def mouseReleaseEvent(self, _):  # noqa: N802
        self._drag = None


class CopyLayer:
    """The copy windows of the main window, one under the other."""

    def __init__(self, win):
        self.win = win
        self.cards: list[CopyCard] = []
        self.timer = QTimer(win)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self._tick)

    def start(self, job: Job) -> None:
        job.began = time.monotonic()
        card = CopyCard(self, job)
        self.cards.append(card)
        card.show()
        card.raise_()
        self.place()
        self.timer.start()

    def finished(self, job: Job, result) -> None:
        if isinstance(result, Exception):
            job.problem, job.phase = str(result), "problem"
        elif result["stopped"]:
            job.phase = "stopped"
        elif result["failed"]:
            n = len(result["failed"])
            job.problem, job.phase = (f"{n} could not be copied. " if n > 1 else "") + result["failed"][0], "problem"
        else:
            job.phase = "done"
        self._tick()
        if job.phase != "problem":     # a very quick copy still shows for a moment, so you see that it happened
            left = max(0.7, 1.2 - (time.monotonic() - job.began))
            QTimer.singleShot(int(left * 1000), self.win, lambda: self.close(job))

    def close(self, job: Job) -> None:
        for c in [c for c in self.cards if c.job is job]:
            self.cards.remove(c)
            c.hide()
            c.deleteLater()
        if not self.cards:
            self.timer.stop()
        self.place()

    def busy(self) -> bool:
        return any(c.job.phase in ("counting", "copying") for c in self.cards)

    def stop_all(self) -> None:
        for c in self.cards:
            c.job.stop = True

    def _tick(self) -> None:
        for c in self.cards:
            c.refresh()

    def place(self) -> None:
        cards = [c for c in self.cards if not c.moved]
        y = (self.win.height() - sum(c.height() + 10 for c in cards)) // 2
        for c in cards:
            c.move((self.win.width() - c.width()) // 2, max(8, y))
            y += c.height() + 10
