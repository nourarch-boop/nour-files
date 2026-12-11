"""Open and Open With… on Linux: the installed apps (.desktop files), the default app per file type, launching.
On Windows the same functions come from winapps.py (see the end of this file)."""
from __future__ import annotations

import configparser
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QMimeDatabase
from PySide6.QtGui import QIcon

from .ops import clean_env

_mime_db = QMimeDatabase()


@dataclass
class App:
    id: str                     # e.g. org.kde.okular.desktop
    name: str
    exec: str
    icon: str = ""
    mimetypes: list[str] = field(default_factory=list)
    path: str = ""
    terminal: bool = False


def data_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dirs = [home]
    for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(Path(d))
    for extra in (Path.home() / ".local/share/flatpak/exports/share", Path("/var/lib/flatpak/exports/share")):
        if extra not in dirs:
            dirs.append(extra)
    return dirs


def config_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    out = [home]
    for d in (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"):
        if d:
            out.append(Path(d))
    return out


def _parse(path: Path, app_id: str) -> App | None:
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return None
    if not cp.has_section("Desktop Entry"):
        return None
    e = cp["Desktop Entry"]
    if e.get("Type", "Application") != "Application" or e.get("Hidden", "false").lower() == "true":
        return None
    exec_line = e.get("Exec", "")
    if not exec_line:
        return None
    try_exec = e.get("TryExec", "")
    if try_exec and not (os.path.isabs(try_exec) and os.access(try_exec, os.X_OK)) and not shutil.which(try_exec):
        return None
    mimes = [m for m in e.get("MimeType", "").split(";") if m]
    app = App(id=app_id, name=e.get("Name", app_id.removesuffix(".desktop")), exec=exec_line, icon=e.get("Icon", ""),
              mimetypes=mimes, path=str(path), terminal=e.get("Terminal", "false").lower() == "true")
    app.no_display = e.get("NoDisplay", "false").lower() == "true"  # type: ignore[attr-defined]
    return app


_cache: dict[str, App] | None = None


def all_apps(refresh: bool = False) -> dict[str, App]:
    """Every app on this PC, by desktop id; the user's own folder wins over the system one."""
    global _cache
    if _cache is not None and not refresh:
        return _cache
    apps: dict[str, App] = {}
    for base in data_dirs():
        folder = base / "applications"
        if not folder.is_dir():
            continue
        for path in folder.rglob("*.desktop"):
            app_id = str(path.relative_to(folder)).replace("/", "-")
            if app_id in apps:
                continue
            app = _parse(path, app_id)
            if app is not None:
                apps[app_id] = app
            else:
                apps.setdefault(app_id, None)  # a hidden copy hides the system one
    _cache = {k: v for k, v in apps.items() if v is not None and k != "nour-files.desktop"}
    return _cache


def mime_of(path: str) -> str:
    return _mime_db.mimeTypeForFile(path).name()


def mime_family(mime: str) -> list[str]:
    mt = _mime_db.mimeTypeForName(mime)
    family = [mime] + list(mt.aliases()) + list(mt.allAncestors()) if mt.isValid() else [mime]
    return [m for m in family if m != "application/octet-stream"] or [mime]


def _mimeapps_files() -> list[Path]:
    desktops = [d.lower() for d in (os.environ.get("XDG_CURRENT_DESKTOP") or "").split(":") if d]
    out = []
    for d in config_dirs():
        out += [d / f"{x}-mimeapps.list" for x in desktops] + [d / "mimeapps.list"]
    for d in data_dirs():
        out += [d / "applications" / f"{x}-mimeapps.list" for x in desktops] + [d / "applications" / "mimeapps.list"]
    return out


def _read_mimeapps() -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, list[str]]]:
    defaults: dict[str, list[str]] = {}
    added: dict[str, list[str]] = {}
    removed: dict[str, list[str]] = {}
    for f in _mimeapps_files():
        if not f.is_file():
            continue
        cp = configparser.RawConfigParser(strict=False, interpolation=None)
        cp.optionxform = str
        try:
            cp.read(f, encoding="utf-8")
        except (configparser.Error, UnicodeDecodeError):
            continue
        for section, target in (("Default Applications", defaults), ("Added Associations", added),
                                ("Removed Associations", removed)):
            if cp.has_section(section):
                for mime, value in cp[section].items():
                    target.setdefault(mime, []).extend(x for x in value.split(";") if x)
    return defaults, added, removed


