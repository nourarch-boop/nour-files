"""Notices drives that are connected or removed (USB sticks, disks, network drives), so the sidebar follows by itself."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from . import items


class DriveWatch(QObject):
    """Looks every two seconds in the background: a slow or sleeping drive never holds up the window."""
    changed = Signal(object)      # the new list of drives

    def __init__(self, known: list, every: float = 2.0, parent=None):
        super().__init__(parent)
        self._known = [(d.path, d.title) for d in known]
        self._every = every
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.wait(self._every):
            try:
                now = items.drives()
            except Exception:
                continue
            key = [(d.path, d.title) for d in now]
            if key != self._known and not self._stop.is_set():
                self._known = key
                try:
                    self.changed.emit(now)
                except RuntimeError:      # the window is already gone
                    return

    def seen(self, now: list) -> None:
        """The window already knows about this list (a drive it ejected itself)."""
        self._known = [(d.path, d.title) for d in now]

    def stop(self) -> None:
        self._stop.set()
