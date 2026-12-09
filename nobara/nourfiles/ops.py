"""Doing things to files: move / copy (with undo), trash, unzip (zip, rar, 7z…), zip, one PDF, clipboard."""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import re
import struct
import shutil
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from PySide6.QtCore import QByteArray, QFile, QMimeData, QObject, QRunnable, QThreadPool, QUrl, Signal

from . import plat
from .items import ext_of, is_inside, same_device

JUNK = {".DS_Store", "Thumbs.db", "desktop.ini", "__MACOSX", "._.DS_Store"}


def sanitize(name: str) -> str:
    name = name.strip().replace("/", "-").replace("\0", "")
    if plat.WIN:   # characters Windows does not allow in names, and no dot or space at the end
        name = re.sub(r'[\\:*?"<>|]', "-", name).rstrip(". ")
    return name


def unique_path(folder: str, name: str) -> str:
    """'Report.pdf' → 'Report 2.pdf' when the name is taken (same rule as the Mac version)."""
    candidate = plat.norm(os.path.join(folder, name))
    if not os.path.lexists(candidate):
        return candidate
    base, ext = os.path.splitext(name)
    if base.endswith(".tar"):
        base, ext = base[:-4], ".tar" + ext
    n = 2
    while True:
        candidate = plat.norm(os.path.join(folder, f"{base} {n}{ext}"))
        if not os.path.lexists(candidate):
            return candidate
        n += 1


# ---------------------------------------------------------------- background work

class _Emitter(QObject):
    finished = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn, args, emitter):
        super().__init__()
        self.fn, self.args, self.emitter = fn, args, emitter

    def run(self):
        try:
            result = self.fn(*self.args)
        except Exception as exc:  # reported in the status line
            result = exc
        self.emitter.finished.emit(result)


class Background(QObject):
    """Runs slow file work off the window's thread and calls back on it."""

    def __init__(self):
        super().__init__()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(2)
        self._alive: set = set()

    def run(self, fn, *args, done=None) -> None:
        emitter = _Emitter()
        self._alive.add(emitter)

        def finish(result, em=emitter):
            self._alive.discard(em)
            if done:
                done(result)
        emitter.finished.connect(finish)
        self.pool.start(_Task(fn, args, emitter))

    def wait(self, ms: int = 30000) -> None:
        self.pool.waitForDone(ms)


# ---------------------------------------------------------------- move / copy

def transfer(sources: list[str], dest: str, mode: str = "auto") -> dict:
    """mode: move | copy | auto (same drive = move, other drive = copy, like the Mac's Finder rule)."""
    moved, copied, failed = [], [], []
    for src in sources:
        target = unique_path(dest, os.path.basename(src.rstrip("/")))
        try:
            same = same_device(os.path.dirname(src) or "/", dest)
            if mode == "move" or (mode == "auto" and same):
                if same:
                    os.rename(src, target)
                else:
                    shutil.move(src, target)
                moved.append((src, target))
            else:
                if os.path.isdir(src) and not os.path.islink(src):
                    shutil.copytree(src, target, symlinks=True)
                else:
                    shutil.copy2(src, target, follow_symlinks=False)
                copied.append(target)
        except OSError as exc:
            failed.append(f"{os.path.basename(src)}: {exc.strerror or exc}")
    return {"moved": moved, "copied": copied, "failed": failed, "dest": dest}


def check_targets(sources: list[str], dest: str) -> tuple[list[str], str]:
    """Drop the sources that can't go into dest; return (valid, reason when none are valid)."""
    valid = []
    reason = ""
    for s in sources:
        s = plat.norm(os.path.abspath(s))
        if plat.same(s, os.path.abspath(dest)) or is_inside(dest, s):
            reason = "A folder can't go inside itself"
        elif plat.same(os.path.dirname(s), os.path.abspath(dest)):
            reason = f"Already in “{plat.name_of(dest)}”"
        else:
            valid.append(s)
    return valid, reason


def undo_moves(pairs: list[tuple[str, str]]) -> dict:
    back, failed = [], []
    for original, now in reversed(pairs):
        try:
            if os.path.lexists(original):
                raise FileExistsError(f"“{os.path.basename(original)}” is there again")
            os.makedirs(os.path.dirname(original), exist_ok=True)
            shutil.move(now, original)
            back.append((now, original))
        except OSError as exc:
            failed.append(str(exc))
    return {"back": back, "failed": failed}


# ---------------------------------------------------------------- rename in a series

