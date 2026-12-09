"""Open and Open With… on Windows: the apps Windows lists for a file type, launching, File Explorer, the Recycle Bin
and the desktop wallpaper. apps.py takes these in place of its Linux versions when it runs on Windows.

App ids are what Windows itself uses: a ProgID ("Acrobat.Document.DC", "AppX43hnxtbyyps62jhe9sqpdzxn1790zetc" for
Photos) or "Applications\\<program>.exe". Opening goes through ShellExecuteEx with that id, so Store apps open too.
Windows does not let other apps change its default apps (only you can, in its own Open with box), so "Always open
with" is kept by Nour Files, and the Windows box is one click away for making it the default everywhere.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import winreg
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QIcon

from . import plat
from .apps import App

HKCR = winreg.HKEY_CLASSES_ROOT
HKCU = winreg.HKEY_CURRENT_USER
FILE_EXTS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts"

_shlwapi = ctypes.windll.shlwapi
_shell32 = ctypes.windll.shell32
_AssocQueryStringW = _shlwapi.AssocQueryStringW
_AssocQueryStringW.argtypes = [ctypes.c_uint, ctypes.c_uint, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPWSTR,
                               ctypes.POINTER(wintypes.DWORD)]
_AssocQueryStringW.restype = ctypes.c_long

ASSOCF_NOTRUNCATE = 0x20
ASSOCF_REMAPRUNDLL = 0x80
ASSOCF_INIT_IGNOREUNKNOWN = 0x400
ASSOCF_OPEN_BYEXENAME = 0x2
ASSOCSTR_COMMAND = 1
ASSOCSTR_EXECUTABLE = 2
ASSOCSTR_FRIENDLYAPPNAME = 4

SEE_MASK_CLASSNAME = 0x1
SEE_MASK_NOASYNC = 0x100
SEE_MASK_FLAG_NO_UI = 0x400
SW_SHOWNORMAL = 1


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


_shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
_shell32.ShellExecuteExW.restype = wintypes.BOOL


class OPENASINFO(ctypes.Structure):
    _fields_ = [("pcszFile", wintypes.LPCWSTR), ("pcszClass", wintypes.LPCWSTR), ("oaifInFlags", ctypes.c_int)]


OAIF_ALLOW_REGISTRATION = 0x1
OAIF_REGISTER_EXT = 0x2
OAIF_EXEC = 0x4


# ---------------------------------------------------------------- the registry

def _assoc(what: int, key: str, flags: int = 0, verb: str | None = "open") -> str:
    size = wintypes.DWORD(2048)
    buf = ctypes.create_unicode_buffer(size.value)
    hr = _AssocQueryStringW(flags | ASSOCF_NOTRUNCATE | ASSOCF_INIT_IGNOREUNKNOWN, what, key, verb, buf,
                            ctypes.byref(size))
    return buf.value if hr == 0 else ""


def _open(root, sub: str):
    try:
        return winreg.OpenKey(root, sub)
    except OSError:
        return None


def _value(root, sub: str, name: str = "") -> str:
    k = _open(root, sub)
    if k is None:
        return ""
    try:
        value, _ = winreg.QueryValueEx(k, name)
        return value if isinstance(value, str) else ""
    except OSError:
        return ""
    finally:
        winreg.CloseKey(k)


def _value_names(root, sub: str) -> list[tuple[str, object]]:
    k = _open(root, sub)
    if k is None:
        return []
    out = []
    try:
        i = 0
        while True:
            try:
                name, data, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            out.append((name, data))
            i += 1
    finally:
        winreg.CloseKey(k)
    return out


def _subkeys(root, sub: str) -> list[str]:
    k = _open(root, sub)
    if k is None:
        return []
    out = []
    try:
        i = 0
        while True:
            try:
                out.append(winreg.EnumKey(k, i))
            except OSError:
                break
            i += 1
    finally:
        winreg.CloseKey(k)
    return out


def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lower()


# ---------------------------------------------------------------- apps

_cache: dict[str, App | None] = {}


def _exe_id(exe_name: str) -> str:
    return "Applications\\" + exe_name


def _make(app_id: str) -> App | None:
    """An App for a ProgID or "Applications\\x.exe", if Windows can open files with it."""
    if app_id in _cache:
        return _cache[app_id]
    app = None
    if app_id.lower().startswith("applications\\"):
        exe_name = app_id.split("\\", 1)[1]
        name = _assoc(ASSOCSTR_FRIENDLYAPPNAME, exe_name, ASSOCF_OPEN_BYEXENAME)
        exe = _assoc(ASSOCSTR_EXECUTABLE, exe_name, ASSOCF_OPEN_BYEXENAME)
        command = _assoc(ASSOCSTR_COMMAND, exe_name, ASSOCF_OPEN_BYEXENAME)
        no_open_with = any(n == "NoOpenWith" for n, _ in _value_names(HKCR, app_id))
        if command and not no_open_with and (not exe or os.path.exists(exe)):
            app = App(id=app_id, name=name or os.path.splitext(exe_name)[0], exec=command, path=exe)
    else:
        name = _assoc(ASSOCSTR_FRIENDLYAPPNAME, app_id)
        command = _assoc(ASSOCSTR_COMMAND, app_id)
        delegate = _value(HKCR, app_id + r"\shell\open\command", "DelegateExecute")
        exe = _assoc(ASSOCSTR_EXECUTABLE, app_id, ASSOCF_REMAPRUNDLL)
        if name and (command or delegate or _subkeys(HKCR, app_id + r"\shell")):
            app = App(id=app_id, name=name, exec=command, path=exe if exe and os.path.isfile(exe) else "")
    _cache[app_id] = app
    return app


class _Apps(dict):
    """all_apps(): the apps met so far, and any id asked for by name (looked up in the registry then)."""

    def get(self, key, default=None):  # noqa: D401
        if not key:
            return default
        app = _make(key)
        return app if app is not None else default


_apps = _Apps()


def all_apps(refresh: bool = False) -> dict[str, App]:
    if refresh:
        _cache.clear()
    return _apps


def mime_of(path: str) -> str:
    from .apps import _mime_db
    return _mime_db.mimeTypeForFile(path).name()


def _default_id(ext: str) -> str:
    for choice in (r"\UserChoiceLatest", r"\UserChoice"):   # Windows 11 24H2 writes UserChoiceLatest
        chosen = _value(HKCU, FILE_EXTS + "\\" + ext + choice, "ProgId")
        if chosen:
            return chosen
    return _value(HKCR, ext)


def default_app(path: str) -> App | None:
    ext = _ext(path)
    if not ext:
        return None
    app_id = _default_id(ext)
    if app_id:
        app = _make(app_id)
        if app is not None:
            return app
    # e.g. a type only "SystemFileAssociations" knows: ask Windows for the program
    exe = _assoc(ASSOCSTR_EXECUTABLE, ext)
    if exe and os.path.isfile(exe):
        return _make(_exe_id(os.path.basename(exe)))
    return None


def _candidate_ids(ext: str) -> list[str]:
    ids: list[str] = []
    ids += [n for n, _ in _value_names(HKCR, ext + r"\OpenWithProgids") if n]
    ids += [n for n, _ in _value_names(HKCU, FILE_EXTS + "\\" + ext + r"\OpenWithProgids") if n]
    for n, data in _value_names(HKCU, FILE_EXTS + "\\" + ext + r"\OpenWithList"):
        if n != "MRUList" and isinstance(data, str) and data.lower().endswith(".exe"):
            ids.append(_exe_id(data))
    ids += [_exe_id(k) for k in _subkeys(HKCR, ext + r"\OpenWithList") if k.lower().endswith(".exe")]
    ids += [_exe_id(k) for k in _subkeys(HKCR, "SystemFileAssociations\\" + ext + r"\OpenWithList")
            if k.lower().endswith(".exe")]
    perceived = _value(HKCR, ext, "PerceivedType")
    if perceived:
        ids += [_exe_id(k) for k in _subkeys(HKCR, "SystemFileAssociations\\" + perceived + r"\OpenWithList")
                if k.lower().endswith(".exe")]
    return ids


def apps_for(path: str, include_default: bool = True) -> list[App]:
    """The apps Windows lists for this kind of file: the default first, then A–Z."""
    ext = _ext(path)
    if not ext:
        return []
    found: dict[str, App] = {}
    for app_id in _candidate_ids(ext):
        app = _make(app_id)
        if app is None:
            continue
        key = (app.path or app.name).casefold()
        found.setdefault(key, app)
    ordered = sorted(found.values(), key=lambda a: a.name.casefold())
    if include_default:
        d = default_app(path)
        if d is not None:
            ordered = [d] + [a for a in ordered if (a.path or a.name).casefold() != (d.path or d.name).casefold()]
    return ordered


_every: list[App] | None = None


def every_app() -> list[App]:
    """Every program that has registered itself to open files (HKEY_CLASSES_ROOT\\Applications)."""
    global _every
    if _every is None:
        found: dict[str, App] = {}
        for exe_name in _subkeys(HKCR, "Applications"):
            if not exe_name.lower().endswith(".exe"):
                continue
            app = _make(_exe_id(exe_name))
            if app is not None and app.path:
                found.setdefault(app.path.casefold(), app)
        _every = sorted(found.values(), key=lambda a: a.name.casefold())
    return _every


def app_icon(app: App) -> QIcon:
    if app.path and os.path.isfile(app.path):
        from PySide6.QtWidgets import QFileIconProvider
        return QFileIconProvider().icon(QFileInfo(app.path))
    return QIcon()


def setup_icon_theme() -> None:
    """Windows has no icon themes; programs bring their own icons."""


# ---------------------------------------------------------------- launching

def _shell_open(path: str, app_id: str | None = None, verb: str | None = "open") -> bool:
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = SEE_MASK_NOASYNC | (SEE_MASK_CLASSNAME if app_id else 0)
    info.lpVerb = verb
    info.lpFile = plat.native(path)
    info.lpDirectory = plat.native(os.path.dirname(path)) if os.path.isfile(path) else None
    info.nShow = SW_SHOWNORMAL
    info.lpClass = app_id
    return bool(_shell32.ShellExecuteExW(ctypes.byref(info)))


def launch(app: App, paths: list[str]) -> None:
    for path in paths:
        if not _shell_open(path, app.id):
            _shell_open(path)


def open_default(paths: list[str]) -> None:
    for path in paths:
        try:
            os.startfile(plat.native(path))
        except OSError:
            _shell_open(path)


def set_default(app: App, path: str) -> bool:
    """Windows keeps the choice of default apps for you alone: Nour Files remembers it for itself (False)."""
    return False


def windows_open_with(path: str) -> bool:
    """Windows' own "Open with" box (it has "Always use this app"), for the default in File Explorer too."""
    info = OPENASINFO(plat.native(path), None, OAIF_ALLOW_REGISTRATION | OAIF_REGISTER_EXT | OAIF_EXEC)
    try:
        return _shell32.SHOpenWithDialog(None, ctypes.byref(info)) == 0
    except (OSError, AttributeError):
        subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", plat.native(path)], **plat.quiet())
        return True


