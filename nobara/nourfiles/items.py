"""Files and folders as Nour Files sees them: kind, category, dates, sizes, and the places on this PC."""
from __future__ import annotations

import os
import stat
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QMimeDatabase

CATEGORIES = ["folder", "image", "pdf", "drawing", "document", "video", "audio", "archive", "app", "other"]
CATEGORY_TITLES = {
    "folder": "Folders", "image": "Images", "pdf": "PDF", "drawing": "Drawings & 3D", "document": "Documents",
    "video": "Video", "audio": "Audio", "archive": "Archives", "app": "Apps", "other": "Other",
}
CATEGORY_ICONS = {
    "folder": "folder", "image": "image", "pdf": "file-text", "drawing": "box", "document": "file-text",
    "video": "film", "audio": "audio-waveform", "archive": "archive", "app": "app-window", "other": "file",
}

IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff", "heic", "heif", "avif", "svg", "ico", "tga",
              "psd", "jfif", "pbm", "pgm", "ppm", "xpm", "jxl"}
VIDEO_EXTS = {"mp4", "mov", "m4v", "mkv", "avi", "webm", "wmv", "flv", "mpg", "mpeg", "3gp", "ts", "mts", "m2ts"}
AUDIO_EXTS = {"mp3", "m4a", "aac", "wav", "flac", "ogg", "opus", "wma", "aiff", "aif", "alac"}
DRAWING_EXTS = {"dwg", "dxf", "dwf", "dwfx", "rvt", "rfa", "rte", "rft", "skp", "3dm", "ifc", "nwd", "nwc", "nwf", "max",
                "fbx", "obj", "3ds", "blend", "c4d", "dgn", "pln", "stl", "usdz", "usd", "gh", "ma", "mb", "lcf", "vrscene"}
DOCUMENT_EXTS = {"doc", "docx", "pages", "txt", "rtf", "md", "xls", "xlsx", "xlsm", "numbers", "csv", "ppt", "pptx", "key",
                 "odt", "ods", "odp", "html", "htm", "json", "xml", "log", "ini", "conf", "yaml", "yml", "py", "sh"}
ARCHIVE_EXTS = {"zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "zst", "tbz2", "txz", "iso", "dmg", "cab"}
APP_EXTS = {"appimage", "desktop", "run", "flatpakref", "rpm", "deb", "exe", "msi"}
TEXT_EXTS = {"txt", "md", "csv", "log", "json", "xml", "html", "htm", "ini", "conf", "yaml", "yml", "py", "sh", "js",
             "css", "ts", "c", "h", "cpp", "swift", "kt", "java", "sql", "toml", "srt", "tex", "rtf", "desktop"}

FRIENDLY = {
    "jpg": "JPEG image", "jpeg": "JPEG image", "jfif": "JPEG image", "png": "PNG image", "gif": "GIF image",
    "webp": "WebP image", "tif": "TIFF image", "tiff": "TIFF image", "heic": "HEIC image", "heif": "HEIF image",
    "bmp": "BMP image", "svg": "SVG drawing", "psd": "Photoshop image", "avif": "AVIF image",
    "pdf": "PDF document", "dwg": "AutoCAD drawing", "dxf": "DXF drawing", "dwf": "Design web format",
    "rvt": "Revit project", "rfa": "Revit family", "rte": "Revit template", "rft": "Revit family template",
    "skp": "SketchUp model", "3dm": "Rhino model", "ifc": "IFC model", "nwd": "Navisworks model", "nwc": "Navisworks cache",
    "max": "3ds Max scene", "fbx": "FBX model", "obj": "OBJ model", "blend": "Blender scene", "stl": "STL model",
    "doc": "Word document", "docx": "Word document", "xls": "Excel workbook", "xlsx": "Excel workbook",
    "xlsm": "Excel workbook", "ppt": "PowerPoint presentation", "pptx": "PowerPoint presentation",
    "odt": "Text document", "ods": "Spreadsheet", "odp": "Presentation", "txt": "Plain text", "md": "Markdown text",
    "csv": "CSV table", "rtf": "Rich text", "zip": "Zip archive", "rar": "RAR archive", "7z": "7-Zip archive",
    "tar": "Tar archive", "gz": "Gzip archive", "tgz": "Tar archive (gzip)", "xz": "XZ archive", "iso": "Disc image",
    "mp4": "MPEG-4 video", "mov": "QuickTime movie", "mkv": "Matroska video", "avi": "AVI video", "webm": "WebM video",
    "mp3": "MP3 audio", "m4a": "AAC audio", "wav": "WAV audio", "flac": "FLAC audio", "ogg": "Ogg audio",
    "appimage": "AppImage app", "desktop": "App launcher", "run": "Installer", "rpm": "RPM package",
    "exe": "Windows program", "msi": "Windows installer", "json": "JSON text", "html": "Web page", "xml": "XML text",
}

_mime = QMimeDatabase()


def ext_of(name: str) -> str:
    base = name.lower()
    if base.endswith(".tar.gz"):
        return "tgz"
    if base.endswith((".tar.xz", ".tar.bz2", ".tar.zst")):
        return "tar"
    _, dot, ext = base.rpartition(".")
    return ext if dot and _ else ""


def category_of(ext: str, is_dir: bool, path: str = "") -> str:
    if is_dir:
        return "folder"
    if ext == "pdf":
        return "pdf"
    for cat, exts in (("drawing", DRAWING_EXTS), ("archive", ARCHIVE_EXTS), ("image", IMAGE_EXTS),
                      ("video", VIDEO_EXTS), ("audio", AUDIO_EXTS), ("document", DOCUMENT_EXTS), ("app", APP_EXTS)):
        if ext in exts:
            return cat
    if path:
        name = _mime.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension).name()
        for prefix, cat in (("image/", "image"), ("video/", "video"), ("audio/", "audio"), ("text/", "document")):
            if name.startswith(prefix):
                return cat
    return "other"