def default_app(path: str) -> App | None:
    apps = all_apps()
    defaults, _, _ = _read_mimeapps()
    for mime in mime_family(mime_of(path)):
        for app_id in defaults.get(mime, []):
            if app_id in apps:
                return apps[app_id]
    exe = shutil.which("xdg-mime")
    if exe:
        try:
            r = subprocess.run([exe, "query", "default", mime_of(path)], capture_output=True, text=True, timeout=3,
                               env=clean_env())
            app_id = r.stdout.strip()
            if app_id in apps:
                return apps[app_id]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def apps_for(path: str, include_default: bool = True) -> list[App]:
    """Apps that say they open this kind of file: the default first, then A–Z."""
    apps = all_apps()
    family = mime_family(mime_of(path))
    _, added, removed = _read_mimeapps()
    blocked = {a for m in family for a in removed.get(m, [])}
    chosen: dict[str, App] = {}
    for mime in family:
        for app_id in added.get(mime, []):
            if app_id in apps and app_id not in blocked:
                chosen[app_id] = apps[app_id]
    for app in apps.values():
        if app.id not in blocked and any(m in app.mimetypes for m in family):
            chosen[app.id] = app
    ordered = sorted(chosen.values(), key=lambda a: a.name.casefold())
    if include_default:
        d = default_app(path)
        if d is not None:
            ordered = [d] + [a for a in ordered if a.id != d.id]
    return ordered


def every_app() -> list[App]:
    return sorted((a for a in all_apps().values() if not getattr(a, "no_display", False)), key=lambda a: a.name.casefold())


def app_icon(app: App) -> QIcon:
    if app.icon:
        if os.path.isabs(app.icon) and os.path.exists(app.icon):
            return QIcon(app.icon)
        ic = QIcon.fromTheme(app.icon)
        if not ic.isNull():
            return ic
        for base in data_dirs():
            for sub in ("icons/hicolor/256x256/apps", "icons/hicolor/128x128/apps", "icons/hicolor/scalable/apps",
                        "icons/hicolor/48x48/apps", "pixmaps"):
                for ext in (".png", ".svg", ".xpm"):
                    f = base / sub / (app.icon + ext)
                    if f.exists():
                        return QIcon(str(f))
    return QIcon()


def setup_icon_theme() -> None:
    """Use the desktop's icon theme (Breeze on KDE) for app icons."""
    theme = ""
    kdeglobals = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kdeglobals"
    try:
        cp = configparser.RawConfigParser(strict=False, interpolation=None)
        cp.read(kdeglobals, encoding="utf-8")
        theme = cp.get("Icons", "Theme", fallback="")
    except (configparser.Error, UnicodeDecodeError):
        pass
    paths = [str(d / "icons") for d in data_dirs()] + [str(Path.home() / ".icons"), "/usr/share/pixmaps"]
    QIcon.setThemeSearchPaths([p for p in paths if os.path.isdir(p)] + QIcon.themeSearchPaths())
    for name in (theme, "breeze", "breeze-dark", "Adwaita", "hicolor"):
        if name and any(os.path.isdir(os.path.join(p, name)) for p in QIcon.themeSearchPaths()):
            QIcon.setThemeName(name)
            break
    QIcon.setFallbackThemeName("hicolor")


# ---------------------------------------------------------------- launching

def _argv(app: App, paths: list[str]) -> list[list[str]]:
    """The command line(s) from the Exec key with its %f %F %u %U field codes."""
    try:
        parts = shlex.split(app.exec)
    except ValueError:
        parts = app.exec.split()
    uris = [Path(p).as_uri() for p in paths]
    single = None
    out: list[str] = []
    for part in parts:
        if part in ("%F", "%U"):
            out.extend(paths if part == "%F" else uris)
        elif part in ("%f", "%u"):
            single = part
            out.append(part)
        elif part == "%i":
            if app.icon:
                out += ["--icon", app.icon]
        elif part == "%c":
            out.append(app.name)
        elif part == "%k":
            out.append(app.path)
        elif part in ("%d", "%D", "%n", "%N", "%v", "%m"):
            continue
        else:
            out.append(part.replace("%%", "%"))
    if single:  # one process per file
        runs = []
        for path, uri in zip(paths, uris):
            runs.append([path if x == "%f" else uri if x == "%u" else x for x in out])
        return runs or [[x for x in out if x not in ("%f", "%u")]]
    if not any(x in parts for x in ("%F", "%U")) and paths:
        out += paths
    return [out]


