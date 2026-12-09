#!/usr/bin/env python3
"""Build Nour-Files-V<x>-Windows-x64-Full-Setup.exe: one file that carries everything Nour Files needs on Windows.

Inside: the app (the same code as the Nobara version, nobara/nourfiles), its own Python 3.12 (python.org's
embeddable build) and the Windows builds of PySide6, PyMuPDF and ffmpeg (imageio-ffmpeg, for video thumbnails).
Installing needs no internet, no Python on the PC and no administrator rights; it installs for the Windows account
that runs it and supports /S (quiet) for IT.

Runs on macOS, Linux or Windows; needs makensis (NSIS 3) and, the first time, internet to fetch Python and the
libraries (kept in --cache, every file checked against its known SHA-256).

    python3 windows/build-windows-full.py [--out DIR] [--cache DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP_SRC = ROOT / "nobara"
VERSION = re.search(r'^VERSION = "(.+)"', (APP_SRC / "nourfiles" / "__init__.py").read_text(encoding="utf-8"),
                    re.M).group(1)
OUTPUT_NAME = f"Nour-Files-V{VERSION}-Windows-x64-Full-Setup.exe"

PYTHON_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
PYTHON_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"

# The same library versions the Nobara version runs and is tested with; pinned with their PyPI sha256.
REQUIREMENTS = ["PySide6-Essentials==6.12.0", "PySide6-Addons==6.12.0", "shiboken6==6.12.0", "PyMuPDF==1.26.4",
                "imageio-ffmpeg==0.8.2"]
WHEELS = {
    "pyside6_essentials-6.12.0-cp310-abi3-win_amd64.whl": "c9a95102aa23c1f86516a30d5a9be37552d324eee7e567eb7508973f1218cb42",
    "pyside6_addons-6.12.0-cp310-abi3-win_amd64.whl": "98d8d62010da6605344cee83e5c96fb846170a1f2d924523f10f5d92078b02b0",
    "shiboken6-6.12.0-cp310-abi3-win_amd64.whl": "a1906cb8116869178c64b6bab52623bbc8b4ceed7b30bfc3c9aa0f6e67f6438e",
    "pymupdf-1.26.4-cp39-abi3-win_amd64.whl": "0b6345a93a9afd28de2567e433055e873205c52e6b920b129ca50e836a3aeec6",
    "imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl": "c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7",
}

# Where the bundled Python looks for modules (relative to its own folder).
PTH = "\r\n".join(["python312.zip", ".", r"Lib\site-packages", r"..\app", "import site", ""])

# Parts of Qt that Nour Files never uses (the same list the Nobara build leaves out).
QT_MODULES_OUT = """3DAnimation 3DCore 3DExtras 3DInput 3DLogic 3DRender 3DQuickScene2D Quick3D Quick3DRuntimeRender
Quick3DUtils Quick3DAssetImport Quick3DParticles Quick3DPhysics Quick3DXr WebEngineCore WebEngineWidgets WebEngineQuick
WebView WebChannel WebSockets HttpServer Charts ChartsQml DataVisualization DataVisualizationQml Graphs GraphsWidgets
Location Positioning PositioningQuick Bluetooth Nfc Sensors SensorsQuick SerialPort SerialBus RemoteObjects Scxml
ScxmlQml StateMachine StateMachineQml TextToSpeech SpatialAudio Designer DesignerComponents Help UiTools QuickTest Sql
Pdf PdfWidgets PdfQuick VirtualKeyboard Lottie QuickControls2 QuickDialogs2 QuickTemplates2 LabsStyleKit
QmlCompiler""".split()
QT_PATHS_OUT = ["examples", "include", "typesystems", "glue", "scripts", "doc", "qml", "resources", "metatypes",
                "QtWebEngineProcess.exe", "assistant.exe", "designer.exe", "linguist.exe", "lupdate.exe",
                "lrelease.exe", "qmlls.exe", "qmllint.exe", "qmlformat.exe", "balsam.exe", "balsamui.exe", "qsb.exe",
                "svgtoqml.exe", "qmlcachegen.exe", "qmlimportscanner.exe", "qmltyperegistrar.exe", "rcc.exe",
                "uic.exe", "lconvert.exe", "pyside6-lupdate.exe", "qtpaths.exe", "androiddeployqt.exe",
                "androiddeployqt6.exe", "windeployqt.exe", "windeployqt6.exe", "qmlsc.exe", "qtdiag.exe",
                "plugins/designer", "plugins/qmltooling", "plugins/sceneparsers", "plugins/assetimporters",
                "plugins/geometryloaders", "plugins/renderers", "plugins/renderplugins", "plugins/position",
                "plugins/sensors", "plugins/texttospeech", "plugins/canbus", "plugins/geoservices", "plugins/webview",
                "plugins/sqldrivers", "plugins/qmllint", "plugins/scxmldatamodel"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_python(cache: Path) -> Path:
    target = cache / Path(PYTHON_URL).name
    if not target.exists():
        print(f"-> downloading {PYTHON_URL}", flush=True)
        part = target.with_suffix(".part")
        with urllib.request.urlopen(PYTHON_URL, timeout=120) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out)
        part.replace(target)
    if sha256(target) != PYTHON_SHA256:
        target.unlink()
        sys.exit(f"{target.name} does not match its known checksum; run the build again.")
    return target


def fetch_wheels(cache: Path) -> list[Path]:
    folder = cache / "wheels"
    folder.mkdir(parents=True, exist_ok=True)
    if not all((folder / name).exists() for name in WHEELS):
        print("-> downloading the Windows builds of PySide6, PyMuPDF and imageio-ffmpeg from PyPI", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--no-deps",
                        "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12",
                        "--implementation", "cp", "-d", str(folder), *REQUIREMENTS], check=True)
    wheels = []
    for name, expected in WHEELS.items():
        path = folder / name
        if not path.exists() or sha256(path) != expected:
            if path.exists():
                path.unlink()
            sys.exit(f"{name} is missing or does not match its known checksum; run the build again.")
        wheels.append(path)
    return wheels


# ---------------------------------------------------------------- trimming Qt

def pe_imports(path: Path) -> list[str]:
    """The DLL names a Windows .dll/.pyd/.exe imports (read straight from its PE header)."""
    data = path.read_bytes()
    try:
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return []
        sections_count = struct.unpack_from("<H", data, pe + 6)[0]
        opt_size = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", data, opt)[0]
        dirs = opt + (112 if magic == 0x20B else 96)
        import_rva = struct.unpack_from("<I", data, dirs + 8)[0]
        delay_rva = struct.unpack_from("<I", data, dirs + 13 * 8)[0]
        sections = []
        sec = opt + opt_size
        for i in range(sections_count):
            vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, sec + i * 40 + 8)
            sections.append((vaddr, max(vsize, rsize), raddr))

        def off(rva: int) -> int:
            for vaddr, size, raddr in sections:
                if vaddr <= rva < vaddr + size:
                    return rva - vaddr + raddr
            return -1

        def name_at(rva: int) -> str:
            o = off(rva)
            end = data.index(b"\0", o)
            return data[o:end].decode("ascii", "replace")
        names = []
        if import_rva:
            o = off(import_rva)
            while o >= 0:
                name_rva = struct.unpack_from("<I", data, o + 12)[0]
                if not name_rva:
                    break
                names.append(name_at(name_rva))
                o += 20
        if delay_rva:   # delay-loaded DLLs only matter when used: listed but not required here
            pass
        return names
    except (struct.error, ValueError, IndexError):
        return []


def trim_qt(site: Path) -> None:
    q = site / "PySide6"
    for rel in QT_PATHS_OUT:
        target = q / rel
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    for mod in QT_MODULES_OUT:
        for name in (f"Qt{mod}.pyd", f"Qt{mod}.pyi", f"Qt6{mod}.dll"):
            (q / name).unlink(missing_ok=True)
    trans = q / "translations"
    if trans.is_dir():
        for f in trans.glob("qtwebengine*"):
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    for f in site.rglob("*.pyi"):
        f.unlink()
    for d in list(site.rglob("__pycache__")):
        shutil.rmtree(d, ignore_errors=True)
    # leave out every part that needs a Qt library no longer here (checked again until nothing changes)
    for _ in range(4):
        present = {p.name.lower() for p in q.rglob("*.dll")}
        removed = 0
        for f in [*q.rglob("*.dll"), *q.rglob("*.pyd"), *q.rglob("*.exe")]:
            missing = [n for n in pe_imports(f) if n.lower().startswith("qt6") and n.lower() not in present]
            if missing:
                f.unlink()
                removed += 1
        if not removed:
            break
        print(f"   left out {removed} Qt parts that need modules Nour Files does not use", flush=True)


# ---------------------------------------------------------------- icon

def make_ico(target: Path) -> None:
    """A Windows .ico from the app's globe PNGs (16 … 256 px, each kept as PNG inside)."""
    icons = APP_SRC / "nourfiles" / "assets" / "icons"
    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs = [(s, (icons / f"nour-files-{s}.png").read_bytes()) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(blobs))
    entries = b""
    offset = 6 + 16 * len(blobs)
    for s, blob in blobs:
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    target.write_bytes(header + entries + b"".join(b for _, b in blobs))