def friendly_kind(ext: str, is_dir: bool, path: str = "") -> str:
    if is_dir:
        return "Folder"
    if ext in FRIENDLY:
        return FRIENDLY[ext]
    if path:
        mt = _mime.mimeTypeForFile(path, QMimeDatabase.MatchMode.MatchExtension)
        if mt.isValid() and not mt.isDefault():
            comment = mt.comment()
            if comment:
                return comment[0].upper() + comment[1:]
    return f"{ext.upper()} file" if ext else "Document"


@dataclass
class Item:
    path: str
    name: str
    is_dir: bool
    size: int | None
    modified: float | None
    created: float | None
    ext: str
    category: str
    kind: str
    hidden: bool = False
    link: bool = False

    @property
    def parent(self) -> str:
        return os.path.dirname(self.path)


def make_item(path: str, entry: os.DirEntry | None = None) -> Item | None:
    try:
        st = entry.stat() if entry is not None else os.stat(path)
    except OSError:
        try:
            st = os.lstat(path)  # broken link
        except OSError:
            return None
    name = os.path.basename(path.rstrip("/")) or path
    is_dir = stat.S_ISDIR(st.st_mode)
    ext = "" if is_dir else ext_of(name)
    created = getattr(st, "st_birthtime", None)
    link = entry.is_symlink() if entry is not None else os.path.islink(path)
    return Item(path=path, name=name, is_dir=is_dir, size=None if is_dir else st.st_size, modified=st.st_mtime,
                created=created, ext=ext, category=category_of(ext, is_dir, path), kind=friendly_kind(ext, is_dir, path),
                hidden=name.startswith("."), link=link)


def list_folder(folder: str, show_hidden: bool = False) -> list[Item]:
    out: list[Item] = []
    try:
        with os.scandir(folder) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                item = make_item(entry.path, entry)
                if item is not None:
                    out.append(item)
    except OSError:
        pass
    return out


def fold(text: str) -> str:
    """Lower case without accents, so 'cafe' finds 'Café'."""
    norm = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def type_rank(name: str, query: str) -> int | None:
    """Type to find: 0 = starts with, 1 = a word starts with, 2 = contains, 3 = the letters in that order, None = no."""
    n, q = fold(name), fold(query)
    if not q:
        return None
    if n.startswith(q):
        return 0
    i = n.find(q)
    found = i >= 0
    while i > 0:
        if not n[i - 1].isalnum():
            return 1
        i = n.find(q, i + 1)
    if found:
        return 2
    it = iter(n)
    return 3 if all(ch in it for ch in q) else None


def natural_key(name: str):
    import re
    return [int(part) if part.isdigit() else fold(part) for part in re.split(r"(\d+)", name)]


def sort_items(items: list[Item], key: str, descending: bool) -> list[Item]:
    def k(it: Item):
        if key == "kind":
            return (it.kind.casefold(), natural_key(it.name))
        if key == "modified":
            return (it.modified or 0, natural_key(it.name))
        if key == "created":
            return (it.created or it.modified or 0, natural_key(it.name))
        if key == "size":
            return (it.size if it.size is not None else -1, natural_key(it.name))
        return natural_key(it.name)
    ordered = sorted(items, key=k, reverse=descending)
    if key == "name":  # folders first, like the Mac version
        ordered.sort(key=lambda it: 0 if it.is_dir else 1)
    return ordered


def date_group(ts: float | None) -> tuple[int, str]:
    if not ts:
        return 9, "Earlier"
    now = datetime.now()
    d = datetime.fromtimestamp(ts)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if d >= today:
        return 0, "Today"
    if d >= today - timedelta(days=1):
        return 1, "Yesterday"
    if d >= today - timedelta(days=7):
        return 2, "Previous 7 days"
    if d >= today - timedelta(days=30):
        return 3, "Previous 30 days"
    if d.year == now.year:
        return 4, "Earlier this year"
    return 5 + (now.year - d.year), str(d.year)