def launch(app: App, paths: list[str]) -> None:
    env = clean_env()
    for argv in _argv(app, paths):
        if app.terminal:
            term = shutil.which("konsole") or shutil.which("gnome-terminal") or shutil.which("xterm")
            if term:
                argv = [term, "-e", *argv]
        subprocess.Popen(argv, env=env, cwd=str(Path.home()), start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_default(paths: list[str]) -> None:
    env = clean_env()
    opener = ["open"] if sys.platform == "darwin" else [shutil.which("xdg-open") or "xdg-open"]
    for path in paths:
        subprocess.Popen(opener + [path], env=env, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def set_default(app: App, path: str) -> bool:
    """From now on this kind of file opens with this app, in Dolphin and everywhere (mimeapps.list)."""
    mime = mime_of(path)
    exe = shutil.which("xdg-mime")
    if exe:
        try:
            r = subprocess.run([exe, "default", app.id, mime], capture_output=True, timeout=5, env=clean_env())
            if r.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    f = config_dirs()[0] / "mimeapps.list"
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(f, encoding="utf-8")
        if not cp.has_section("Default Applications"):
            cp.add_section("Default Applications")
        cp.set("Default Applications", mime, app.id + ";")
        if not cp.has_section("Added Associations"):
            cp.add_section("Added Associations")
        current = [x for x in cp.get("Added Associations", mime, fallback="").split(";") if x and x != app.id]
        cp.set("Added Associations", mime, ";".join([app.id] + current) + ";")
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "w", encoding="utf-8") as fh:
            cp.write(fh, space_around_delimiters=False)
        return True
    except (OSError, configparser.Error):
        return False


def reveal(paths: list[str]) -> None:
    """Show the files selected in the desktop's file manager (Dolphin)."""
    env = clean_env()
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", *paths[:1]], env=env)
        return
    uris = [Path(p).as_uri() for p in paths]
    sender = shutil.which("dbus-send")
    if sender and uris:
        r = subprocess.run([sender, "--session", "--dest=org.freedesktop.FileManager1", "--type=method_call",
                            "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                            "array:string:" + ",".join(uris), "string:"], capture_output=True, env=env, timeout=5)
        if r.returncode == 0:
            return
    folder = paths[0] if paths and os.path.isdir(paths[0]) else os.path.dirname(paths[0]) if paths else str(Path.home())
    open_default([folder])


# ---------------------------------------------------------------- desktop wallpaper

WALLPAPER_EXTS = {"jpg", "jpeg", "png", "webp", "bmp", "gif", "tif", "tiff", "jxl", "avif", "heic", "heif"}


def can_wallpaper(path: str) -> bool:
    return os.path.isfile(path) and os.path.splitext(path)[1].lstrip(".").lower() in WALLPAPER_EXTS


def wallpaper_folder() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nour-files" / "wallpapers"


def set_wallpaper(path: str) -> str:
    """Put the photo on the desktop (every screen). Nour Files keeps its own copy, so moving, renaming or deleting
    the original later never blanks the desktop. Returns the desktop's name; raises OSError when it can't."""
    folder = wallpaper_folder()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{time.strftime('%Y.%m.%d_%H.%M.%S')} {os.path.basename(path)}"
    shutil.copy2(path, target)
    try:
        how = _apply_wallpaper(str(target))
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    for old in folder.iterdir():  # older copies are no longer shown anywhere
        if old != target and old.is_file():
            old.unlink(missing_ok=True)
    return how


def _run_ok(argv: list[str]) -> bool:
    try:
        return subprocess.run(argv, capture_output=True, timeout=20, env=clean_env()).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _apply_wallpaper(target: str) -> str:
    uri = Path(target).as_uri()
    exe = shutil.which("plasma-apply-wallpaperimage")          # KDE Plasma's own tool (all screens)
    if exe and _run_ok([exe, target]):
        return "KDE Plasma"
    script = ("var all = desktops(); for (var i = 0; i < all.length; i++) { var d = all[i]; "
              "d.wallpaperPlugin = 'org.kde.image'; d.currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General']; "
              f"d.writeConfig('Image', {json.dumps(uri)}); }}")
    for name in ("qdbus6", "qdbus-qt6", "qdbus"):
        exe = shutil.which(name)
        if exe and _run_ok([exe, "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", script]):
            return "KDE Plasma"
    exe = shutil.which("dbus-send")
    if exe and _run_ok([exe, "--session", "--type=method_call", "--dest=org.kde.plasmashell", "/PlasmaShell",
                        "org.kde.PlasmaShell.evaluateScript", "string:" + script]):
        return "KDE Plasma"
    exe = shutil.which("gsettings")                             # GNOME and its cousins
    if exe and _run_ok([exe, "set", "org.gnome.desktop.background", "picture-uri", uri]):
        _run_ok([exe, "set", "org.gnome.desktop.background", "picture-uri-dark", uri])
        return "GNOME"
    raise OSError("this desktop does not let apps change the wallpaper")


# ---------------------------------------------------------------- Windows

def windows_open_with(path: str) -> bool:
    """Only on Windows: its own Open with box."""
    return False


def open_folder(folder: str) -> None:
    open_default([folder])


if sys.platform == "win32":   # the same names, done the Windows way (registry, File Explorer, Recycle Bin)
    from .winapps import (_apply_wallpaper, _argv, all_apps, app_icon, apps_for, default_app,  # noqa: F401,F811
                          empty_recycle_bin, every_app, launch, mime_of, open_default, open_folder, open_recycle_bin,
                          recycle_bin_count, reveal, set_default, setup_icon_theme, wallpaper_folder,
                          windows_open_with)