def reveal(paths: list[str]) -> None:
    """Show the file selected in File Explorer."""
    if not paths:
        return
    target = plat.native(paths[0])
    if os.path.isdir(paths[0]) and len(paths) == 1 and plat.is_root(paths[0]):
        subprocess.Popen(["explorer.exe", target])
        return
    subprocess.Popen(f'explorer.exe /select,"{target}"')


def open_folder(folder: str) -> None:
    subprocess.Popen(["explorer.exe", plat.native(folder)])


# ---------------------------------------------------------------- Recycle Bin

class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]


def recycle_bin_count() -> int:
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    try:
        if _shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
            return int(info.i64NumItems)
    except (OSError, AttributeError):
        pass
    return 0


def open_recycle_bin() -> None:
    subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"])


def empty_recycle_bin(hwnd: int | None = None) -> bool:
    """Windows asks "Are you sure…?" itself, and plays its sound."""
    try:
        return _shell32.SHEmptyRecycleBinW(hwnd, None, 0) == 0
    except (OSError, AttributeError):
        return False


# ---------------------------------------------------------------- desktop wallpaper

def wallpaper_folder() -> Path:
    return plat.data_dir() / "wallpapers"


SPI_SETDESKWALLPAPER = 0x14
SPIF_UPDATEINIFILE = 0x1
SPIF_SENDCHANGE = 0x2