def series_plan(paths: list[str], base: str, start: int, pad: bool) -> list[tuple[str, str]]:
    """'Lobby 1.jpg', 'Lobby 2.png' … in the given order; each keeps its own type."""
    base = sanitize(base)
    if not base or not paths:
        return []
    digits = len(str(start + len(paths) - 1))
    plan = []
    for i, path in enumerate(paths):
        n = start + i
        number = str(n).zfill(digits) if pad else str(n)
        ext = "" if os.path.isdir(path) else os.path.splitext(path)[1]
        plan.append((path, plat.norm(os.path.join(os.path.dirname(path), f"{base} {number}{ext}"))))
    return plan


def series_clash(plan: list[tuple[str, str]]) -> str | None:
    """A new name already used by a file that is not being renamed (it would be overwritten)."""
    key = (lambda p: os.path.abspath(p).casefold()) if plat.WIN else os.path.abspath
    moving = {key(a) for a, _ in plan}
    targets = [key(b) for _, b in plan]
    if len(set(targets)) != len(targets):
        return os.path.basename(targets[0])
    for _, b in plan:
        if os.path.lexists(b) and key(b) not in moving:
            return os.path.basename(b)
    return None


def suggested_series_name(paths: list[str]) -> str:
    """What the names share ('IMG_2034', 'IMG_2051' → 'IMG'), else the folder's name."""
    stems = [os.path.basename(p) if os.path.isdir(p) else os.path.splitext(os.path.basename(p))[0] for p in paths]
    prefix = os.path.commonprefix([s.lower() for s in stems]) if stems else ""
    prefix = stems[0][:len(prefix)] if stems else ""
    trimmed = prefix.strip("0123456789 _-.(#")
    if len(trimmed) >= 2:
        return trimmed
    folder = os.path.basename(os.path.dirname(paths[0])) if paths else ""
    return folder or "Series"


def move_two_phase(plan: list[tuple[str, str]]) -> dict:
    """Rename several items at once: each first goes to a hidden temporary name, so names can be swapped or
    shifted (1→2, 2→3…) without one file overwriting another. Returns done pairs and the steps taken."""
    staged, failed = [], []
    for src, dst in plan:
        temp = os.path.join(os.path.dirname(src), f".nour-rename-{uuid.uuid4().hex[:8]}-{os.path.basename(src)}")
        try:
            os.rename(src, temp)
            staged.append((src, temp, dst))
        except OSError as exc:
            failed.append(f"{os.path.basename(src)}: {exc.strerror or exc}")
    done, steps = [], []
    for src, temp, dst in staged:
        try:
            if os.path.lexists(dst):
                raise FileExistsError(f"“{os.path.basename(dst)}” is taken")
            os.rename(temp, dst)
            done.append((src, dst))
            steps.append((src, temp, dst))
        except OSError as exc:
            try:
                os.rename(temp, src)
            except OSError:
                pass
            failed.append(f"{os.path.basename(src)}: {exc.strerror or exc}")
    return {"done": done, "steps": steps, "failed": failed}


# ---------------------------------------------------------------- trash

def trash(paths: list[str]) -> dict:
    done, failed = [], []
    for path in paths:
        f = QFile(path)
        if f.moveToTrash():
            done.append((path, plat.norm(f.fileName())))
        else:
            failed.append(os.path.basename(path))
    return {"trashed": done, "failed": failed}


def put_back(pairs: list[tuple[str, str]]) -> dict:
    """Undo Move to Trash: the file goes back, and its note in the Trash folder is removed."""
    result = undo_moves(pairs)
    for _, trashed in pairs:
        if plat.WIN:      # Recycle Bin: "$R…" is the item, "$I…" beside it is its note
            name = os.path.basename(trashed)
            info = Path(os.path.dirname(trashed)) / ("$I" + name[2:]) if name.startswith("$R") else None
            try:
                if info is not None and info.exists() and not os.path.lexists(trashed):
                    info.unlink()
            except OSError:
                pass
            continue
        info = Path(trashed).parent.parent / "info" / (Path(trashed).name + ".trashinfo")
        try:
            if info.exists() and not os.path.lexists(trashed):
                info.unlink()
        except OSError:
            pass
    return result


# ---------------------------------------------------------------- clipboard

KDE_CUT = "application/x-kde-cutselection"
GNOME_FILES = "x-special/gnome-copied-files"
WIN_EFFECT = 'application/x-qt-windows-mime;value="Preferred DropEffect"'   # File Explorer: 2 = cut, 5 = copy


