"""Eject a USB stick or another drive safely (the same as Eject.swift on the Mac). Never by force.

Linux: udisks, the way Dolphin does it: every part of the stick is written out and unmounted, then its power goes off.
Windows: the Eject command of File Explorer itself.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time

from . import ops, plat


def _run(argv: list[str], timeout: float = 60) -> tuple[bool, str]:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout,
                           env={**ops.clean_env(), "LC_ALL": "C.UTF-8"}, **plat.quiet())
    except FileNotFoundError:
        return False, f"{argv[0]} is not installed"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()


# ---------------------------------------------------------------- Linux

def _disks() -> list[dict]:
    ok, text = _run(["lsblk", "-J", "-o", "PATH,TYPE,RM,HOTPLUG,TRAN,MOUNTPOINTS"], 4)
    try:
        return json.loads(text)["blockdevices"] if ok else []
    except (ValueError, KeyError):
        return []


def _parts(dev: dict) -> list[dict]:
    """The device and everything on it (partitions, unlocked encrypted parts)."""
    return [dev] + [x for c in dev.get("children") or [] for x in _parts(c)]


def _mounts(dev: dict) -> list[str]:
    return [m for m in dev.get("mountpoints") or [] if m]


def find_disk(path: str, disks: list[dict]) -> dict | None:
    """The removable disk that is mounted at `path`; None for the PC's own disks."""
    for d in disks:
        parts = _parts(d)
        mounts = [m for p in parts for m in _mounts(p)]
        if path in mounts:
            system = any(m in ("/", "/boot", "/boot/efi", "/home", "[SWAP]") for m in mounts)
            return d if not system and (d.get("rm") or d.get("hotplug") or d.get("tran") == "usb") else None
    return None


def _linux(path: str) -> str:
    disk = find_disk(path, _disks())
    if disk is None:
        return "it is not a removable drive"
    parts = _parts(disk)
    for p in reversed(parts):
        if _mounts(p):
            ok, why = _run(["udisksctl", "unmount", "--no-user-interaction", "-b", p["path"]], 600)     # waits until all is written
            if not ok:
                return "a file on it is still open" if "busy" in why.lower() else why.splitlines()[-1] if why else "it did not answer"
    for p in parts:
        if p.get("type") == "crypt":
            owner = next((q["path"] for q in parts if p in (q.get("children") or [])), None)
            if owner:
                _run(["udisksctl", "lock", "--no-user-interaction", "-b", owner])
    _run(["udisksctl", "power-off", "--no-user-interaction", "-b", disk["path"]])      # not every drive can; it is safe already
    return ""


# ---------------------------------------------------------------- Windows

def _win_can(path: str) -> bool:
    import ctypes
    from ctypes import wintypes
    letter = path[:2].upper()
    if not re.fullmatch(r"[A-Z]:", letter) or letter == os.environ.get("SystemDrive", "C:").upper():
        return False
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    kind = k.GetDriveTypeW(ctypes.c_wchar_p(letter + "\\"))
    if kind == 2:                       # a stick or card
        return True
    if kind != 3:
        return False
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k.CreateFileW("\\\\.\\" + letter, 0, 3, None, 3, 0, None)
    if not h or h == wintypes.HANDLE(-1).value:
        return False
    try:                                # a USB hard disk says it is "fixed": ask how it is connected
        ask, answer, n = (ctypes.c_byte * 12)(), (ctypes.c_ubyte * 1024)(), wintypes.DWORD(0)
        ok = k.DeviceIoControl(h, 0x2D1400, ask, 12, answer, 1024, ctypes.byref(n), None)
        return bool(ok) and n.value >= 32 and int.from_bytes(bytes(answer[28:32]), "little") == 7      # BusTypeUsb
    finally:
        k.CloseHandle(h)


def _windows(path: str) -> str:
    letter = path[:2].upper()
    if not re.fullmatch(r"[A-Z]:", letter):
        return "it is not a removable drive"
    ok, why = _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    f"$i = (New-Object -ComObject Shell.Application).Namespace(17).ParseName('{letter}'); if (-not $i) {{ exit 1 }}; "
                    f"$i.InvokeVerb('Eject'); for ($n = 0; $n -lt 40; $n++) {{ Start-Sleep -Milliseconds 300; "
                    f"if (-not (Test-Path '{letter}\\')) {{ exit 0 }} }}; exit 2"], 90)
    return "" if ok else "a file on it is still open"


# ---------------------------------------------------------------- for the window

def can(path: str) -> bool:
    """USB sticks, cards and external disks; never the PC's own disk."""
    try:
        if plat.WIN:
            return _win_can(path)
        if ops.is_mac():      # only for testing on a Mac
            return path.startswith("/Volumes/")
        return path != "/" and find_disk(path, _disks()) is not None
    except (OSError, ValueError, AttributeError):
        return False


def eject(path: str) -> str:
    """On a background thread. Returns "" when the drive can be taken out, otherwise the reason."""
    why = ""
    for attempt in range(3):            # a thumbnail may need a moment to let go
        time.sleep(0.4 if not attempt else 1.0)
        if plat.WIN:
            return _windows(path)
        if ops.is_mac():
            ok, text = _run(["diskutil", "eject", path])
            why = "" if ok else "a file on it is still open"
        else:
            why = _linux(path)
        if not why:
            break
    return why