def _apply_wallpaper(target: str) -> str:
    """Windows shows JPEG, PNG and BMP; other photos are turned into a JPEG first."""
    if os.path.splitext(target)[1].lower() not in (".jpg", ".jpeg", ".png", ".bmp"):
        from PySide6.QtGui import QImageReader
        reader = QImageReader(target)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            raise OSError("this photo can't be read")
        jpg = os.path.splitext(target)[0] + ".jpg"
        if not img.save(jpg, "JPG", 95):
            raise OSError("could not prepare the photo")
        os.remove(target)
        target = jpg
    fake = os.environ.get("NOUR_FILES_FAKE_WALLPAPER")   # the self-test never changes the real desktop
    if fake:
        Path(fake).write_text(target, encoding="utf-8")
        return "Windows"
    ok = ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, plat.native(target),
                                                     SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
    if not ok:
        raise OSError("Windows did not accept the picture")
    return "Windows"


def _argv(app: App, paths: list[str]) -> list[list[str]]:
    """For the self-test: what would run (the app's own command line with the file)."""
    return [[app.exec.replace("%1", p)] for p in paths]


__all__ = ["all_apps", "default_app", "apps_for", "every_app", "app_icon", "setup_icon_theme", "launch",
           "open_default", "set_default", "reveal", "wallpaper_folder", "_apply_wallpaper", "windows_open_with",
           "open_folder", "recycle_bin_count", "open_recycle_bin", "empty_recycle_bin", "mime_of", "_argv"]