# ---------------------------------------------------------------- formatting

def fmt_size(n: int | None) -> str:
    if n is None:
        return "—"
    if n < 1000:
        return f"{n} bytes" if n != 1 else "1 byte"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1000.0
        if n < 1000 or unit == "TB":
            return f"{n:.1f} {unit}".replace(".0 ", " ") if n < 100 else f"{n:.0f} {unit}"
    return ""


def fmt_date(ts: float | None, with_time: bool = False) -> str:
    if not ts:
        return "—"
    d = datetime.fromtimestamp(ts)
    return d.strftime("%Y-%m-%d  %H:%M") if with_time else d.strftime("%Y-%m-%d")


def today_stamp() -> str:
    return time.strftime("%Y.%m.%d")


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


# ---------------------------------------------------------------- places on this PC

@dataclass
class Place:
    title: str
    path: str
    icon: str


def _user_dirs() -> dict[str, str]:
    """XDG user folders (Desktop, Documents…) from ~/.config/user-dirs.dirs."""
    out: dict[str, str] = {}
    f = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "user-dirs.dirs"
    try:
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("XDG_") and "=" in line:
                key, value = line.split("=", 1)
                value = value.strip().strip('"').replace("$HOME", str(Path.home()))
                out[key[4:-4]] = value
    except OSError:
        pass
    return out


def trash_dir() -> str:
    """The desktop Trash files folder (FreeDesktop XDG Trash spec)."""
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return str(base / "Trash" / "files")


def places() -> list[Place]:
    home = str(Path.home())
    dirs = _user_dirs()
    out = [Place("Home", home, "house")]
    for key, title, icon, fallback in (("DESKTOP", "Desktop", "monitor", "Desktop"),
                                       ("DOCUMENTS", "Documents", "file-text", "Documents"),
                                       ("DOWNLOAD", "Downloads", "download", "Downloads")):
        path = dirs.get(key) or os.path.join(home, fallback)
        if os.path.isdir(path) and path != home:
            out.append(Place(title, path, icon))
    for cloud in sorted(Path(home).glob("OneDrive*")) + [Path(home) / "Nextcloud", Path(home) / "Dropbox"]:
        if cloud.is_dir():
            title = cloud.name.replace("OneDrive-", "OneDrive · ").replace("OneDrive - ", "OneDrive · ")
            out.append(Place(title, str(cloud), "cloud"))
    for key, title, icon, fallback in (("PICTURES", "Pictures", "images", "Pictures"),
                                       ("VIDEOS", "Videos", "film", "Videos"),
                                       ("MUSIC", "Music", "audio-waveform", "Music")):
        path = dirs.get(key) or os.path.join(home, fallback)
        if os.path.isdir(path) and path != home:
            out.append(Place(title, path, icon))
    out.append(Place("Trash", trash_dir(), "trash"))
    return out


def drives() -> list[Place]:
    """Mounted drives: USB disks, other partitions (/run/media/<user>, /media, /mnt)."""
    out: list[Place] = []
    seen = set()
    try:
        with open("/proc/mounts", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mount = parts[1].replace("\\040", " ")
                if mount.startswith(("/run/media/", "/media/", "/mnt/")) and mount not in seen:
                    seen.add(mount)
                    out.append(Place(os.path.basename(mount) or mount, mount, "hard-drive"))
    except OSError:
        if os.path.isdir("/Volumes"):  # running on a Mac for testing
            for name in sorted(os.listdir("/Volumes")):
                path = os.path.join("/Volumes", name)
                if not os.path.islink(path):
                    out.append(Place(name, path, "hard-drive"))
    out.insert(0, Place("This PC", "/", "hard-drive"))
    return out


def crumbs(path: str) -> list[tuple[str, str]]:
    """Breadcrumb parts: (title, path). The home folder shows as 'Home', Trash as 'Trash'."""
    tdir = trash_dir()
    if path == tdir or path.startswith(tdir + "/"):
        parts: list[tuple[str, str]] = [("Trash", tdir)]
        rest = path[len(tdir):].strip("/")
        current = tdir
        for piece in [x for x in rest.split("/") if x]:
            current = f"{current}/{piece}"
            parts.append((piece, current))
        return parts
    home = str(Path.home())
    parts = []
    if path == home or path.startswith(home + "/"):
        parts.append(("Home", home))
        rest = path[len(home):].strip("/")
        current = home
    else:
        parts.append(("This PC", "/"))
        rest = path.strip("/")
        current = ""
    for piece in [x for x in rest.split("/") if x]:
        current = f"{current}/{piece}"
        parts.append((piece, current))
    return parts


def same_device(a: str, b: str) -> bool:
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def is_inside(child: str, parent: str) -> bool:
    child, parent = os.path.abspath(child), os.path.abspath(parent)
    return child == parent or child.startswith(parent.rstrip("/") + "/")