def clipboard_data(paths: list[str], cut: bool) -> QMimeData:
    """Files on the clipboard the way Dolphin and GNOME Files read them (cut = move)."""
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(p) for p in paths])
    data.setText("\n".join(plat.native(p) for p in paths))
    if plat.WIN:
        data.setData(WIN_EFFECT, QByteArray(struct.pack("<I", 2 if cut else 5)))
        return data
    data.setData(KDE_CUT, QByteArray(b"1" if cut else b"0"))
    uris = "\n".join(QUrl.fromLocalFile(p).toString(QUrl.ComponentFormattingOption.FullyEncoded) for p in paths)
    data.setData(GNOME_FILES, QByteArray((("cut" if cut else "copy") + "\n" + uris).encode()))
    return data


def clipboard_files(data: QMimeData | None) -> tuple[list[str], bool]:
    """(paths, is_cut) from whatever is on the clipboard."""
    if data is None:
        return [], False
    paths = [plat.norm(u.toLocalFile()) for u in data.urls() if u.isLocalFile()]
    cut = False
    if data.hasFormat(WIN_EFFECT):
        raw = bytes(data.data(WIN_EFFECT))
        effect = struct.unpack("<I", raw[:4])[0] if len(raw) >= 4 else 0
        cut = bool(effect & 2) and not effect & 1
    elif data.hasFormat(KDE_CUT):
        cut = bytes(data.data(KDE_CUT)).strip() == b"1"
    elif data.hasFormat(GNOME_FILES):
        cut = bytes(data.data(GNOME_FILES)).startswith(b"cut")
    if not paths and data.hasText():
        for line in data.text().splitlines():
            line = line.strip()
            if line.startswith("file://"):
                line = QUrl(line).toLocalFile()
            windows_path = plat.WIN and (re.match(r"^[A-Za-z]:[\\\\/]", line) or line.startswith("\\\\"))
            if (line.startswith("/") or windows_path) and os.path.exists(line):
                paths.append(plat.norm(line))
    return [p for p in paths if os.path.exists(p)], cut


# ---------------------------------------------------------------- unzip

ARCHIVES = {"zip", "rar", "7z", "tar", "tgz", "gz", "bz2", "xz", "zst", "tbz2", "txz", "cab", "iso"}


def can_unzip(path: str) -> bool:
    return os.path.isfile(path) and ext_of(os.path.basename(path)) in ARCHIVES


def archive_base(path: str) -> str:
    name = os.path.basename(path)
    low = name.lower()
    for suffix in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst"):
        if low.endswith(suffix):
            return name[: -len(suffix)]
    base, _ = os.path.splitext(name)
    return base or name


