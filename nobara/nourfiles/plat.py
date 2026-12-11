"""What differs between Nobara (Linux), Windows and a Mac running the tests: paths, names, folders.

On Windows Nour Files keeps every path with forward slashes ("C:/Users/Alaa/Documents"), the way Qt writes them,
so the same comparisons work on all systems. `native()` turns a path back into "C:\\Users\\…" for showing and copying.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"

FILE_MANAGER = "File Explorer" if WIN else "Finder" if MAC else "Dolphin"
TRASH = "Recycle Bin" if WIN else "Trash"
EDITION = "Windows edition" if WIN else "Nobara OS edition"

_HIDDEN = 0x2 | 0x4   # FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM


def norm(path: str) -> str:
    """Windows: forward slashes, and "C:" becomes "C:/". Elsewhere: unchanged."""
    if not WIN or not path:
        return path
    path = path.replace("\\", "/")
    if len(path) == 2 and path[1] == ":":
        path += "/"
    return path


def native(path: str) -> str:
    """The path as the system writes it (backslashes on Windows)."""
    return path.replace("/", "\\") if WIN and path else path


def is_root(path: str) -> bool:
    """The top of a drive: "/" on Linux, "C:/" or "//server/share" on Windows."""
    if not WIN:
        return path == "/"
    p = norm(path)
    if len(p) == 3 and p[1:] == ":/":
        return True
    return p.startswith("//") and p.rstrip("/").count("/") <= 3


def parent(path: str) -> str:
    """The enclosing folder; at the top of a drive it stays where it is."""
    if is_root(path):
        return path
    up = os.path.dirname(path.rstrip("/"))
    if WIN:
        return norm(up) or path
    return up or "/"


def name_of(path: str) -> str:
    """The last part of a path; for the top of a drive, the drive ("C:")."""
    name = os.path.basename(path.rstrip("/"))
    if name:
        return name
    if WIN and path:
        p = norm(path).rstrip("/")
        return p if len(p) == 2 else p.lstrip("/").replace("/", " › ")
    return ""


def same(a: str, b: str) -> bool:
    """Same path? (Windows ignores upper/lower case.)"""
    if WIN:
        return norm(a).rstrip("/").casefold() == norm(b).rstrip("/").casefold()
    return a.rstrip("/") == b.rstrip("/")


def inside(child: str, folder: str) -> bool:
    """Is child the folder itself or anywhere below it?"""
    if not child or not folder:
        return False
    child, folder = norm(os.path.abspath(child)), norm(os.path.abspath(folder))
    if WIN:
        child, folder = child.casefold(), folder.casefold()
    if child.rstrip("/") == folder.rstrip("/"):
        return True
    return child.startswith(folder if folder.endswith("/") else folder + "/")


def hidden(name: str, st: os.stat_result | None = None) -> bool:
    """Hidden the system's way: a leading dot, and on Windows the hidden/system mark (desktop.ini, AppData…)."""
    if name.startswith("."):
        return True
    if WIN and st is not None:
        return bool(getattr(st, "st_file_attributes", 0) & _HIDDEN)
    return False


def _override() -> Path | None:
    """NOUR_FILES_HOME keeps settings, caches and wallpapers in one folder (the self-test uses it)."""
    value = os.environ.get("NOUR_FILES_HOME")
    return Path(value) if value else None


def config_dir() -> Path:
    """Settings, favorites and folder colours."""
    o = _override()
    if o:
        return o / "config"
    if WIN:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Nour Files"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nour-files"


def data_dir() -> Path:
    """Things Nour Files makes for this PC (the wallpaper copy)."""
    o = _override()
    if o:
        return o / "data"
    if WIN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Nour Files"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nour-files"


def cache_dir() -> Path:
    o = _override()
    if o:
        return o / "cache"
    if WIN:
        return data_dir() / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nour-files"


def config_label() -> str:
    """Where settings live, written for a person."""
    if WIN:
        return native(str(config_dir()))
    return "~/.config/nour-files"


def quiet() -> dict:
    """subprocess arguments: on Windows a helper program never flashes a black console window."""
    if WIN:
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}
