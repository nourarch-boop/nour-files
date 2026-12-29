"""The second folder browser in Browse's split view."""
from __future__ import annotations

import os

from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from . import look, plat
from .canvas import Entry, ItemCanvas, Section
from .delegates import BrowseDelegate
from .dock import FloatingDock
from .items import list_folder, on_drive, sort_items


class SplitPane:
    def __init__(self, window, context, start: str):
        self.window = window
        self.folder = start
        self.list_size = window.settings["list_size"]
        self.icon_size = window.settings["icon_size"]
        self.columns = list(window.settings["columns"])
        self.back: list[str] = []
        self.forward: list[str] = []
        self.root = ""          # Detail View: the folder picked on the left; Up stops there
        self.idle = False       # Detail View with nothing picked

        self.widget = look.panel()
        self.widget.setMinimumWidth(220)
        layout = QVBoxLayout(self.widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.title = QLabel()
        self.title.setFont(look.serif(24))
        self.title.setContentsMargins(18, 12, 12, 0)
        self.title.setFixedHeight(44)          # in line with the left panel
        layout.addWidget(self.title)
        header = QHBoxLayout()
        header.setContentsMargins(10, 8, 10, 8)
        for name, icon, label, callback in (
            ("back_button", "chevron-left", "Back in right pane", self.go_back),
            ("forward_button", "chevron-right", "Forward in right pane", self.go_forward),
            ("up_button", "arrow-up", "Enclosing folder in right pane", self.go_up),
        ):
            button = look.nav_button(icon, label)
            button.setAccessibleName(label)
            button.clicked.connect(callback)
            header.addWidget(button)
            setattr(self, name, button)
        self.address = QLineEdit()
        self.address.setAccessibleName("Right pane folder path")
        self.address.setToolTip("Type a folder path and press Enter")
        self.address.returnPressed.connect(self.open_address)
        header.addWidget(self.address, 1)
        choose = look.nav_button("folder-open", "Choose a folder for the right pane")
        choose.setAccessibleName(choose.toolTip())
        choose.clicked.connect(self.choose_folder)
        header.addWidget(choose)
        self.choose_button = choose
        self.header = QWidget()
        self.header.setLayout(header)
        layout.addWidget(self.header)
        self.line = look.hairline()
        layout.addWidget(self.line)

        self.canvas = ItemCanvas(BrowseDelegate(context))
        self.canvas.setAccessibleName("Right pane files")
        self.canvas.activated.connect(lambda path, _mods: self.open_item(path))
        self.canvas.selectionChanged.connect(self.selection_changed)
        self.canvas.menuRequested.connect(lambda key, pos: None if self.idle else window._browse_menu(key, pos))
        self.canvas.renamed.connect(lambda old, name: window.rename_to(old, name, self.canvas))
        self.canvas.spacePressed.connect(window.toggle_expanded)
        self.canvas.dropFiles.connect(lambda paths, target, mods: None if self.idle else window.drop_into(paths, target or self.folder, mods))
        layout.addWidget(self.canvas, 1)
        self.dock = FloatingDock(self.widget)
        self.watcher = QFileSystemWatcher(self.widget)
        self.timer = QTimer(self.widget, singleShot=True, interval=350)
        self.watcher.directoryChanged.connect(lambda _: self.timer.start())
        self.timer.timeout.connect(self.reload)
        self.reload()

    def set_root(self, root: str, idle: bool = False) -> None:
        """Detail View: stay inside `root`; idle shows a hint until a folder is picked. ("" and not idle = Split View.)"""
        self.root, self.idle = root, idle
        self.header.setVisible(not idle)
        self.line.setVisible(not idle)
        self.choose_button.setVisible(not root)
        self.address.setReadOnly(bool(root))
        self.address.setModified(False)
        self.dock.setVisible(not idle)
        self.reload(keep=False)

    def trail(self) -> str:
        """Detail View: the way from the picked folder to here."""
        names = [n for n in self.folder[len(self.root):].split("/") if n]
        return "  ›  ".join([self.window.folder_name(self.root), *names])

    def reload(self, keep: bool = True) -> None:
        if self.idle:
            self.title.setText("Detail View")
            self.canvas.empty_text = "Pick a folder on the left to see what is inside it."
            self.canvas.set_sections([], keep=False)
            if self.window.right_pane is self:
                self.window._selection_changed()
            return
        old = self.folder
        while not os.path.isdir(self.folder):
            parent = plat.parent(self.folder)
            if parent == self.folder or (on_drive(self.folder) and not on_drive(parent)):   # the stick was taken out
                self.folder = plat.norm(os.path.expanduser("~"))
                break
            self.folder = parent
        native = plat.native(self.folder)
        self.title.setText(self.window.folder_name(self.folder))
        if not self.address.hasFocus() or not self.address.isModified() or old != self.folder:
            self.address.setText(self.trail() if self.root else native)
        self.address.setToolTip(native if self.root else native + "\nType a folder path and press Enter")
        self.back_button.setEnabled(bool(self.back))
        self.forward_button.setEnabled(bool(self.forward))
        self.up_button.setEnabled(self.can_go_up())
        watched = self.watcher.directories()
        if watched != [self.folder]:
            if watched:
                self.watcher.removePaths(watched)
            self.watcher.addPath(self.folder)

        settings = self.window.settings
        items = sort_items(list_folder(self.folder, settings["show_hidden"]), settings["sort"], settings["descending"])
        self.canvas.set_mode(settings["view"])
        self.canvas.tile_min = self.icon_size
        self.canvas.empty_text = "This folder is empty"
        self.canvas.set_sections([Section(None, [Entry(item.path, item) for item in items])],
                                 keep=keep and old == self.folder)
        if self.window.right_pane is self:
            self.window._selection_changed()
            self.window.sidebar.mark()

    def selection_changed(self) -> None:
        self.window._activate_pane(True)
        self.window._selection_changed()

    def dock_size(self, mode: str):
        if mode == "list":
            return self.list_size, self.set_list_size
        return self.icon_size, self.set_icon_size

    def set_list_size(self, size: int) -> None:
        self.list_size = size
        self.canvas.relayout()

    def set_icon_size(self, size: int) -> None:
        self.icon_size = size
        self.canvas.set_tile_min(size)

    def follow_move(self, old: str, new: str) -> None:
        def follow(path):
            return new + path[len(old):] if plat.inside(path, old) else path
        self.back = [follow(path) for path in self.back]
        self.forward = [follow(path) for path in self.forward]
        updated = follow(self.folder)
        if updated != self.folder:
            self.folder = updated
            self.reload(keep=False)

    def go(self, path: str) -> None:
        if not os.path.isdir(path):
            self.window.status(f"Folder not found: {plat.native(path)}")
            return
        if not plat.same(path, self.folder):
            self.back.append(self.folder)
            self.forward.clear()
            self.folder = path
            self.address.setModified(False)
            self.reload(keep=False)
        else:
            self.address.setText(self.trail() if self.root else plat.native(self.folder))
        self.canvas.setFocus()

    def show(self, path: str) -> None:
        """Opens a folder, or the folder a file is in with the file selected."""
        if os.path.isfile(path):
            path = plat.norm(path)
            self.go(plat.parent(path))
            self.canvas.select([path])
        else:
            self.go(plat.norm(path))

    def open_address(self) -> None:
        if self.root:
            return
        path = os.path.expanduser(self.address.text())
        if path:
            self.go(plat.norm(os.path.abspath(os.path.join(self.folder, path))))

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self.widget, "Choose Right Pane Folder", self.folder)
        if folder:
            self.go(plat.norm(folder))

    def go_back(self) -> None:
        self._step(self.back, self.forward)

    def go_forward(self) -> None:
        self._step(self.forward, self.back)

    def _step(self, source: list[str], destination: list[str]) -> None:
        while source:
            path = source.pop()
            if os.path.isdir(path):
                destination.append(self.folder)
                self.folder = path
                self.address.setModified(False)
                break
        self.reload(keep=False)
        self.canvas.setFocus()

    def can_go_up(self) -> bool:
        return not plat.is_root(self.folder) and self.folder != self.root

    def go_up(self) -> None:
        if self.can_go_up():
            self.go(plat.parent(self.folder))

    def open_item(self, path: str) -> None:
        if os.path.isdir(path):
            self.go(path)
        else:
            self.window.open_paths([path], right=True)