def _zip_name(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if not info.flag_bits & 0x800:
        try:
            name = name.encode("cp437").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return name


def _safe_join(root: str, member: str) -> str | None:
    member = member.replace("\\", "/")
    parts = [x for x in member.split("/") if x not in ("", ".")]
    if not parts or any(x == ".." for x in parts) or member.startswith("/"):
        return None
    if any(x in JUNK for x in parts) or parts[-1].startswith("._"):
        return None
    return os.path.join(root, *parts)


def _extract_zip(archive: str, work: str) -> None:
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.flag_bits & 0x1:
                raise PermissionError("This archive is locked with a password")
            target = _safe_join(work, _zip_name(info))
            if target is None:
                continue
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            mode = (info.external_attr >> 16) & 0o777
            if mode:
                os.chmod(target, mode | 0o600)
            try:
                stamp = time.mktime(info.date_time + (0, 0, -1))
                os.utime(target, (stamp, stamp))
            except (OverflowError, ValueError, OSError):
                pass


class _Libarchive:
    """The system's libarchive (it reads rar, rar5, 7z, tar…; Nobara has it as part of rpm and Ark)."""
    OK, EOF, WARN = 0, 1, -20
    IFMT, IFREG, IFDIR = 0o170000, 0o100000, 0o040000

    def __init__(self):
        lib = None
        names = [ctypes.util.find_library("archive"), "libarchive.so.13", "libarchive.so", "/usr/lib/libarchive.2.dylib"]
        if plat.WIN:
            names = ["archiveint.dll", "archive.dll", "libarchive.dll"]
        for name in names:
            if not name:
                continue
            try:
                lib = ctypes.CDLL(name)
                break
            except OSError:
                continue
        if lib is None:
            raise FileNotFoundError("libarchive")
        c = ctypes
        lib.archive_read_new.restype = c.c_void_p
        for fn in ("archive_read_support_filter_all", "archive_read_support_format_all", "archive_read_data_skip",
                   "archive_read_free"):
            getattr(lib, fn).argtypes = [c.c_void_p]
            getattr(lib, fn).restype = c.c_int
        lib.archive_read_open_filename.argtypes = [c.c_void_p, c.c_char_p, c.c_size_t]
        lib.archive_read_open_filename.restype = c.c_int
        self.wide = plat.WIN and hasattr(lib, "archive_read_open_filename_w")
        if self.wide:   # Windows: names with Arabic letters need the wide-character calls
            lib.archive_read_open_filename_w.argtypes = [c.c_void_p, c.c_wchar_p, c.c_size_t]
            lib.archive_read_open_filename_w.restype = c.c_int
            if hasattr(lib, "archive_entry_pathname_w"):
                lib.archive_entry_pathname_w.argtypes = [c.c_void_p]
                lib.archive_entry_pathname_w.restype = c.c_wchar_p
            else:
                self.wide_names = False
        lib.archive_read_next_header.argtypes = [c.c_void_p, c.POINTER(c.c_void_p)]
        lib.archive_read_next_header.restype = c.c_int
        lib.archive_read_data.argtypes = [c.c_void_p, c.c_void_p, c.c_size_t]
        lib.archive_read_data.restype = c.c_ssize_t
        lib.archive_error_string.argtypes = [c.c_void_p]
        lib.archive_error_string.restype = c.c_char_p
        lib.archive_entry_pathname.argtypes = [c.c_void_p]
        lib.archive_entry_pathname.restype = c.c_char_p
        self.utf8 = hasattr(lib, "archive_entry_pathname_utf8")
        if self.utf8:
            lib.archive_entry_pathname_utf8.argtypes = [c.c_void_p]
            lib.archive_entry_pathname_utf8.restype = c.c_char_p
        lib.archive_entry_filetype.argtypes = [c.c_void_p]
        lib.archive_entry_filetype.restype = c.c_uint
        lib.archive_entry_size.argtypes = [c.c_void_p]
        lib.archive_entry_size.restype = c.c_int64
        lib.archive_entry_mtime.argtypes = [c.c_void_p]
        lib.archive_entry_mtime.restype = c.c_int64   # time_t is 64-bit; c_long is 32-bit on Windows
        self.has_encrypted = hasattr(lib, "archive_entry_is_encrypted")
        if self.has_encrypted:
            lib.archive_entry_is_encrypted.argtypes = [c.c_void_p]
            lib.archive_entry_is_encrypted.restype = c.c_int
        self.lib = lib

    def _open(self, path: str):
        a = self.lib.archive_read_new()
        self.lib.archive_read_support_filter_all(a)
        self.lib.archive_read_support_format_all(a)
        if self.wide:
            opened = self.lib.archive_read_open_filename_w(a, plat.native(path), 1 << 16)
        else:
            opened = self.lib.archive_read_open_filename(a, os.fsencode(path), 1 << 16)
        if opened != self.OK:
            msg = self._err(a)
            self.lib.archive_read_free(a)
            raise OSError(msg or "Could not open the archive")
        return a

    def _err(self, a) -> str:
        e = self.lib.archive_error_string(a)
        return e.decode("utf-8", "replace") if e else ""

    def _name(self, entry) -> str:
        if self.wide and getattr(self, "wide_names", True):
            value = self.lib.archive_entry_pathname_w(entry)
            if value:
                return value
        raw = self.lib.archive_entry_pathname_utf8(entry) if self.utf8 else None
        if raw is None:
            raw = self.lib.archive_entry_pathname(entry)
        return raw.decode("utf-8", "replace") if raw else ""

    def entries(self, path: str, limit: int = 100000):
        a = self._open(path)
        entry = ctypes.c_void_p()
        try:
            while len_ok(limit):
                r = self.lib.archive_read_next_header(a, ctypes.byref(entry))
                if r == self.EOF:
                    break
                if r < self.WARN:
                    raise OSError(self._err(a) or "The archive is damaged")
                kind = self.lib.archive_entry_filetype(entry) & self.IFMT
                yield self._name(entry), kind == self.IFDIR, self.lib.archive_entry_size(entry)
                self.lib.archive_read_data_skip(a)
                limit -= 1
        finally:
            self.lib.archive_read_free(a)

    def extract(self, path: str, work: str) -> None:
        a = self._open(path)
        entry = ctypes.c_void_p()
        buf = ctypes.create_string_buffer(1 << 20)
        try:
            while True:
                r = self.lib.archive_read_next_header(a, ctypes.byref(entry))
                if r == self.EOF:
                    break
                if r < self.WARN:
                    raise OSError(self._err(a) or "The archive is damaged")
                if self.has_encrypted and self.lib.archive_entry_is_encrypted(entry):
                    raise PermissionError("This archive is locked with a password")
                kind = self.lib.archive_entry_filetype(entry) & self.IFMT
                target = _safe_join(work, self._name(entry))
                if target is None or kind not in (self.IFREG, self.IFDIR):
                    self.lib.archive_read_data_skip(a)
                    continue
                if kind == self.IFDIR:
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as out:
                    while True:
                        n = self.lib.archive_read_data(a, buf, len(buf))
                        if n == 0:
                            break
                        if n < 0:
                            msg = self._err(a)
                            if "passphrase" in msg.lower() or "encrypt" in msg.lower():
                                raise PermissionError("This archive is locked with a password")
                            raise OSError(msg or "The archive is damaged")
                        out.write(buf.raw[:n])
                stamp = self.lib.archive_entry_mtime(entry)
                if stamp > 0:
                    try:
                        os.utime(target, (stamp, stamp))
                    except OSError:
                        pass
        finally:
            self.lib.archive_read_free(a)


def len_ok(limit: int) -> bool:
    return limit > 0


_libarchive: _Libarchive | None = None


def libarchive() -> _Libarchive:
    global _libarchive
    if _libarchive is None:
        _libarchive = _Libarchive()
    return _libarchive


def unzip(archive: str) -> str:
    """Unpack next to the archive into a folder with the archive's name; returns that folder."""
    parent = plat.norm(os.path.dirname(archive))
    base = archive_base(archive)
    work = plat.norm(os.path.join(parent, f".nour-unzip-{uuid.uuid4().hex[:8]}"))
    os.makedirs(work)
    try:
        is_zip = ext_of(os.path.basename(archive)) == "zip" and zipfile.is_zipfile(archive)
        if is_zip:
            try:
                _extract_zip(archive, work)
            except NotImplementedError:  # a compression Python can't read (e.g. deflate64): libarchive can
                shutil.rmtree(work)
                os.makedirs(work)
                libarchive().extract(archive, work)
        else:
            try:
                libarchive().extract(archive, work)
            except FileNotFoundError:
                _extract_with_tool(archive, work)
        inside = [n for n in os.listdir(work) if n not in JUNK]
        final = unique_path(parent, base)
        if len(inside) == 1 and os.path.isdir(os.path.join(work, inside[0])):
            os.rename(os.path.join(work, inside[0]), final)   # a single inner folder is not nested again
            shutil.rmtree(work, ignore_errors=True)
        else:
            os.rename(work, final)
        return final
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def _extract_with_tool(archive: str, work: str) -> None:
    import subprocess
    tools = [("bsdtar", ["-xf", archive, "-C", work]), ("7z", ["x", "-y", f"-o{work}", archive]),
             ("unrar", ["x", "-o+", archive, work + "/"])]
    if plat.WIN:   # Windows 10/11 bring tar.exe (bsdtar)
        system_tar = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")
        tools.insert(0, (system_tar if os.path.exists(system_tar) else "tar",
                         ["-xf", plat.native(archive), "-C", plat.native(work)]))
    for tool, args in tools:
        exe = tool if os.path.isabs(tool) else shutil.which(tool)
        if exe:
            r = subprocess.run([exe, *args], capture_output=True, text=True, env=clean_env(), **plat.quiet())
            if r.returncode == 0:
                return
            raise OSError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout) else "Could not unzip")
    raise OSError("This PC has no unpacker for this kind of archive (install libarchive)")


