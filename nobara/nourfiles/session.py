"""Reopen where you left off (the same as Session.swift on the Mac).

session.json keeps what was on screen: the page, every tab with its Back history, Split View with the right folder and
the side in use, the selection, the search, the kind filter, the enlarged preview, and a filled or full screen. It is
written every few seconds when something changed, so it is also right after a restart of the PC.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer

from . import plat
from .items import home, on_drive

FILE = "session.json"
MOST = 500        # selected items that are remembered


def nearest(path: str) -> str:
    """The folder itself, or the nearest one that is still there; Home when its drive is not connected."""
    start = path = plat.norm(path)
    while path and not os.path.isdir(path):
        up = plat.parent(path)
        if up == path or (on_drive(start) and not on_drive(up)):
            return home()
        path = up
    return home() if not path or (plat.is_root(path) and path != start) else path


def _place(folder: str, back: list, forward: list, selection: list) -> dict:
    return {"folder": folder, "back": list(back)[-30:], "forward": list(forward)[-30:], "selection": list(selection)[:MOST]}


def capture(win) -> dict:
    browse, searching = win.workspace == "browse", win.search_active()
    here = [] if searching else win.canvas.selected_keys()
    tabs = [_place(t.folder, t.back, t.forward, here if i == win.tab_index else t.selection) for i, t in enumerate(win.tabs)]
    r = win.right_pane
    split = r is not None and not r.widget.isHidden()
    return {
        "page": win.workspace, "tabs": tabs, "tab": win.tab_index, "split": split, "detail": bool(split and win.detail_view),
        "right": _place(r.folder, r.back, r.forward, r.canvas.selected_keys()) if split else None,
        "right_active": bool(split and win.right_active),
        "right_sizes": [r.icon_size, r.list_size] if split else [],
        "right_columns": list(r.columns) if split else [],
        "split_sizes": win.folder_split.sizes() if split and browse and not win.expanded else [],
        "kind": win.kind_filter or "", "search": win.search_field.text().strip() if searching else "", "scope": win.search_scope,
        "favorites": [] if browse else win.fav_canvas.selected_keys()[:MOST],
        "enlarged": bool(win.expanded), "filled": win.isMaximized(), "full_screen": win.isFullScreen(),
    }


def _list(x) -> list[str]:
    return [plat.norm(p) for p in x if isinstance(p, str)] if isinstance(x, list) else []


def tabs(data) -> tuple[list[dict], int] | None:
    """The tabs to open and which one is in front; a tab whose folder is gone is left out."""
    if not isinstance(data, dict) or not isinstance(data.get("tabs"), list):
        return None
    out, front = [], 0
    for i, t in enumerate(data["tabs"]):
        if not isinstance(t, dict) or not isinstance(t.get("folder"), str) or not t["folder"]:
            continue
        there = nearest(t["folder"])
        if i != data.get("tab") and there != plat.norm(t["folder"]):
            continue
        if i == data.get("tab"):
            front = len(out)
        out.append({"folder": there, "back": _list(t.get("back")), "forward": _list(t.get("forward")), "selection": _list(t.get("selection"))})
    return (out, front) if out else None


def restore(win, data: dict) -> None:
    """After the window is built and the front tab is loaded."""
    page = "browse" if data.get("page") == "browse" else "favorites"
    right = data.get("right")
    if data.get("split") and isinstance(right, dict) and isinstance(right.get("folder"), str):
        win.set_split_view(True)
        r = win.right_pane
        r.folder = nearest(right["folder"])
        r.back, r.forward = _list(right.get("back")), _list(right.get("forward"))
        sizes = data.get("right_sizes")
        if isinstance(sizes, list) and len(sizes) == 2 and all(isinstance(x, int) and 16 <= x <= 400 for x in sizes):
            r.icon_size, r.list_size = sizes
        cols = data.get("right_columns")
        if isinstance(cols, list) and len(cols) == 3 and all(isinstance(x, int) and 40 <= x <= 900 for x in cols):
            r.columns = cols
        r.reload()
        r.canvas.select(_list(right.get("selection")), notify=False)
        widths = data.get("split_sizes")
        if isinstance(widths, list) and len(widths) == 2 and all(isinstance(x, int) and x > 0 for x in widths):
            QTimer.singleShot(0, win, lambda: win.folder_split.setSizes(widths))
        if data.get("detail"):
            win.set_second("detail", keep=True)
    if win.workspace != page:
        win.set_workspace(page, save=False)
    if page == "favorites":
        win.fav_canvas.select(_list(data.get("favorites")))
    if data.get("kind"):
        win.kind_filter = data["kind"]
        keep = win.canvas.selected_keys()
        win.recompute(keep=False)
        win.canvas.select(keep, notify=False)
    if data.get("right_active") and win.side_by_side():
        win.use_side(True)
    win._selection_changed()
    if data.get("full_screen"):
        win.setWindowState(win.windowState() | Qt.WindowState.WindowFullScreen)
    elif data.get("filled"):
        win.setWindowState(win.windowState() | Qt.WindowState.WindowMaximized)

    def later():
        if isinstance(data.get("search"), str) and data["search"]:
            win.search_scope = data.get("scope") or win.search_scope
            win.search_field.setText(data["search"])
        elif data.get("enlarged") and not win.expanded and win.selection_paths():
            win.toggle_expanded()
        if data.get("right_active") and win.side_by_side():
            win.use_side(True)
        for canvas in (win.canvas, win.right_pane.canvas if win.right_pane is not None else None):   # now that the sizes are final
            if canvas is not None and canvas.selected_keys():
                canvas.ensure_visible(canvas.selected_keys()[0])
        for dock in (win.dock, win.fav_dock, win.right_pane.dock if win.right_pane is not None else None):
            if dock is not None and dock.isVisible():
                dock.fit()
    QTimer.singleShot(250, win, later)
