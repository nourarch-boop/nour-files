"""Where Nour Files keeps its things: ~/.config/nour-files/ on Nobara, %APPDATA%\\Nour Files on Windows
(settings, favorites, folder colours)."""
from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import plat


def config_dir() -> Path:
    return plat.config_dir()


DEFAULTS = {
    "workspace": "favorites",      # favorites | browse
    "view": "icons",               # list | icons (Browse)
    "fav_view": "icons",           # list | icons (Favorites)
    "icon_size": 150,
    "columns": [150, 140, 84],     # list: widths of kind, date and size (drag the lines between the headings)
    "list_size": 26,               # list rows: icon size (the dock's size slider in list view)
    "fav_card_size": 220,          # favorite cards (the dock's size slider on Favorites)
    "sort": "name",                # name | kind | modified | created | size
    "descending": False,
    "group": "none",               # none | kind | date
    "fav_sort": "mine",            # mine | name | added | modified
    "theme": "standard",           # standard | photoshop
    "show_hidden": False,
    "last_folder": "",
    "open_tabs": [],
    "active_tab": 0,
    "recent_colors": [],
    "open_with": {},               # extension -> desktop file id
    "preview_width": 380,
    "sidebar_width": 230,
    "search_scope": "folder",      # folder | subfolders | favorites | computer
    "welcomed": False,
    "window": [],                  # x, y, w, h
}


@dataclass
class Favorite:
    path: str
    added: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    id: str = field(default_factory=lambda: str(uuid.uuid4()).upper())
    label: str = ""

    @property
    def title(self) -> str:
        return self.label or plat.name_of(self.path) or self.path

    @property
    def exists(self) -> bool:
        return os.path.exists(self.path)


class Store:
    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder else config_dir()
        self.folder.mkdir(parents=True, exist_ok=True)

    # -- low level
    def _read(self, name: str, default):
        f = self.folder / name
        try:
            with open(f, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return default

    def _write(self, name: str, data) -> None:
        f = self.folder / name
        tmp = f.with_suffix(f.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, f)

    # -- settings
    def load_settings(self) -> dict:
        data = self._read("settings.json", {})
        settings = dict(DEFAULTS)
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULTS and type(value) is type(DEFAULTS[key]):
                    settings[key] = value
        cols = settings["columns"]
        if len(cols) != 3 or not all(isinstance(x, (int, float)) and 40 <= x <= 900 for x in cols):
            cols = DEFAULTS["columns"]
        settings["columns"] = list(cols)
        return settings

    def save_settings(self, settings: dict) -> None:
        self._write("settings.json", settings)

    # -- favorites
    def load_favorites(self) -> list[Favorite]:
        data = self._read("favorites.json", [])
        out = []
        for row in data if isinstance(data, list) else []:
            if isinstance(row, dict) and row.get("path"):
                out.append(Favorite(path=plat.norm(row["path"]), added=row.get("added", ""), id=row.get("id") or str(uuid.uuid4()),
                                    label=row.get("label", "")))
        return out

    def save_favorites(self, favorites: list[Favorite]) -> None:
        self._write("favorites.json", [
            {"path": f.path, "added": f.added, "id": f.id, **({"label": f.label} if f.label else {})} for f in favorites
        ])

    # -- folder colours
    def load_colors(self) -> dict[str, str]:
        data = self._read("folder-colors.json", {})
        return {plat.norm(k): v for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}

    def save_colors(self, colors: dict[str, str]) -> None:
        self._write("folder-colors.json", colors)
