"""Search by name in a folder and its subfolders, in all favorites, or across the whole PC (in the background)."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .items import Item, fold, make_item

SKIP_DIRS = {"node_modules", ".git", ".cache", "__pycache__", ".Trash", ".local", ".var", "proc", "sys", "dev", "run",
             "snap", ".npm", ".cargo", ".rustup", "site-packages", ".venv", "venv", "lost+found"}
LIMIT = 3000


def matches(name: str, words: list[str]) -> bool:
    n = fold(name)
    return all(w in n for w in words)


class Searcher(QObject):
    batch = Signal(int, list)       # search number, items
    finished = Signal(int, bool)    # search number, stopped at the limit

    def __init__(self):
        super().__init__()
        self.serial = 0
        self._stop = threading.Event()

    def cancel(self) -> None:
        self.serial += 1
        self._stop.set()

    def start(self, text: str, roots: list[str], include_roots: bool = False, show_hidden: bool = False) -> int:
        self.cancel()
        self._stop = threading.Event()
        serial = self.serial
        words = [fold(w) for w in text.split() if w]
        stop = self._stop
        threading.Thread(target=self._walk, args=(serial, words, roots, include_roots, show_hidden, stop),
                         daemon=True).start()
        return serial

    def _walk(self, serial, words, roots, include_roots, show_hidden, stop):
        found: list[Item] = []
        count = 0
        last = time.monotonic()
        seen: set[str] = set()
        limited = False
        for root in roots:
            if stop.is_set():
                return
            if include_roots and matches(os.path.basename(root.rstrip("/")), words) and root not in seen:
                it = make_item(root)
                if it:
                    seen.add(root)
                    found.append(it)
                    count += 1
            if not os.path.isdir(root):
                continue
            for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
                if stop.is_set():
                    return
                dirnames[:] = [d for d in dirnames if (show_hidden or not d.startswith(".")) and d not in SKIP_DIRS
                               and not os.path.islink(os.path.join(dirpath, d))]
                for name in dirnames + filenames:
                    if not show_hidden and name.startswith("."):
                        continue
                    if matches(name, words):
                        full = os.path.join(dirpath, name)
                        if full in seen:
                            continue
                        seen.add(full)
                        it = make_item(full)
                        if it:
                            found.append(it)
                            count += 1
                if found and time.monotonic() - last > 0.25:
                    self.batch.emit(serial, found)
                    found = []
                    last = time.monotonic()
                if count >= LIMIT:
                    limited = True
                    break
            if limited:
                break
        if not stop.is_set():
            if found:
                self.batch.emit(serial, found)
            self.finished.emit(serial, limited)


def computer_roots() -> list[str]:
    roots = [str(Path.home())]
    for base in ("/run/media", "/media", "/mnt"):
        if os.path.isdir(base):
            roots.append(base)
    return roots