def archive_contents(path: str, limit: int = 400) -> dict:
    """What is inside, for the preview: count, total size, first names, folder it will make."""
    names: list[tuple[str, bool, int]] = []
    try:
        if ext_of(os.path.basename(path)) == "zip" and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                for info in zf.infolist():
                    names.append((_zip_name(info), info.is_dir(), info.file_size))
        else:
            for row in libarchive().entries(path, 100000):
                names.append(row)
    except Exception as exc:
        return {"error": str(exc) or "Could not read the archive"}
    files = [n for n in names if not n[1] and not any(part in JUNK for part in n[0].split("/"))]
    tops = sorted({n[0].strip("/").split("/")[0] for n in names if n[0].strip("/")} - JUNK)
    return {"files": len(files), "size": sum(n[2] for n in files if n[2] and n[2] > 0),
            "names": [n[0] for n in files[:limit]], "tops": tops, "folder": archive_base(path)}


# ---------------------------------------------------------------- zip

def compress(paths: list[str], dest_zip: str) -> str:
    """One item → 'Name.zip', several → 'Archive.zip' (chosen by the caller). Names are stored as UTF-8."""
    folder = os.path.dirname(dest_zip)
    part = os.path.join(folder, f".{os.path.basename(dest_zip)}.{uuid.uuid4().hex[:6]}.part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in paths:
                root = os.path.dirname(path.rstrip("/"))
                if os.path.isdir(path) and not os.path.islink(path):
                    for dirpath, dirnames, filenames in os.walk(path):
                        dirnames[:] = sorted(d for d in dirnames if d not in JUNK)
                        rel_dir = os.path.relpath(dirpath, root)
                        if not filenames and not dirnames:
                            zf.writestr(zipfile.ZipInfo(rel_dir + "/"), b"")
                        for name in sorted(filenames):
                            if name in JUNK or name.startswith("._"):
                                continue
                            full = os.path.join(dirpath, name)
                            if os.path.islink(full) and not os.path.exists(full):
                                continue
                            zf.write(full, os.path.join(rel_dir, name))
                else:
                    zf.write(path, os.path.relpath(path, root))
        os.replace(part, dest_zip)
        return dest_zip
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- one PDF

A3_LONG = 420 / 25.4 * 72  # points


def can_combine(path: str) -> bool:
    from .thumbs import qt_readable
    from .items import IMAGE_EXTS
    ext = ext_of(os.path.basename(path))
    return ext == "pdf" or (ext in IMAGE_EXTS and ext in qt_readable() and ext != "svg")


def combine_pdf(paths: list[str], dest: str) -> dict:
    """PDF pages and photos into one PDF, in the given order; each photo is a page in its own shape, long side A3."""
    import pymupdf
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImageReader, QImageIOHandler
    out = pymupdf.open()
    skipped = []
    for path in paths:
        ext = ext_of(os.path.basename(path))
        try:
            if ext == "pdf":
                with pymupdf.open(path) as src:
                    out.insert_pdf(src)
                continue
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            turned = reader.transformation() not in (QImageIOHandler.Transformation.TransformationNone,)
            if turned and reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90:
                size = size.transposed()
            if not size.isValid():
                skipped.append(os.path.basename(path))
                continue
            w, h = size.width(), size.height()
            scale = A3_LONG / max(w, h)
            page = out.new_page(width=w * scale, height=h * scale)
            if ext in ("jpg", "jpeg", "png") and not turned:
                page.insert_image(page.rect, filename=path)
            else:
                img = reader.read()
                if img.isNull():
                    skipped.append(os.path.basename(path))
                    out.delete_page(-1)
                    continue
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                img.save(buf, "JPG" if not img.hasAlphaChannel() else "PNG", 92)
                page.insert_image(page.rect, stream=bytes(buf.data()))
        except Exception:
            skipped.append(os.path.basename(path))
    if out.page_count == 0:
        out.close()
        raise OSError("Nothing to put in the PDF")
    part = dest + ".part"
    out.save(part, garbage=3, deflate=True)
    pages = out.page_count
    out.close()
    os.replace(part, dest)
    return {"dest": dest, "pages": pages, "skipped": skipped}


# ---------------------------------------------------------------- helpers

def clean_env() -> dict:
    """Environment for programs we start: without our own Python / Qt settings."""
    env = dict(os.environ)
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONNOUSERSITE", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH",
                "LD_LIBRARY_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM"):
        env.pop(key, None)
    for key in list(env):
        if key.startswith("NOUR_FILES_ORIG_"):
            original = env.pop(key)
            if original:
                env[key[len("NOUR_FILES_ORIG_"):]] = original
    return env


def folder_size(path: str, limit_seconds: float = 4.0) -> tuple[int, int, bool]:
    """(bytes, files, complete) — stops after a few seconds on very big folders."""
    total = files = 0
    start = time.monotonic()
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            try:
                total += os.lstat(os.path.join(dirpath, name)).st_size
                files += 1
            except OSError:
                pass
        if time.monotonic() - start > limit_seconds:
            return total, files, False
    return total, files, True


def is_mac() -> bool:
    return sys.platform == "darwin"


def temp_dir() -> str:
    return tempfile.gettempdir()