# ---------------------------------------------------------------- the app

def copy_app(target: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", "._*")
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP_SRC / "run.py", target / "run.py")
    shutil.copytree(APP_SRC / "nourfiles", target / "nourfiles", ignore=ignore)
    make_ico(target / "nour-files.ico")
    (target / "VERSION").write_text(VERSION, encoding="ascii")


def notes_crlf() -> bytes:
    """The install notes with Windows line ends (Notepad on older Windows needs them)."""
    text = (HERE / "INSTALL ON WINDOWS.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    return text.replace("\n", "\r\n").encode("utf-8")


def find_makensis() -> str:
    found = shutil.which("makensis")
    if found:
        return found
    for candidate in (r"C:\Program Files (x86)\NSIS\makensis.exe", r"C:\Program Files\NSIS\makensis.exe"):
        if Path(candidate).exists():
            return candidate
    sys.exit("makensis (NSIS 3) is needed: brew install makensis, apt install nsis, or choco install nsis.")


def build(out: Path, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    python_zip = fetch_python(cache)
    wheels = fetch_wheels(cache)
    makensis = find_makensis()
    print(f"== Nour Files V{VERSION} for Windows: {OUTPUT_NAME}", flush=True)

    with tempfile.TemporaryDirectory(prefix="nour-files-windows-") as temp:
        payload = Path(temp) / "payload"
        python_dir = payload / "python"
        site = python_dir / "Lib" / "site-packages"
        site.mkdir(parents=True)
        with zipfile.ZipFile(python_zip) as archive:
            archive.extractall(python_dir)
        (python_dir / "python312._pth").write_bytes(PTH.encode("ascii"))
        print("-> adding PySide6, PyMuPDF and ffmpeg", flush=True)
        for wheel in wheels:
            with zipfile.ZipFile(wheel) as archive:
                extra = [n for n in archive.namelist() if n.split("/", 1)[0].endswith(".data")]
                if extra:
                    sys.exit(f"{wheel.name} has install-time data files this build does not handle.")
                archive.extractall(site)
        print("-> trimming", flush=True)
        trim_qt(site)
        print("-> adding the app", flush=True)
        copy_app(payload / "app")
        (payload / "INSTALL ON WINDOWS.txt").write_bytes(notes_crlf())

        size = sum(f.stat().st_size for f in payload.rglob("*") if f.is_file())
        print(f"   unpacked: {size / 2**20:.0f} MB; compressing (a few minutes)", flush=True)
        output = out / OUTPUT_NAME
        env = dict(os.environ)
        env.setdefault("LC_ALL", "en_US.UTF-8")  # makensis needs a UTF-8 locale on macOS/Linux
        subprocess.run([makensis, "-V2", "-INPUTCHARSET", "UTF8", f"-DPAYLOAD={payload}", f"-DOUTPUT={output}",
                        f"-DVERSION={VERSION}", str(HERE / "nour-files-setup.nsi")], check=True, env=env)

    # beside it: a zip (email and Teams block .exe files), the checksums and the install notes
    notes = out / "INSTALL ON WINDOWS.txt"
    notes.write_bytes(notes_crlf())
    zip_path = out / f"Nour-Files-V{VERSION}-Windows-x64-Full-Setup.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(output, output.name)
        zf.write(notes, notes.name)
    sums = "".join(f"{sha256(p)}  {p.name}\n" for p in (output, zip_path))
    (out / "SHA256SUMS-Windows.txt").write_text(sums, encoding="ascii")
    print(f"   installer: {output}  {output.stat().st_size / 2**20:.0f} MB", flush=True)
    print(sums, end="", flush=True)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "dist")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "nour-files-build" / "windows")
    args = parser.parse_args()
    build(args.out.resolve(), args.cache.resolve())


if __name__ == "__main__":
    main()
