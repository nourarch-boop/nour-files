"""The Nour Files window: top row (workspace switch, tabs, search, card button), the white bar,
sidebar | work area | preview, the fixed bottom selection strip and the status line."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QMimeData, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QSlider,
                               QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from . import APP_NAME, VERSION, apps, copying, dialogs, eject, items, look, ops, plat, properties, session
from .canvas import Entry, ItemCanvas, Section
from .delegates import BrowseDelegate, FavoriteDelegate
from .items import (CATEGORIES, CATEGORY_ICONS, CATEGORY_TITLES, Item, date_group, drives, fmt_size, list_folder, make_item, plural,
                    sort_items, trash_dir)
from .preview import PreviewPanel
from .search import Searcher, computer_roots
from .sidebar import SidebarPanel
from .splitpane import SplitPane
from .store import DEFAULTS, Favorite, Store
from .thumbs import shared as shared_thumbs
from .topbar import Breadcrumbs, TabStrip
from .guide import Guide
from .typefind import TypeFind
from .dock import DockItem, FloatingDock
from .drivewatch import DriveWatch

HOME = plat.norm(str(Path.home()))


def path_key(path: str) -> str:
    """One spelling per folder for favorites and colours: no slash at the end, except the top of a drive."""
    return plat.norm(path.rstrip("/") or "/")
SORTS = [("name", "Name"), ("kind", "Kind"), ("modified", "Date modified"), ("created", "Date created"), ("size", "Size")]
GROUPS = [("none", "None"), ("kind", "Kind"), ("date", "Date")]
FAV_SORTS = [("mine", "My order"), ("name", "Name"), ("added", "Date added"), ("modified", "Last modified")]
SCOPES = [("folder", "This folder"), ("subfolders", "This folder and subfolders"), ("favorites", "All favorites"),
          ("computer", "This PC")]


class Tab:
    def __init__(self, folder: str):
        self.folder = folder
        self.back: list[str] = []
        self.forward: list[str] = []
        self.selection: list[str] = []
        self.scroll = 0


class FolderTitle(QLabel):
    """The folder's big name: a click shows its full path in the top row for a moment."""
    clicked = Signal()

    def mousePressEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(ev)


class TopRow(QWidget):
    """Double-click the empty part of the top row = fill the screen (like the title bar)."""

    def __init__(self, win):
        super().__init__()
        self.win = win

    def mouseDoubleClickEvent(self, ev):  # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self.win.toggle_fill()


class MainWindow(QMainWindow):
    def __init__(self, store: Store, opts):
        super().__init__()
        self.store = store
        self.opts = opts
        self.settings = store.load_settings()
        self.favorites: list[Favorite] = store.load_favorites()
        self.colors: dict[str, str] = store.load_colors()
        self.thumbs = shared_thumbs()
        self.bg = ops.Background()
        self.copies = copying.CopyLayer(self)
        self.searcher = Searcher()
        self.searcher.batch.connect(self._search_batch)
        self.searcher.finished.connect(self._search_done)
        self.private_clip: QMimeData | None = QMimeData() if opts.private_clipboard else None
        self.cut_paths: set[str] = set()
        self.undo: dict | None = None
        self.workspace = opts.workspace or self.settings["workspace"]
        self.items: list[Item] = []
        self.item_map: dict[str, Item] = {}
        self.kind_filter: str | None = opts.kind
        self.fav_filter = "all"
        self.search_text = ""
        self.search_scope = opts.scope or self.settings["search_scope"]
        self.search_results: list[Item] = []
        self.search_running = False
        self.search_limited = False
        self.expanded = False
        self.working = 0
        self.loaded_folder = ""
        self.right_pane: SplitPane | None = None
        self.right_active = False
        self.known_drives = drives()
        self.ejecting = ""
        self.drive_watch = DriveWatch(self.known_drives, parent=self)
        self.drive_watch.changed.connect(self.drives_changed)
        if opts.theme:
            self.settings["theme"] = opts.theme
        if opts.view:
            self.settings["view"] = opts.view
        if opts.sort:
            self.settings["sort"] = opts.sort
        if opts.desc:
            self.settings["descending"] = True
        if opts.group:
            self.settings["group"] = opts.group
        look.set_theme(self.settings["theme"])

        # tabs
        start = opts.open or self.settings["last_folder"] or HOME
        tabs = [t for t in self.settings["open_tabs"] if isinstance(t, str) and os.path.isdir(t)]
        if opts.tabs:
            tabs = list(opts.tabs)
        if opts.open:
            tabs = (tabs or []) + ([opts.open] if opts.open not in tabs else [])
        self.tabs = [Tab(t) for t in tabs] or [Tab(start if os.path.isdir(start) else HOME)]
        self.tab_index = min(self.settings["active_tab"], len(self.tabs) - 1)
        if opts.open:
            self.tab_index = next(i for i, t in enumerate(self.tabs) if t.folder == opts.open)

        # reopen where you left off, unless a folder, page or search was asked for
        self.saved_session = None
        if not (opts.open or opts.tabs or opts.workspace or opts.search):
            self.saved_session = self.store._read(session.FILE, None)
        last = session.tabs(self.saved_session)
        if last:
            self.tabs = []
            for t in last[0]:
                tab = Tab(t["folder"])
                tab.back, tab.forward, tab.selection = t["back"], t["forward"], t["selection"]
                self.tabs.append(tab)
            self.tab_index = last[1]

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(look.app_icon())
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda _p: self._reload_timer.start())
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(350)
        self._reload_timer.timeout.connect(lambda: self.load_folder(keep=True))
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        self._search_timer.timeout.connect(self._run_search)
        self.thumbs.ready.connect(self._thumb_ready)
        self._thumb_timer = QTimer(self)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.setInterval(40)
        self._thumb_timer.timeout.connect(self._repaint_views)
        clip = QGuiApplication.clipboard()
        if clip is not None and self.private_clip is None:
            clip.dataChanged.connect(self._clipboard_changed)

        self._build()
        self.typefind = TypeFind(self)
        for canvas in (self.canvas, self.fav_canvas):
            canvas.typed.connect(self.typefind.type)
            canvas.typeKey.connect(self.typefind.key)
            canvas.type_active = lambda: self.typefind.active
        self.guide = Guide(self)     # the floating sub folder guide (guide.py)
        self._actions()
        QApplication.instance().focusChanged.connect(self._pane_focus_changed)
        look.on_theme(self._restyle)
        self._restyle()
        self.load_folder(select=opts.select or (self.tab.selection if last else None))
        self.set_workspace(self.workspace, save=False)
        geo = self.settings["window"]
        if opts.size:
            self.resize(*opts.size)
        elif len(geo) == 4:
            self.setGeometry(*geo)
        else:
            self.resize(1400, 880)
        if last:
            session.restore(self, self.saved_session)
        self._session_timer = QTimer(self)
        self._session_timer.setInterval(3000)
        self._session_timer.timeout.connect(self.keep_session)
        self._session_timer.start()
        if opts.search:
            QTimer.singleShot(200, lambda: self.search_field.setText(opts.search))

    # ================================================================ building

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(12, 10, 12, 6)
        v.setSpacing(10)

        # -- top row
        top = TopRow(self)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(10)
        self.switch = look.Segmented([("favorites", "Favorites", "star"), ("browse", "Browse", "folder")],
                                     on_change=lambda k: self.set_workspace(k))
        tl.addWidget(self.switch)
        self.tab_strip = TabStrip(self)
        tl.addWidget(self.tab_strip, 1)
        tl.addStretch(0)
        self.search_field = QLineEdit()
        self.search_field.setObjectName("search")
        self.search_field.setMinimumWidth(240)
        self.search_field.setMaximumWidth(330)
        self.search_field.setFixedHeight(34)
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self._search_changed)
        self.search_icon = QLabel(self.search_field)
        self.search_icon.move(10, 9)
        self.scope_action = self.search_field.addAction(look.icon("chevron-down", look.p.muted, 14),
                                                        QLineEdit.ActionPosition.TrailingPosition)
        self.scope_action.setToolTip("Where to search")
        self.scope_action.triggered.connect(self._scope_menu)
        tl.addWidget(self.search_field)
        self.detail_view = False          # the second panel follows the folder picked on the left
        self.detail_pick = ""
        self._detail_timer = QTimer(self, singleShot=True, interval=120)
        self._detail_timer.timeout.connect(self.show_pick)
        self.second_buttons: dict[str, QPushButton] = {}
        for mode, title, icon_name, tip in (
            ("split", "Split View", "columns-2", "Split View: a second folder of its own, next to the first"),
            ("detail", "Detail View", "panel-detail", "Detail View: what is inside the folder you pick on the left"),
        ):
            b = QPushButton(" " + title)
            b.setProperty("kind", "chip")
            b.setCheckable(True)
            b.setFixedHeight(34)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setAccessibleName(title)
            look.themed_icon(b, icon_name, 15)
            b.clicked.connect(lambda _=False, m=mode: self.set_second("" if self.second_panel() == m else m))
            tl.addWidget(b)
            self.second_buttons[mode] = b
        self.card = look.card_button("Add to Favorites", "star")
        self.card.clicked.connect(self._card_clicked)
        tl.addWidget(self.card)
        v.addWidget(top)

        # -- white bar
        bar = look.panel("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 8, 10, 8)
        bl.setSpacing(8)
        self.app_title = QLabel(APP_NAME)
        self.app_title.setFont(look.ui(19, look.BOLD))
        bl.addWidget(self.app_title)
        bl.addWidget(look.Pill(f"Files {VERSION}"))
        bl.addSpacing(6)
        self.bar_line = look.hairline(vertical=True)
        bl.addWidget(self.bar_line)
        bl.addSpacing(6)
        self.nav_host = QWidget()
        nl = QHBoxLayout(self.nav_host)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(6)
        self.back_btn = look.nav_button("chevron-left", "Back (Alt+Left)")
        self.fwd_btn = look.nav_button("chevron-right", "Forward (Alt+Right)")
        self.up_btn = look.nav_button("arrow-up", "Enclosing folder (Alt+Up)")
        self.back_btn.clicked.connect(self.go_back)
        self.fwd_btn.clicked.connect(self.go_forward)
        self.up_btn.clicked.connect(self.go_up)
        nl.addWidget(self.back_btn)
        nl.addWidget(self.fwd_btn)
        nl.addWidget(self.up_btn)
        nl.addSpacing(6)
        self.crumbs = Breadcrumbs(self)
        nl.addWidget(self.crumbs, 1)
        bl.addWidget(self.nav_host, 1)
        self.bar_space = QWidget()        # two panels: each has its own Back, Forward, Up and path
        self.bar_space.hide()
        bl.addWidget(self.bar_space, 1)
        self.fav_title_host = QWidget()
        fl = QHBoxLayout(self.fav_title_host)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(8)
        star = QLabel()
        star.setPixmap(look.pixmap("star", look.p.text, 15, fill=True))
        self._fav_star = star
        fl.addWidget(star)
        t = QLabel("Favorites")
        t.setFont(look.ui(13, look.SEMI))
        fl.addWidget(t)
        fl.addWidget(look.MutedLabel("·  saved on this PC", 13))
        fl.addStretch(1)
        bl.addWidget(self.fav_title_host, 1)
        self.view_switch = look.Segmented([("list", "", "list"), ("icons", "", "layout-grid")], compact=True,
                                          on_change=self.set_view)
        bl.addWidget(self.view_switch)
        self.size_host = QWidget()
        sl = QHBoxLayout(self.size_host)
        sl.setContentsMargins(4, 0, 4, 0)
        sl.setSpacing(6)
        small, large = QLabel(), QLabel()
        small.setPixmap(look.pixmap("image", look.p.muted, 12))
        large.setPixmap(look.pixmap("image", look.p.muted, 17))
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(96, 300)
        self.size_slider.setFixedWidth(100)
        self.size_slider.setValue(self.settings["icon_size"])
        self.size_slider.valueChanged.connect(self._icon_size)
        sl.addWidget(small)
        sl.addWidget(self.size_slider)
        sl.addWidget(large)
        self.size_host.setParent(bar)
        self.size_host.hide()   # the size slider lives in the floating dock now
        self.sort_btn = look.drop_button("Sort", "Name")
        self.sort_btn.clicked.connect(self._sort_menu)
        self.group_btn = look.drop_button("Group", "None")
        self.group_btn.clicked.connect(self._group_menu)
        self.order_btn = look.drop_button("Order", "My order")
        self.order_btn.clicked.connect(self._order_menu)
        bl.addWidget(self.sort_btn)
        bl.addWidget(self.group_btn)
        bl.addWidget(self.order_btn)
        self.more_btn = look.nav_button("ellipsis", "More")
        self.more_btn.clicked.connect(self._more_menu)
        bl.addWidget(self.more_btn)
        v.addWidget(bar)

        # -- body
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(12)
        self.split.setChildrenCollapsible(False)
        self.sidebar = SidebarPanel(self)
        self.sidebar.setMinimumWidth(190)
        self.center = QStackedWidget()
        self.browse_page = self._build_browse()
        self.fav_page = self._build_favorites()
        self.center.addWidget(self.fav_page)
        self.folder_split = QSplitter(Qt.Orientation.Horizontal)
        self.folder_split.setHandleWidth(12)
        self.folder_split.setChildrenCollapsible(False)
        self.folder_split.addWidget(self.browse_page)
        self.center.addWidget(self.folder_split)
        self.preview = PreviewPanel(self)
        self.preview.setMinimumWidth(300)
        self.split.addWidget(self.sidebar)
        self.split.addWidget(self.center)
        self.split.addWidget(self.preview)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([self.settings["sidebar_width"], 760, self.settings["preview_width"]])
        self.split.splitterMoved.connect(self._split_moved)
        v.addWidget(self.split, 1)

        # -- status line
        status = QHBoxLayout()
        status.setContentsMargins(6, 0, 6, 0)
        status.setSpacing(8)
        self.spinner = QLabel("")
        self.spinner.setFixedWidth(14)
        self.status_label = QLabel("")
        self.status_label.setFont(look.ui(12))
        self.undo_btn = QPushButtonLink("Undo")
        self.undo_btn.clicked.connect(self.undo_last)
        self.undo_btn.hide()
        self.counts = QLabel("")
        self.counts.setFont(look.ui(12))
        status.addWidget(self.spinner)
        status.addWidget(self.status_label, 1)
        status.addWidget(self.undo_btn)
        status.addWidget(self.counts)
        v.addLayout(status)
        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(120)
        self._spin_i = 0
        self._spin_timer.timeout.connect(self._spin)

    def _build_browse(self) -> QFrame:
        page = look.panel()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(18, 14, 16, 10)
        head.setSpacing(8)
        self.search_eyebrow = look.SectionLabel("")
        head.addWidget(self.search_eyebrow)
        row = QHBoxLayout()
        self.folder_title = FolderTitle("")
        self.folder_title.setFont(look.serif(24))
        self.folder_title.clicked.connect(lambda: None if self.search_active() or self.side_by_side() else self.crumbs.show_full_path())
        self.folder_path = look.MutedLabel("", 12)
        self.folder_path.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.folder_path.setMinimumWidth(40)
        row.addWidget(self.folder_title)
        row.addStretch(1)
        row.addWidget(self.folder_path, 1)
        self.chip_scroll = look.SideScroll()        # two panels: the kinds sit in the title row
        self.chip_scroll.hide()
        row.addWidget(self.chip_scroll, 3)
        head.addLayout(row)
        self.head, self.title_row = head, row
        self.chips_host = QWidget()
        self.chips = look.FlowLayout(self.chips_host, 6)
        head.addWidget(self.chips_host)
        lay.addLayout(head)
        self.left_nav = self._build_left_nav()
        lay.addWidget(self.left_nav)
        lay.addWidget(look.hairline())
        self.ctx = _Context(self)
        self.canvas = ItemCanvas(BrowseDelegate(self.ctx))
        self.canvas.activated.connect(self._browse_activated)
        self.canvas.selectionChanged.connect(self._left_selection_changed)
        self.canvas.menuRequested.connect(self._browse_menu)
        self.canvas.renamed.connect(lambda old, name: self.rename_to(old, name, self.canvas))
        self.canvas.dropFiles.connect(self._canvas_drop)
        self.canvas.spacePressed.connect(self.toggle_expanded)
        lay.addWidget(self.canvas, 1)
        self.dock = FloatingDock(page)   # floats over the bottom of the list, one row, with the size slider
        return page

    def _build_left_nav(self) -> QWidget:
        """Two panels: Back, Forward, Up and the path inside the left one, as on the right (splitpane.py)."""
        host = QWidget()
        h = QHBoxLayout(host)
        h.setContentsMargins(10, 8, 10, 8)
        self.left_buttons = []
        for icon_name, label, callback in (("chevron-left", "Back in left pane", self.go_back), ("chevron-right", "Forward in left pane", self.go_forward),
                                           ("arrow-up", "Enclosing folder in left pane", self.go_up)):
            b = look.nav_button(icon_name, label)
            b.setAccessibleName(label)
            b.clicked.connect(callback)
            h.addWidget(b)
            self.left_buttons.append(b)
        self.left_address = QLineEdit()
        self.left_address.setAccessibleName("Left pane folder path")
        self.left_address.returnPressed.connect(self._open_left_address)
        h.addWidget(self.left_address, 1)
        choose = look.nav_button("folder-open", "Choose a folder for the left pane")
        choose.setAccessibleName(choose.toolTip())
        choose.clicked.connect(self._choose_left_folder)
        h.addWidget(choose)
        host.hide()
        return host

    def _open_left_address(self) -> None:
        path = os.path.expanduser(self.left_address.text().strip())
        if path:
            path = plat.norm(os.path.abspath(os.path.join(self.current_folder, path)))
            if os.path.isdir(path):
                self.go(path)
            else:
                self.status(f"Folder not found: {plat.native(path)}")
            self.canvas.setFocus()

    def _choose_left_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose Left Pane Folder", self.current_folder)
        if folder:
            self.go(plat.norm(folder))

    def _place_nav(self) -> None:
        """One panel: Back … path in the top bar. Two: in each panel, and the kinds move up to the title row."""
        browse, two = self.workspace == "browse", self.side_by_side()
        self.nav_host.setVisible(browse and not two)
        self.bar_space.setVisible(two)
        self.bar_line.setVisible(not two)
        self.left_nav.setVisible(two)
        up = two and not self.search_active()
        if up != self.chip_scroll.holds(self.chips_host):
            if up:
                self.chip_scroll.hold(self.chips_host)
            else:
                self.chip_scroll.release()
                self.head.addWidget(self.chips_host)
                self.chips_host.show()
        self.chip_scroll.setVisible(up)
        self.folder_path.setVisible(not up)
        self.head.setContentsMargins(*((18, 12, 12, 0) if two else (18, 14, 16, 10)))
        self.title_row.setStretch(1, 0 if up else 1)

    def _build_favorites(self) -> QFrame:
        page = look.panel()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(20, 16, 16, 12)
        head.setSpacing(6)
        head.addWidget(look.SectionLabel("Nour Files  /  Favorites"))
        title = QLabel("Your favorite places")
        title.setFont(look.serif(28))
        head.addWidget(title)
        self.fav_chips_host = QWidget()
        self.fav_chips = look.FlowLayout(self.fav_chips_host, 6)
        head.addSpacing(4)
        head.addWidget(self.fav_chips_host)
        lay.addLayout(head)
        lay.addWidget(look.hairline())
        self.fav_canvas = ItemCanvas(FavoriteDelegate(self.ctx))
        self.fav_canvas.tile_min = self.settings["fav_card_size"]
        self.fav_canvas.accept_background_drops = False
        self.fav_canvas.empty_text = ("No favorites yet.\nOpen Browse, choose a folder and press ★ Add to Favorites, "
                                      "or drop folders on the left side.")
        self.fav_canvas.activated.connect(self._fav_activated)
        self.fav_canvas.selectionChanged.connect(self._selection_changed)
        self.fav_canvas.menuRequested.connect(self._fav_canvas_menu)
        self.fav_canvas.dropFiles.connect(self._canvas_drop)
        self.fav_canvas.reorder.connect(self.reorder_favorite)
        self.fav_canvas.reorderDone.connect(self.finish_favorite_drag)
        self.fav_canvas.spacePressed.connect(self.toggle_expanded)
        lay.addWidget(self.fav_canvas, 1)
        self.fav_dock = FloatingDock(page)
        return page

    def _restyle(self) -> None:
        self.status_label.setStyleSheet(f"color: {look.p.hex['muted']};")
        self.counts.setStyleSheet(f"color: {look.p.hex['muted']};")
        self.spinner.setStyleSheet(f"color: {look.p.hex['muted']};")
        self.folder_title.setStyleSheet(f"color: {look.p.hex['text']};")
        self.search_icon.setPixmap(look.pixmap("search", look.p.muted, 15))
        self.scope_action.setIcon(look.icon("chevron-down", look.p.muted, 14))
        self._fav_star.setPixmap(look.pixmap("star", look.p.text, 15, fill=True))
        self.sidebar.rebuild()
        self.tab_strip.rebuild()
        self.crumbs.set_path(self.current_folder)
        self._update_strip()
        self.preview.refresh()

    # ================================================================ actions & menus

    def _act(self, text: str, fn, shortcut=None, checkable=False) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(lambda _=False: fn())
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                a.setShortcuts([QKeySequence(s) for s in shortcut])
            else:
                a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        a.setCheckable(checkable)
        self.addAction(a)
        return a

    def _actions(self) -> None:
        A = self._act
        self.a = {
            "new_tab": A("New Tab", lambda: self.new_tab(), "Ctrl+T"),
            "new_folder": A("New Folder…", self.new_folder, "Ctrl+Shift+N"),
            "open": A("Open", lambda: self.open_paths(self.selection_paths()), "Ctrl+O"),
            "open_with": A("Open With…", lambda: self.show_open_with(self.selection_paths()), "Ctrl+Alt+O"),
            "open_tab": A("Open in New Tab", self._open_selection_in_tab),
            "enlarge": A("Enlarge Preview", self.toggle_expanded),
            "unzip": A("Unzip", lambda: self.unzip(self.selection_paths()), "Ctrl+Alt+U"),
            "combine": A("Combine into One PDF…", lambda: self.combine(self.selection_paths())),
            "compress": A("Compress into a Zip", lambda: self.compress(self.selection_paths())),
            "color": A("Folder Color…", lambda: self.choose_color(self.selection_paths() or [self.action_folder])),
            "rename": A("Rename…", self.rename, "F2"),
            "properties": A("Properties…", lambda: self.show_properties(), ["Alt+Return", "Alt+Enter", "Ctrl+I"]),
            "trash": A(f"Move to {plat.TRASH}", self.trash_selection, "Delete"),
            "reveal": A("Show in Folder", lambda: self.reveal(self.selection_paths() or [self.action_folder]), "Ctrl+Alt+R"),
            "favorite": A("Add to Favorites", self._card_clicked, "Ctrl+D"),
            "close_tab": A("Close Tab", lambda: self.close_tab(self.tab_index), "Ctrl+W"),
            "quit": A("Quit", self.close, "Ctrl+Q"),
            "undo": A("Undo Move or Delete" if plat.WIN else "Undo Move or Trash", self.undo_last, "Ctrl+Z"),
            "cut": A("Cut", self.cut_selection, "Ctrl+X"),
            "copy": A("Copy", self.copy_selection, "Ctrl+C"),
            "paste": A("Paste", lambda: self.paste(), "Ctrl+V"),
            "move_here": A("Move Copied Items Here", lambda: self.paste(force_move=True), "Ctrl+Shift+V"),
            "select_all": A("Select All", self.select_all, "Ctrl+A"),
            "copy_path": A("Copy Path", lambda: self.copy_paths(self.selection_paths() or [self.action_folder]), "Ctrl+Alt+C"),
            "find": A("Find", lambda: (self.search_field.setFocus(), self.search_field.selectAll()), "Ctrl+F"),
            "ws_fav": A("Favorites", lambda: self.set_workspace("favorites"), "Ctrl+1"),
            "ws_browse": A("Browse", lambda: self.set_workspace("browse"), "Ctrl+2"),
            "as_list": A("as List", lambda: self.set_view("list"), "Ctrl+Shift+1"),
            "as_icons": A("as Icons", lambda: self.set_view("icons"), "Ctrl+Shift+2"),
            "hidden": A("Show Hidden Files", self._toggle_hidden, "Ctrl+H", checkable=True),
            "fill": A("Fill Screen", self.toggle_fill, "Ctrl+Meta+F"),
            "full": A("Full Screen", self.toggle_full, "F11"),
            "reload": A("Reload", lambda: self._pane_nav("reload", lambda: self.load_folder(keep=True)), "F5"),
            "back": A("Back", lambda: self._pane_nav("go_back", self.go_back), "Alt+Left"),
            "step_back": A("Step Back", self.step_back, "Backspace"),
            "forward": A("Forward", lambda: self._pane_nav("go_forward", self.go_forward), "Alt+Right"),
            "up": A("Enclosing Folder", lambda: self._pane_nav("go_up", self.go_up), "Alt+Up"),
            "home": A("Home", lambda: self._pane_nav("go", lambda: self.go(HOME), HOME), "Alt+Home"),
            "next_tab": A("Show Next Tab", lambda: self.show_next_tab(1), "Ctrl+Tab"),
            "prev_tab": A("Show Previous Tab", lambda: self.show_next_tab(-1), "Ctrl+Shift+Tab"),
            "welcome": A("Welcome…", lambda: dialogs.WelcomeDialog(self).exec()),
            "about": A(f"About {APP_NAME}", lambda: dialogs.about(self)),
            "escape": A("Escape", self.escape, "Esc"),
            "page_up": A("Previous Page", lambda: self._page(-1), "PgUp"),
            "page_down": A("Next Page", lambda: self._page(1), "PgDown"),
        }
        self.a["step_back"].setAutoRepeat(False)      # holding Backspace goes back once
        self.a["hidden"].setChecked(self.settings["show_hidden"])

    def _more_menu(self) -> None:
        m = look.nour_menu(self)
        a = self.a
        f = m.addMenu("File")
        for k in ("new_tab", "new_folder", None, "open", "open_with", "open_tab", "enlarge", None, "unzip", "combine",
                  "compress", "color", "rename", None, "favorite", "reveal", "trash", None, "properties", None, "close_tab", "quit"):
            f.addSeparator() if k is None else f.addAction(a[k])
        e = m.addMenu("Edit")
        for k in ("undo", None, "cut", "copy", "paste", "move_here", None, "select_all", "copy_path", "find"):
            e.addSeparator() if k is None else e.addAction(a[k])
        vmenu = m.addMenu("View")
        for k in ("ws_fav", "ws_browse", None, "as_list", "as_icons"):
            vmenu.addSeparator() if k is None else vmenu.addAction(a[k])
        sort = vmenu.addMenu("Sort by")
        for key, title in SORTS:
            act = sort.addAction(title, lambda key=key: self.set_sort(key))
            act.setCheckable(True)
            act.setChecked(self.settings["sort"] == key)
        sort.addSeparator()
        d = sort.addAction("Descending", lambda: self.set_sort(self.settings["sort"], not self.settings["descending"]))
        d.setCheckable(True)
        d.setChecked(self.settings["descending"])
        group = vmenu.addMenu("Group by")
        for key, title in GROUPS:
            act = group.addAction(title, lambda key=key: self.set_group(key))
            act.setCheckable(True)
            act.setChecked(self.settings["group"] == key)
        vmenu.addAction(a["hidden"])
        appearance = vmenu.addMenu("Appearance")
        for key, title in (("standard", "Nour Standard"), ("photoshop", "Photoshop Style")):
            act = appearance.addAction(title, lambda key=key: self.set_theme(key))
            act.setCheckable(True)
            act.setChecked(self.settings["theme"] == key)
        vmenu.addSeparator()
        for k in ("fill", "full", "reload"):
            vmenu.addAction(a[k])
        g = m.addMenu("Go")
        for k in ("back", "forward", "up", "home", None, "next_tab", "prev_tab"):
            g.addSeparator() if k is None else g.addAction(a[k])
        h = m.addMenu("Help")
        h.addAction(a["welcome"])
        h.addAction(a["about"])
        for sub in (f, e, vmenu, g, h, sort, group, appearance):
            sub.setWindowFlags(sub.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
            sub.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        m.exec(self.more_btn.mapToGlobal(QPoint(self.more_btn.width() - 220, self.more_btn.height() + 4)))

    def _drop_menu(self, button, options, current, choose, extra=None) -> None:
        m = look.nour_menu(self)
        for key, title in options:
            act = m.addAction(title, lambda key=key: choose(key))
            act.setCheckable(True)
            act.setChecked(key == current)
        if extra:
            m.addSeparator()
            extra(m)
        m.exec(button.mapToGlobal(QPoint(0, button.height() + 4)))

    def _sort_menu(self) -> None:
        def extra(m):
            d = m.addAction("Descending", lambda: self.set_sort(self.settings["sort"], not self.settings["descending"]))
            d.setCheckable(True)
            d.setChecked(self.settings["descending"])
        self._drop_menu(self.sort_btn, SORTS, self.settings["sort"], self.set_sort, extra)

    def _group_menu(self) -> None:
        self._drop_menu(self.group_btn, GROUPS, self.settings["group"], self.set_group)

    def _order_menu(self) -> None:
        self._drop_menu(self.order_btn, FAV_SORTS, self.settings["fav_sort"], self.set_fav_sort)

    def _scope_menu(self) -> None:
        self._drop_menu(self.search_field, SCOPES, self.search_scope, self.set_scope)

    # ================================================================ state helpers

    @property
    def tab(self) -> Tab:
        return self.tabs[self.tab_index]

    @property
    def current_folder(self) -> str:
        return self.tab.folder

    def search_active(self) -> bool:
        return bool(self.search_text.strip())

    @property
    def action_folder(self) -> str:
        return self.right_pane.folder if self.right_active else self.current_folder

    def active_canvas(self) -> ItemCanvas:
        if self.workspace == "favorites":
            return self.fav_canvas
        return self.right_pane.canvas if self.right_active else self.canvas

    def selection_paths(self) -> list[str]:
        return self.active_canvas().selected_keys()

    def selected_items(self) -> list[Item]:
        out = []
        for p in self.selection_paths():
            it = self.item_map.get(p) or make_item(p)
            if it is not None:
                out.append(it)
        return out

    def folder_color(self, path: str) -> QColor | None:
        hx = self.colors.get(path_key(path))
        return QColor(hx) if hx else None

    def is_favorite(self, path: str) -> bool:
        return any(f.path == path for f in self.favorites)

    def keep_session(self) -> None:
        """Writes what is on screen when it changed (session.py)."""
        now = session.capture(self)
        if now != self.saved_session:
            self.saved_session = now
            try:
                self.store._write(session.FILE, now)
            except OSError:
                pass            # a full disk: try again in a few seconds

    def save_settings(self) -> None:
        self.settings["open_tabs"] = [t.folder for t in self.tabs]
        self.settings["active_tab"] = self.tab_index
        self.settings["last_folder"] = self.current_folder
        self.store.save_settings(self.settings)

    def status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_undo(self, label: str, kind: str, pairs: list) -> None:
        self.undo = {"label": label, "kind": kind, "pairs": pairs} if pairs else None
        self.undo_btn.setText(label)
        self.undo_btn.setVisible(self.undo is not None)

    def busy(self, on: bool) -> None:
        self.working = max(0, self.working + (1 if on else -1))
        if self.working:
            self._spin_timer.start()
        else:
            self._spin_timer.stop()
            self.spinner.setText("")

    def _spin(self) -> None:
        self._spin_i = (self._spin_i + 1) % 8
        self.spinner.setText("⠋⠙⠹⠸⠼⠴⠦⠧"[self._spin_i])

    # ================================================================ workspace, views

    def set_workspace(self, ws: str, save: bool = True) -> None:
        if self.expanded:
            self.toggle_expanded()
        if hasattr(self, "typefind"):
            self.typefind.close()
        if hasattr(self, "guide") and ws != "browse":
            self.guide.close()
        self.workspace = ws
        self.switch.choose(ws)
        browse = ws == "browse"
        self.right_active = False
        self.center.setCurrentWidget(self.folder_split if browse else self.fav_page)
        self._mark_second()
        self._place_nav()
        self.fav_title_host.setVisible(not browse)
        self.sort_btn.setVisible(browse)
        self.group_btn.setVisible(browse)
        self.order_btn.setVisible(not browse)
        mode = self.settings["view"] if browse else self.settings["fav_view"]
        self.view_switch.choose(mode)
        self.settings["workspace"] = ws
        self.tab_strip.refresh()
        self.sidebar.mark()
        if not browse:
            self.rebuild_favorites()
        self._update_search_placeholder()
        self._update_card()
        self._selection_changed()
        if save:
            self.save_settings()
        self.active_canvas().setFocus()

    # ---- the second panel: Split View (a folder of its own) or Detail View (inside the folder picked on the left)

    def second_panel(self) -> str:
        return "" if not self.side_by_side() else "detail" if self.detail_view else "split"

    def _mark_second(self) -> None:
        now = self.second_panel()
        for mode, b in self.second_buttons.items():
            b.setEnabled(self.workspace == "browse")
            b.setChecked(mode == now)
        self._place_nav()

    def set_split_view(self, enabled: bool) -> None:
        self.set_second("split" if enabled else "")

    def set_second(self, mode: str, keep: bool = False) -> None:
        """keep: the app was just opened again, stay where the right side was."""
        if mode != self.second_panel():
            self.detail_view = mode == "detail"
            self.detail_pick = ""
            if self.right_pane is not None:
                self.right_pane.set_root("")
            if bool(mode) != self.side_by_side():
                self._open_second(bool(mode))
            if self.detail_view:
                self._activate_pane(False)
                self.show_pick(keep)
        self._mark_second()
        self.sidebar.mark()

    def _picked_folder(self) -> str:
        """The one folder that is picked on the left."""
        keys = self.canvas.selected_keys()
        return keys[0] if len(keys) == 1 and os.path.isdir(keys[0]) else ""

    def show_pick(self, keep: bool = False) -> None:
        pane = self.right_pane
        if not self.detail_view or pane is None:
            return
        pick = self._picked_folder()
        if not pick:
            self._detail_timer.stop()
            self.detail_pick = ""
            if self.right_active:
                self._activate_pane(False)
            if not pane.idle:
                pane.set_root("", idle=True)
            return
        if pick == self.detail_pick and not pane.idle:
            return
        self.detail_pick = pick
        inside = keep and plat.inside(pane.folder, pick)
        if not inside:
            pane.folder, pane.back, pane.forward = pick, [], []
        pane.set_root(pick)
        if not inside:
            pane.canvas.select([], notify=False)

    def _open_second(self, enabled: bool) -> None:
        if enabled:
            self.browse_page.setMinimumWidth(220)
            if self.expanded:
                self.toggle_expanded()
            if self.workspace != "browse":
                self.set_workspace("browse")
            if self.right_pane is None:
                other_tab = next((tab.folder for tab in self.tabs if not plat.same(tab.folder, self.current_folder)
                                  and os.path.isdir(tab.folder)), None)
                fallback = HOME if not plat.same(HOME, self.current_folder) else plat.parent(HOME)
                self.right_pane = SplitPane(self, _Context(self, right=True), other_tab or fallback)
                self.folder_split.addWidget(self.right_pane.widget)
                self.folder_split.setSizes([1, 1])
            self.right_pane.widget.show()
            self.right_pane.reload()
        elif self.right_pane is not None:
            self.right_pane.widget.hide()
            self.browse_page.setMinimumWidth(0)
            self.right_active = False
            self.canvas.setFocus()
        self._selection_changed()
        self.sidebar.mark()

    def _pane_nav(self, method: str, primary, *args) -> None:
        if self.right_active:
            getattr(self.right_pane, method)(*args)
        else:
            primary()

    def _pane_focus_changed(self, _old, focus) -> None:
        pane = self.right_pane
        if pane is None or focus is None or self.workspace != "browse" or self.expanded or pane.widget.isHidden():
            return
        if focus is pane.widget or pane.widget.isAncestorOf(focus):
            self._activate_pane(True)
        elif focus is self.search_field or self.browse_page.isAncestorOf(focus) or self.nav_host.isAncestorOf(focus):
            self._activate_pane(False)

    def _activate_pane(self, right: bool) -> None:
        right = right and not (self.right_pane is not None and self.right_pane.idle)
        if self.right_active != right:
            self.right_active = right
            if right:
                self.typefind.close()
            self._selection_changed(refresh_docks=False)
            self.sidebar.mark()

    def set_view(self, mode: str) -> None:
        key = "view" if self.workspace == "browse" else "fav_view"
        self.settings[key] = mode
        self.view_switch.choose(mode)
        (self.canvas if self.workspace == "browse" else self.fav_canvas).set_mode(mode)
        if self.workspace == "browse" and self.right_pane is not None:
            self.right_pane.canvas.set_mode(mode)
        self._update_strip()
        self.save_settings()

    def _icon_size(self, value: int) -> None:
        self.settings["icon_size"] = value
        self.canvas.set_tile_min(value)

    def set_sort(self, key: str, descending: bool | None = None) -> None:
        self.settings["sort"] = key
        if descending is not None:
            self.settings["descending"] = descending
        self.recompute(keep=True)
        if self.right_pane is not None:
            self.right_pane.reload()
        self.save_settings()

    def set_group(self, key: str) -> None:
        self.settings["group"] = key
        self.recompute(keep=True)
        self.save_settings()

    def set_fav_sort(self, key: str) -> None:
        self.settings["fav_sort"] = key
        self.rebuild_favorites()
        self.save_settings()

    def set_theme(self, name: str) -> None:
        self.settings["theme"] = name
        look.set_theme(name)
        self.save_settings()

    def _toggle_hidden(self) -> None:
        self.settings["show_hidden"] = self.a["hidden"].isChecked()
        self.load_folder(keep=True)
        if self.right_pane is not None:
            self.right_pane.reload()
        self.save_settings()

    def _split_moved(self, *_):
        sizes = self.split.sizes()
        if not self.expanded and len(sizes) == 3:
            self.settings["sidebar_width"] = sizes[0]
            self.settings["preview_width"] = sizes[2]

    def toggle_fill(self) -> None:
        """Fill the screen around the panel (maximise on KDE and Windows), and back."""
        if self.isFullScreen():
            self.showNormal()
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def toggle_full(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def toggle_expanded(self) -> None:
        self.expanded = not self.expanded
        self.sidebar.setVisible(not self.expanded)
        self.center.setVisible(not self.expanded)
        self.preview.set_expanded(self.expanded)
        if not self.expanded:
            self.split.setSizes([self.settings["sidebar_width"], 760, self.settings["preview_width"]])
            self.active_canvas().setFocus()

    def escape(self) -> None:
        if self.typefind.active:
            self.typefind.close()
            return
        if self.guide.visible():     # Esc closes the sub folder guide first (the search stays)
            self.guide.close()
            self.active_canvas().setFocus()
            return
        if self.cut_paths:
            self.cancel_cut()
        elif self.expanded:
            self.toggle_expanded()
        elif self.search_active():
            self.search_field.clear()
        elif self.selection_paths():
            self.active_canvas().select([])
        self.active_canvas().setFocus()

    def _page(self, delta: int) -> None:
        if not self.preview.pdf_step(delta):
            sb = self.active_canvas().verticalScrollBar()
            sb.setValue(sb.value() + delta * sb.pageStep())

    # ================================================================ folders & navigation

    def go(self, path: str, record: bool = True, select: list[str] | None = None) -> None:
        if not path:
            return
        path = plat.norm(path)
        if os.path.isfile(path):
            select = [path]
            path = plat.norm(os.path.dirname(path))
        if not os.path.isdir(path):
            self.status(f"“{os.path.basename(path)}” is not there any more")
            return
        self._activate_pane(False)
        if self.search_active():
            self.search_field.blockSignals(True)
            self.search_field.clear()
            self.search_field.blockSignals(False)
            self._end_search()
        if path != self.current_folder:
            self.tab.selection = self.canvas.selected_keys()
            if record:
                self.tab.back.append(self.current_folder)
                self.tab.forward.clear()
            self.tab.folder = path
            self.kind_filter = None
        if self.workspace != "browse":
            self.set_workspace("browse", save=False)
        self.load_folder(select=select)
        self.save_settings()

    def show_in_browse(self, path: str) -> None:
        self.open_on_side(path)

    # ---- Split View: the sidebar opens on the side you are working in

    def side_by_side(self) -> bool:
        """Two folders are on screen now (not the Favorites page)."""
        return self.workspace == "browse" and self.right_pane is not None and not self.right_pane.widget.isHidden()

    def use_side(self, right: bool) -> None:
        if self.side_by_side():
            self._activate_pane(right)
            self.active_canvas().setFocus()

    def open_on_side(self, path: str) -> None:
        if self.right_active and self.second_panel() == "split":
            if self.expanded:
                self.toggle_expanded()
            self.right_pane.show(path)
        else:
            self.go(path)

    def open_on_right(self, path: str) -> None:
        """Opens a folder in the right pane, in Split View."""
        self.set_split_view(True)
        self._activate_pane(True)
        self.open_on_side(path)

    def step_back(self) -> None:
        """Backspace: one step back from wherever you are, on the side in use."""
        if self.typefind.active:   # while typing a name it removes a letter
            self.typefind.key("backspace")
        elif self.expanded:
            self.toggle_expanded()
        elif self.search_active() and not self.right_active and not self.guide.visible():
            self.search_field.clear()
            self.active_canvas().setFocus()
        elif self.workspace == "favorites":
            self.set_workspace("browse")
        elif not (self.right_pane.back if self.right_active else self.tab.back):
            self.status("No earlier folder to go back to")
        else:
            self._pane_nav("go_back", self.go_back)

    def go_back(self) -> None:
        if self.tab.back:
            self.tab.forward.append(self.current_folder)
            target = self.tab.back.pop()
            came_from = self.current_folder
            self.tab.folder = target
            self.load_folder(select=[came_from])
            self.save_settings()

    def go_forward(self) -> None:
        if self.tab.forward:
            self.tab.back.append(self.current_folder)
            self.tab.folder = self.tab.forward.pop()
            self.load_folder()
            self.save_settings()

    def go_up(self) -> None:
        cur = self.current_folder
        parent = plat.parent(cur)
        if parent != cur:
            self.go(parent, select=[cur])

    def load_folder(self, select: list[str] | None = None, keep: bool = False) -> None:
        folder = self.current_folder
        if not os.path.isdir(folder):
            parent = folder
            while parent and not os.path.isdir(parent):
                up = plat.parent(parent)
                parent = "" if up == parent else up   # a drive that is gone: go home
            if items.on_drive(folder) and not items.on_drive(parent):   # the USB stick was taken out: go home
                parent = ""
            self.tab.folder = folder = parent or HOME
            self.status("The folder was moved or removed; showing the nearest folder")
        same = folder == self.loaded_folder
        if not same and hasattr(self, "typefind"):
            self.typefind.close()
        follow = not same and hasattr(self, "guide")
        self.items = list_folder(folder, self.settings["show_hidden"])
        self.item_map = {it.path: it for it in self.items}
        self.loaded_folder = folder
        for w in self.watcher.directories():
            self.watcher.removePath(w)
        self.watcher.addPath(folder)
        self.thumbs.forget_mosaics()
        self.ctx.delegate_counts_reset()
        keep_sel = self.canvas.selected_keys() if (same and keep) else (self.tab.selection if not same else [])
        self.recompute(keep=False)
        if select:
            norm = [os.path.realpath(s) for s in select]
            keys = [e.key for e in self.canvas.flat if os.path.realpath(e.key) in norm or e.key in select]
            self.canvas.select(keys, notify=False)
        elif keep_sel:
            self.canvas.select(keep_sel, notify=False)
            if same:
                self.canvas.verticalScrollBar().setValue(self.canvas.verticalScrollBar().value())
        self.crumbs.set_path(folder)
        self.back_btn.setEnabled(bool(self.tab.back))
        self.fwd_btn.setEnabled(bool(self.tab.forward))
        self.up_btn.setEnabled(not plat.is_root(folder))
        for mine, bar in zip(self.left_buttons, (self.back_btn, self.fwd_btn, self.up_btn)):
            mine.setEnabled(bar.isEnabled())
        self.left_address.setText(plat.native(folder))
        self.left_address.setToolTip(plat.native(folder) + "\nType a folder path and press Enter")
        self.setWindowTitle(f"{self.folder_name(folder)} — {APP_NAME}")
        self.tab_strip.refresh()
        self.sidebar.mark()
        self._update_search_placeholder()
        self._update_card()
        self._selection_changed()
        if follow:
            self.guide.folder_changed(folder)    # the sub folder guide follows you down

    def recompute(self, keep: bool = True) -> None:
        """Filter (kind chips), sort, group → the sections the work area shows."""
        searching = self.search_active()
        source = self.search_results if searching else self.items
        counts: dict[str, int] = {}
        for it in source:
            counts[it.category] = counts.get(it.category, 0) + 1
        if self.kind_filter and self.kind_filter not in counts:
            self.kind_filter = None
        shown = [it for it in source if not self.kind_filter or it.category == self.kind_filter]
        shown = sort_items(shown, self.settings["sort"], self.settings["descending"])
        group = self.settings["group"]
        sections: list[Section] = []
        if group == "kind":
            for cat in CATEGORIES:
                part = [it for it in shown if it.category == cat]
                if part:
                    sections.append(Section(CATEGORY_TITLES[cat], [self._entry(it, searching) for it in part]))
        elif group == "date":
            buckets: dict[tuple, list] = {}
            for it in shown:
                buckets.setdefault(date_group(it.modified), []).append(it)
            for (order, title), part in sorted(buckets.items()):
                sections.append(Section(title, [self._entry(it, searching) for it in part]))
        else:
            sections.append(Section(None, [self._entry(it, searching) for it in shown]))
        self.canvas.set_mode(self.settings["view"])
        self.canvas.tile_min = self.settings["icon_size"]
        if searching:
            self.canvas.empty_text = ("Searching…" if self.search_running else f"Nothing called “{self.search_text}” found")
        else:
            self.canvas.empty_text = "This folder is empty" if not self.items else "Nothing of this kind here"
        self.canvas.set_sections(sections, keep=keep)
        self._chips(counts, len(source))
        self._header()
        self.set_drop_texts()

    def _entry(self, it: Item, searching: bool) -> Entry:
        sub = self.short_path(it.parent) if searching else ""
        return Entry(it.path, it, sub=sub)

    def short_path(self, path: str) -> str:
        if plat.WIN:
            return plat.native(path)
        return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path

    def folder_name(self, folder: str) -> str:
        """Home, a folder's name, or the drive ("Local Disk (C:)")."""
        if plat.same(folder, HOME):
            return "Home"
        if plat.WIN and plat.is_root(folder):
            from .items import drive_title
            return drive_title(folder)
        return plat.name_of(folder) or "This PC"

    def _header(self) -> None:
        self._place_nav()
        if self.search_active():
            scope = dict(SCOPES)[self.search_scope]
            self.search_eyebrow.setText(f"Search  ·  {scope}")
            self.search_eyebrow.show()
            self.folder_title.setText(f"“{self.search_text.strip()}”")
            n = len(self.search_results)
            more = "  ·  searching…" if self.search_running else ("  ·  stopped at 3000" if self.search_limited else "")
            self.folder_path.setText(f"{plural(n, 'result')}{more}")
            self.folder_title.setCursor(Qt.CursorShape.ArrowCursor)
            self.folder_title.setToolTip("")
        else:
            self.search_eyebrow.hide()
            folder = self.current_folder
            self.folder_title.setText(self.folder_name(folder))
            self.folder_title.setCursor(Qt.CursorShape.PointingHandCursor)
            self.folder_title.setToolTip("Show the full path")
            parent = plat.parent(folder)
            fm = self.folder_path.fontMetrics()
            self.folder_path.setText(fm.elidedText(self.short_path(parent) if not plat.is_root(folder) else "",
                                                   Qt.TextElideMode.ElideLeft, max(80, self.folder_path.width())))

    def _chips(self, counts: dict[str, int], total: int) -> None:
        self.chips.clear()
        b = look.chip("All", total)
        b.setChecked(self.kind_filter is None)
        b.clicked.connect(lambda: self._set_kind(None))
        self.chips.addWidget(b)
        b.show()
        for cat in CATEGORIES:
            if counts.get(cat):
                c = look.chip(CATEGORY_TITLES[cat], counts[cat], CATEGORY_ICONS[cat])
                c.setChecked(self.kind_filter == cat)
                c.clicked.connect(lambda _=False, cat=cat: self._set_kind(cat))
                self.chips.addWidget(c)
                c.show()
        self.chips_host.setVisible(total > 0)
        self.chips_host.updateGeometry()
        self.chip_scroll.fit()

    def _set_kind(self, cat: str | None) -> None:
        self.kind_filter = cat
        self.recompute(keep=True)

    def set_drop_texts(self) -> None:
        look.set_drop_text(self.sort_btn, "Sort", dict(SORTS)[self.settings["sort"]].replace("Date ", "")
                           + (" ↓" if self.settings["descending"] else " ↑"))
        look.set_drop_text(self.group_btn, "Group", dict(GROUPS)[self.settings["group"]])
        look.set_drop_text(self.order_btn, "Order", dict(FAV_SORTS)[self.settings["fav_sort"]])

    # ================================================================ favorites

    def rebuild_favorites(self, keep: bool = True) -> None:
        favs = list(self.favorites)
        key = self.settings["fav_sort"]
        if key == "name":
            favs.sort(key=lambda f: f.title.casefold())
        elif key == "added":
            favs.sort(key=lambda f: f.added, reverse=True)
        elif key == "modified":
            favs.sort(key=lambda f: os.path.getmtime(f.path) if os.path.exists(f.path) else 0, reverse=True)
        folders = sum(1 for f in favs if os.path.isdir(f.path))
        if self.fav_filter == "folders":
            favs = [f for f in favs if os.path.isdir(f.path)]
        elif self.fav_filter == "files":
            favs = [f for f in favs if not os.path.isdir(f.path)]
        self.fav_canvas.set_mode(self.settings["fav_view"])
        self.fav_canvas.set_sections([Section(None, [Entry(f.path, fav=f) for f in favs])], keep=keep)
        self.fav_chips.clear()
        for k, title, n, icon_name in (("all", "All", len(self.favorites), None), ("folders", "Folders", folders, "folder"),
                                        ("files", "Files", len(self.favorites) - folders, "file")):
            c = look.chip(title, n, icon_name)
            c.setChecked(self.fav_filter == k)
            c.clicked.connect(lambda _=False, k=k: self._set_fav_filter(k))
            self.fav_chips.addWidget(c)
            c.show()
        self.set_drop_texts()

    def _set_fav_filter(self, k: str) -> None:
        self.fav_filter = k
        self.rebuild_favorites()

    def favorites_changed(self) -> None:
        self.store.save_favorites(self.favorites)
        self.sidebar.rebuild()
        self.rebuild_favorites()
        self._update_card()
        self._update_strip()
        self.preview.refresh()

    def add_favorites(self, paths: list[str]) -> None:
        added = []
        for p in paths:
            p = path_key(p)
            if os.path.exists(p) and not self.is_favorite(p):
                self.favorites.append(Favorite(path=p))
                added.append(p)
        if added:
            self.status(f"Added “{os.path.basename(added[0])}” to Favorites" if len(added) == 1
                        else f"Added {len(added)} favorites")
            self.favorites_changed()
        else:
            self.status("Already in Favorites")

    def remove_favorites(self, paths: list[str]) -> None:
        before = len(self.favorites)
        self.favorites = [f for f in self.favorites if f.path not in paths]
        removed = before - len(self.favorites)
        if removed:
            self.status("Removed from Favorites (the folder itself is untouched)")
            self.favorites_changed()

    def reorder_favorite(self, dragged: str, before: str) -> None:
        """Live reorder while dragging: the dragged favorite takes the other one's place."""
        if self.settings["fav_sort"] != "mine":
            self.settings["fav_sort"] = "mine"
            self.status("Order switched to My order")
        paths = [f.path for f in self.favorites]
        if dragged not in paths or before not in paths or dragged == before:
            return
        fav = self.favorites.pop(paths.index(dragged))
        idx = [f.path for f in self.favorites].index(before)
        if paths.index(dragged) <= paths.index(before):
            idx += 1
        self.favorites.insert(idx, fav)
        self.rebuild_favorites()
        self.sidebar.rebuild()

    def finish_favorite_drag(self) -> None:
        self.store.save_favorites(self.favorites)
        self.save_settings()
        self.status("Favorites order saved")

    def move_favorite(self, path: str, delta: int) -> None:
        paths = [f.path for f in self.favorites]
        if path not in paths:
            return
        i = paths.index(path)
        j = max(0, min(len(paths) - 1, i + delta))
        if i == j:
            return
        fav = self.favorites.pop(i)
        self.favorites.insert(j, fav)
        self.settings["fav_sort"] = "mine"
        self.favorites_changed()
        self.fav_canvas.select([path])

    def choose_folders_to_favorite(self) -> None:
        start = self.current_folder
        folder = QFileDialog.getExistingDirectory(self, "Add a folder to Favorites", start)
        if folder:
            self.add_favorites([folder])

    def _card_clicked(self) -> None:
        if self.workspace == "favorites":
            self.choose_folders_to_favorite()
            return
        paths = self.selection_paths() or [self.action_folder]
        if all(self.is_favorite(p) for p in paths):
            self.remove_favorites(paths)
        else:
            self.add_favorites(paths)

    def _update_card(self) -> None:
        if self.workspace == "favorites":
            self.card.setText(" Add folder…")
            look.set_card_icon(self.card, "plus")
            return
        paths = self.selection_paths() or [self.action_folder]
        if all(self.is_favorite(p) for p in paths):
            self.card.setText(" In Favorites")
        else:
            self.card.setText(" Add to Favorites")
        look.set_card_icon(self.card, "star")

    # ================================================================ selection

    def _left_selection_changed(self) -> None:
        self._activate_pane(False)
        self._selection_changed()

    def _selection_changed(self, refresh_docks: bool = True) -> None:
        if self.detail_view and self.workspace == "browse" and self._picked_folder() != self.detail_pick:
            self._detail_timer.start()
        paths = self.selection_paths()
        if self.workspace == "browse":
            items = [self.item_map.get(p) or make_item(p) for p in paths]
            items = [i for i in items if i is not None]
            folder_item = make_item(self.action_folder) if not items else None
            self.preview.show_items(items, folder_item)
            total = len(self.active_canvas().flat)
            size = sum(i.size or 0 for i in items if not i.is_dir)
            parts = [plural(total, "item")]
            if items:
                parts.append(f"{len(items)} selected")
                if size:
                    parts.append(fmt_size(size))
            self.counts.setText("  ·  ".join(parts))
        else:
            items = [make_item(p) for p in paths]
            items = [i for i in items if i is not None]
            self.preview.show_items(items, None)
            self.counts.setText(f"{plural(len(self.favorites), 'favorite')}" + (f"  ·  {len(items)} selected" if items else ""))
        if refresh_docks:
            self._update_strip()
        self._update_card()

    def select_all(self) -> None:
        self.active_canvas().select_all()

    def _media_items(self) -> list[Item]:
        if self.workspace != "browse":
            return []
        return [e.item for e in self.active_canvas().flat if e.item and e.item.category in ("video", "audio")]

    def media_nav(self, path: str) -> tuple[bool, bool]:
        """Whether there is a previous or next video/audio file in the current list."""
        media = self._media_items()
        idx = next((i for i, it in enumerate(media) if it.path == path), -1)
        if idx < 0:
            return False, False
        return idx > 0, idx < len(media) - 1

    def step_media(self, delta: int, autoplay: bool = False) -> bool:
        """Select the previous (-1) or next (+1) video/audio file in the current list."""
        media = self._media_items()
        if not media:
            return False
        cur_path = self.preview.current.path if self.preview.current else None
        idx = next((i for i, it in enumerate(media) if it.path == cur_path), -1)
        if idx < 0:
            target = media[0] if delta >= 0 else media[-1]
        else:
            nxt = idx + delta
            if nxt < 0 or nxt >= len(media):
                return False
            target = media[nxt]
        if autoplay:
            self.preview.video.arm_autoplay()
        canvas = self.active_canvas()
        canvas.select([target.path])
        canvas.ensure_visible(target.path)
        return True

    def _update_strip(self) -> None:
        """Fill the floating dock: the selection's actions (or this folder's) and the size slider."""
        if not hasattr(self, "dock"):
            return
        browse = self.workspace == "browse"
        self._fill_dock(self.dock if browse else self.fav_dock, self.canvas if browse else self.fav_canvas, browse)
        (self.fav_dock if browse else self.dock).hide()
        if browse and self.right_pane is not None and not self.right_pane.widget.isHidden() and not self.right_pane.idle:
            self._fill_dock(self.right_pane.dock, self.right_pane.canvas, True, right=True)

    def _fill_dock(self, dock: FloatingDock, canvas: ItemCanvas, browse: bool, right: bool = False) -> None:
        sel = canvas.selected_keys
        paths = sel()
        folder = self.right_pane.folder if right else self.current_folder
        D = DockItem
        is_dir = [os.path.isdir(p) for p in paths]
        if browse and not paths:
            searching = not right and self.search_active()
            label = "This folder"
            items = [D("new", "New Folder…", "folder-plus", lambda: self.new_folder(into=folder), "New", enabled=not searching),
                     D("paste", "Paste here", "clipboard-paste", lambda: self.paste(into=folder), "Paste", enabled=not searching),
                     D("dolphin", f"Open in {plat.FILE_MANAGER}", "folder-search",
                       lambda: apps.open_folder(folder), plat.FILE_MANAGER),
                     D("path", "Copy Path", "link", lambda: self.copy_paths([folder]), "Path")]
        elif browse:
            label = f"{len(paths)} selected"
            items = [D("open", "Open", "external-link", lambda: self.open_paths(sel(), right=right)),
                     D("enlarge", "Enlarge", "maximize-2", self.toggle_expanded, help="Enlarge the preview (Space bar)")]
            if all(self.is_favorite(p) for p in paths):
                items.append(D("fav", "Remove from Favorites", "star", lambda: self.remove_favorites(sel()), "Unfavorite"))
            else:
                items.append(D("fav", "Add to Favorites", "star", lambda: self.add_favorites(sel()), "Favorite"))
            if all(is_dir):
                items.append(D("color", "Color…", "palette", lambda: self.choose_color(sel()), help="Give the folders a color"))
            if any(ops.can_unzip(p) for p in paths):
                items.append(D("unzip", "Unzip", "package-open", lambda: self.unzip(sel())))
            if all(ops.can_combine(p) for p in paths) and not any(is_dir):
                items.append(D("pdf", "One PDF…", "file-stack", lambda: self.combine(sel()), "PDF"))
            items.append(D("zip", "Zip", "file-archive", lambda: self.compress(sel())))
            if len(paths) == 1:
                items.append(D("rename", "Rename…", "pencil", lambda: self.rename(sel(), canvas), "Rename"))
            else:
                items.append(D("rename", "Rename in Series…", "pencil", lambda: self.rename_series(sel(), canvas=canvas), "Series",
                               "One name for all, numbered 1, 2, 3… in the order of the list"))
            items += [D("cut", "Cut", "scissors", lambda: self.cut_selection(sel()), help="Cut: Paste in another folder moves them there"),
                      D("copy", "Copy", "copy", lambda: self.copy_selection(sel())),
                      D("reveal", "Show in Folder", "folder-search", lambda: self.reveal(sel()), "Reveal"),
                      D("trash", f"Move to {plat.TRASH}", "trash", lambda: self.trash_paths(sel()), "Delete" if plat.WIN else "Trash")]
        elif not paths:
            label = "Favorites"
            items = [D("add", "Add folder…", "plus", self.choose_folders_to_favorite, "Add"),
                     D("browse", "Browse folders", "folder", lambda: self.set_workspace("browse"), "Browse")]
        else:
            label = f"{len(paths)} selected"
            items = [D("open", "Open", "external-link", lambda: self.open_paths(sel(), right=right))]
            if len(paths) == 1 and is_dir[0]:
                items.append(D("browse", "Show in Browse", "folder-open", lambda: self.show_in_browse(sel()[0]), "Browse"))
            if len(paths) == 1 and self.settings["fav_sort"] == "mine":
                items += [D("left", "Move earlier", "chevron-left", lambda: self.move_favorite(sel()[0], -1), "Earlier"),
                          D("right", "Move later", "chevron-right", lambda: self.move_favorite(sel()[0], 1), "Later")]
            if all(is_dir):
                items.append(D("color", "Color…", "palette", lambda: self.choose_color(sel())))
            items += [D("reveal", "Show in Folder", "folder-search", lambda: self.reveal(sel()), "Reveal"),
                      D("remove", "Remove from Favorites", "star", lambda: self.remove_favorites(sel()), "Remove")]
        mode = self.settings["view"] if browse else self.settings["fav_view"]
        if mode == "list":
            size, lo, hi, cb, tip = self.settings["list_size"], 20, 72, self._list_size, "Size of the rows"
        elif browse:
            size, lo, hi, cb, tip = self.settings["icon_size"], 96, 300, self._icon_size, "Size of the files and folders"
        else:
            size, lo, hi, cb, tip = self.settings["fav_card_size"], 160, 380, self._card_size, "Size of the cards"
        if right:
            size, cb = self.right_pane.dock_size(mode)
        dock.set_items(label, items, size, lo, hi, cb, tip)

    def _list_size(self, value: int) -> None:
        self.settings["list_size"] = value
        self.canvas.relayout()
        self.fav_canvas.relayout()

    def _card_size(self, value: int) -> None:
        self.settings["fav_card_size"] = value
        self.fav_canvas.set_tile_min(value)

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        for b in self.second_buttons.values():      # only the icons when there is little room
            b.setText("" if self.width() < 1300 else " " + b.accessibleName())
        QTimer.singleShot(0, self._refit_strip)

    def _refit_strip(self) -> None:
        if hasattr(self, "typefind") and self.typefind.active:
            self.typefind.place()
        if hasattr(self, "guide") and self.guide.visible():
            self.guide.place()
        for dock in (self.dock, self.fav_dock):
            if dock.isVisible():
                dock.fit()
        self._header()

    # ================================================================ opening

    def _browse_activated(self, key: str, mods) -> None:
        it = self.item_map.get(key) or make_item(key)
        if it is None:
            return
        if it.is_dir:
            if mods & Qt.KeyboardModifier.ControlModifier:
                self.new_tab(it.path)
            else:
                self.go(it.path)
        else:
            self.open_paths([it.path])

    def _fav_activated(self, key: str, mods) -> None:
        if os.path.isdir(key):
            if mods & Qt.KeyboardModifier.ControlModifier:
                self.new_tab(key)
            else:
                self.show_in_browse(key)
        elif os.path.exists(key):
            self.open_paths([key])
        else:
            self.status("This favorite is not found — it was moved, or its drive is not connected")

    def open_paths(self, paths: list[str], *, right: bool | None = None) -> None:
        if not paths:
            return
        dirs = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if os.path.isfile(p)]
        if len(dirs) == 1 and not files:
            use_right = self.right_active if right is None else right
            if use_right:
                self.right_pane.go(dirs[0])
            else:
                self.go(dirs[0])
            return
        for d in dirs[1:] if not files else dirs:
            self.new_tab(d)
        archives = [f for f in files if ops.can_unzip(f) and f not in self._mapped(files)]
        if archives:
            self.unzip(archives)
        rest = [f for f in files if f not in archives]
        for f in rest:
            app_id = self.settings["open_with"].get(os.path.splitext(f)[1].lstrip(".").lower())
            app = apps.all_apps().get(app_id) if app_id else None
            if app is not None:
                apps.launch(app, [f])
            else:
                apps.open_default([f])
        if rest:
            self.status(f"Opening “{os.path.basename(rest[0])}”…" if len(rest) == 1 else f"Opening {len(rest)} files…")

    def _mapped(self, files: list[str]) -> list[str]:
        return [f for f in files if os.path.splitext(f)[1].lstrip(".").lower() in self.settings["open_with"]]

    def _open_selection_in_tab(self) -> None:
        for p in self.selection_paths():
            if os.path.isdir(p):
                self.new_tab(p)

    def show_open_with(self, paths: list[str]) -> None:
        files = [p for p in paths if os.path.isfile(p)]
        if not files:
            self.status("Open With… is for files")
            return
        ext = os.path.splitext(files[0])[1].lstrip(".").lower()
        d = dialogs.OpenWithDialog(self, files[0], self.settings["open_with"].get(ext, ""))
        if not d.exec():
            if getattr(d, "use_windows", False):   # "More apps…": Windows' own box, which can set the default
                apps.windows_open_with(files[0])
            return
        app = d.chosen()
        if app is None:
            return
        apps.launch(app, files)
        msg = f"Opened with {app.name}"
        if ext and d.always.isChecked():
            self.settings["open_with"][ext] = app.id
            self.save_settings()
            same_everywhere = apps.set_default(app, files[0])
            msg = (f"From now on .{ext} files open with {app.name}, here and in {plat.FILE_MANAGER}" if same_everywhere
                   else f"From now on .{ext} files open with {app.name} in Nour Files")
        self.status(msg)

    def reveal(self, paths: list[str]) -> None:
        apps.reveal(paths)

    def copy_paths(self, paths: list[str]) -> None:
        data = QMimeData()
        data.setText("\n".join(plat.native(p) for p in paths))
        self._set_clipboard(data)
        self.status("Copied the path" if len(paths) == 1 else f"Copied {len(paths)} paths")

    # ================================================================ tabs

    def capture_tab(self) -> None:
        self.tab.selection = self.canvas.selected_keys()
        self.tab.scroll = self.canvas.verticalScrollBar().value()

    def select_tab(self, i: int) -> None:
        if i == self.tab_index:
            if self.workspace != "browse":
                self.set_workspace("browse")
            return
        self.capture_tab()
        self.guide.close()
        self._activate_pane(False)
        self.tab_index = i
        if self.search_active():
            self.search_field.clear()
        self.kind_filter = None
        self.load_folder(select=self.tab.selection)
        self.canvas.verticalScrollBar().setValue(self.tab.scroll)
        if self.workspace != "browse":
            self.set_workspace("browse", save=False)
        self.tab_strip.refresh()
        self.save_settings()

    def new_tab(self, path: str | None = None) -> None:
        self.capture_tab()
        self.guide.close()
        self._activate_pane(False)
        self.tabs.append(Tab(plat.norm(path) if path else self.current_folder))
        self.tab_index = len(self.tabs) - 1
        self.tab_strip.rebuild()
        self.kind_filter = None
        if self.search_active():
            self.search_field.clear()
        self.load_folder()
        if self.workspace != "browse":
            self.set_workspace("browse", save=False)
        self.save_settings()
        QTimer.singleShot(0, lambda: self.tab_strip.area.ensureWidgetVisible(self.tab_strip.pills[-1]))

    def close_tab(self, i: int) -> None:
        if len(self.tabs) <= 1:
            return
        self.guide.close()
        if i != self.tab_index:
            self.capture_tab()
        self.tabs.pop(i)
        if i < self.tab_index or self.tab_index >= len(self.tabs):
            self.tab_index = max(0, self.tab_index - 1)
        self.tab_strip.rebuild()
        self.load_folder(select=self.tab.selection)
        self.save_settings()

    def close_other_tabs(self, i: int) -> None:
        self.guide.close()
        keep = self.tabs[i]
        self.tabs = [keep]
        self.tab_index = 0
        self.tab_strip.rebuild()
        self.load_folder(select=keep.selection)
        self.save_settings()

    def show_next_tab(self, delta: int) -> None:
        if len(self.tabs) > 1:
            self.select_tab((self.tab_index + delta) % len(self.tabs))

    # ================================================================ menus

    def _menu(self) -> object:
        return look.nour_menu(self)

    @staticmethod
    def _amp(text: str) -> str:
        return text.replace("&", "&&")

    def _browse_menu(self, key, pos: QPoint) -> None:
        if key is None:
            self.background_menu(pos)
        else:
            self.item_menu(self.selection_paths() or [key], pos, key)

    def item_menu(self, paths: list[str], pos: QPoint, key: str | None = None) -> None:
        self.build_item_menu(paths, key).exec(pos)

    def build_item_menu(self, paths: list[str], key: str | None = None):
        m = self._menu()
        dirs = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if not os.path.isdir(p)]
        clicked = key or paths[0]
        m.addAction("Open", lambda: self.open_paths(paths))
        if len(files) == 1 and not dirs:
            m.addAction("Open With…", lambda: self.show_open_with(files))
        if apps.can_wallpaper(clicked):
            m.addAction("Set as Desktop Wallpaper", lambda: self.set_wallpaper(clicked))
        if dirs:
            m.addAction("Open in New Tab" if len(dirs) == 1 else f"Open {len(dirs)} in New Tabs",
                        lambda: [self.new_tab(d) for d in dirs])
        m.addSeparator()
        if any(ops.can_unzip(p) for p in paths):
            m.addAction("Unzip Here", lambda: self.unzip(paths))
        if files and not dirs and all(ops.can_combine(p) for p in files) and not (len(files) == 1 and files[0].lower().endswith(".pdf")):
            m.addAction("Make a PDF of This Photo…" if len(files) == 1 else f"Combine {len(files)} Files into One PDF…",
                        lambda: self.combine(files))
        m.addAction(f"Compress “{self._amp(os.path.basename(paths[0]))}” into a Zip" if len(paths) == 1
                    else f"Compress {len(paths)} items into a Zip", lambda: self.compress(paths))
        m.addSeparator()
        m.addAction("Cut", lambda: self.cut_selection(paths))
        m.addAction("Copy", lambda: self.copy_selection(paths))
        clip_paths, clip_cut = self._clipboard_files()
        if len(dirs) == 1 and not files and clip_paths:
            m.addAction(("Paste Into — Move " if clip_cut else "Paste Into “") +
                        (f"{plural(len(clip_paths), 'item')}" if clip_cut else f"{self._amp(os.path.basename(dirs[0]))}”"),
                        lambda: self.paste(into=dirs[0]))
            if not clip_cut:
                m.addAction("Move Copied Items Into", lambda: self.paste(into=dirs[0], force_move=True))
        m.addSeparator()
        if len(paths) == 1:
            m.addAction("Rename…", lambda: self.rename(paths))
        else:
            m.addAction(f"Rename {len(paths)} Items in a Series…", lambda: self.rename_series(paths))
        if dirs and not files:
            m.addAction("Color…", lambda: self.choose_color(dirs))
        if all(self.is_favorite(p) for p in paths):
            m.addAction("Remove from Favorites", lambda: self.remove_favorites(paths))
        else:
            m.addAction("Add to Favorites", lambda: self.add_favorites(paths))
        m.addAction("Show in Folder", lambda: self.reveal(paths))
        m.addAction("Copy Path", lambda: self.copy_paths(paths))
        m.addSeparator()
        m.addAction(f"Move to {plat.TRASH}", self.trash_selection)
        self._add_properties(m, paths)
        return m

    def background_menu(self, pos: QPoint) -> None:
        m = self._menu()
        searching = self.search_active() and not self.right_active
        clip_paths, clip_cut = self._clipboard_files()
        paste = m.addAction(f"Paste — Move {plural(len(clip_paths), 'Item')} Here" if clip_cut and clip_paths else "Paste",
                            lambda: self.paste())
        paste.setEnabled(bool(clip_paths) and not searching)
        here = m.addAction("Move Here", lambda: self.paste(force_move=True))
        here.setEnabled(bool(clip_paths) and not clip_cut and not searching)
        m.addSeparator()
        m.addAction("New Folder…", lambda: self.new_folder()).setEnabled(not searching)
        m.addAction("Select All", self.select_all)
        m.addSeparator()
        if self.is_favorite(self.action_folder):
            m.addAction("Remove This Folder from Favorites", lambda: self.remove_favorites([self.action_folder]))
        else:
            m.addAction("Add This Folder to Favorites", lambda: self.add_favorites([self.action_folder]))
        m.addAction("Color of This Folder…", lambda: self.choose_color([self.action_folder]))
        m.addAction(f"Open in {plat.FILE_MANAGER}", lambda: apps.open_folder(self.action_folder))
        m.addAction("Copy Path", lambda: self.copy_paths([self.action_folder]))
        self._add_properties(m, [self.action_folder])
        m.exec(pos)

    def _fav_canvas_menu(self, key, pos: QPoint) -> None:
        if key is None:
            m = self._menu()
            m.addAction("Add Folder…", self.choose_folders_to_favorite)
            m.addAction("Select All", self.select_all)
            m.exec(pos)
        else:
            self.favorite_menu(self.fav_canvas.selected_keys() or [key], pos)

    def favorite_menu(self, paths: list[str], pos: QPoint) -> None:
        self.build_favorite_menu(paths).exec(pos)

    def build_favorite_menu(self, paths: list[str]):
        m = self._menu()
        p0 = paths[0]
        dirs = [p for p in paths if os.path.isdir(p)]
        m.addAction("Open", lambda: self.open_paths(paths) if len(paths) > 1 else self._fav_activated(p0, Qt.KeyboardModifier(0)))
        if len(paths) == 1 and os.path.isfile(p0):
            m.addAction("Open With…", lambda: self.show_open_with([p0]))
        if len(paths) == 1 and apps.can_wallpaper(p0):
            m.addAction("Set as Desktop Wallpaper", lambda: self.set_wallpaper(p0))
        if dirs:
            m.addAction("Open in New Tab", lambda: [self.new_tab(d) for d in dirs])
            if len(paths) == 1:
                m.addAction("Open on the Right Side", lambda: self.open_on_right(p0))
            m.addAction("Color…", lambda: self.choose_color(dirs))
        m.addAction("Show in Folder", lambda: self.reveal(paths))
        if len(paths) == 1:
            m.addSeparator()
            m.addAction("Move Up", lambda: self.move_favorite(p0, -1))
            m.addAction("Move Down", lambda: self.move_favorite(p0, 1))
        m.addSeparator()
        m.addAction("Remove from Favorites", lambda: self.remove_favorites(paths))
        self._add_properties(m, paths)
        return m

    def _add_properties(self, m, paths: list[str]) -> None:
        """Last in every right-click menu, in red."""
        m.addSeparator()
        a = m.addAction(f"Properties of {len(paths)} Items…" if len(paths) > 1 else "Properties…", lambda: self.show_properties(paths))
        a.setProperty("danger", True)

    def show_properties(self, paths: list[str] | None = None) -> None:
        paths = paths or self.selection_paths() or [self.action_folder]
        properties.PropertiesDialog(self, paths).exec()

    def preview_menu(self, it, pos: QPoint) -> None:
        """Right-click on the big picture in the preview panel."""
        m = self.build_preview_menu(it)
        if m is not None:
            m.exec(pos)

    def build_preview_menu(self, it):
        if it is None:  # several items: the same menu as in the list
            paths = self.selection_paths()
            return self.build_item_menu(paths) if paths else None
        m = self._menu()
        folder_itself = it.is_dir and it.path == self.action_folder and not self.selection_paths()
        if it.is_dir:
            if not folder_itself:
                m.addAction("Open", lambda: self.open_paths([it.path]))
            m.addAction("Open in New Tab", lambda: self.new_tab(it.path))
            m.addAction("Color…", lambda: self.choose_color([it.path]))
        else:
            m.addAction("Open", lambda: self.open_paths([it.path]))
            m.addAction("Open With…", lambda: self.show_open_with([it.path]))
        if apps.can_wallpaper(it.path):
            m.addSeparator()
            m.addAction("Set as Desktop Wallpaper", lambda: self.set_wallpaper(it.path))
        m.addSeparator()
        if not folder_itself:
            m.addAction("Smaller" if self.expanded else "Enlarge", self.toggle_expanded)
            m.addAction("Copy", lambda: (self._set_clipboard(ops.clipboard_data([it.path], cut=False)),
                                         self.status(f"Copied “{it.name}”")))
        m.addAction("Copy Path", lambda: self.copy_paths([it.path]))
        m.addSeparator()
        if self.is_favorite(it.path):
            m.addAction("Remove from Favorites", lambda: self.remove_favorites([it.path]))
        else:
            m.addAction("Add to Favorites", lambda: self.add_favorites([it.path]))
        m.addAction("Show in Folder", lambda: self.reveal([it.path]))
        self._add_properties(m, [it.path])
        return m

    # ================================================================ desktop wallpaper

    def set_wallpaper(self, path: str) -> None:
        if not apps.can_wallpaper(path):
            self.status("Desktop wallpaper needs a photo (JPEG, PNG, WebP…)")
            return
        name = os.path.basename(path)
        self.status(f"Setting “{name}” as the desktop wallpaper…")
        self.busy(True)

        def done(result):
            self.busy(False)
            if isinstance(result, Exception):
                self.status(f"Could not set the wallpaper: {result}")
            else:
                self.status(f"“{name}” is now your desktop wallpaper")
        self.bg.run(apps.set_wallpaper, path, done=done)

    def open_trash(self) -> None:
        if plat.WIN:   # the Recycle Bin is not a folder: File Explorer shows it
            apps.open_recycle_bin()
            return
        tdir = trash_dir()
        os.makedirs(tdir, exist_ok=True)
        self.open_on_side(tdir)

    def trash_menu(self, pos: QPoint) -> None:
        if plat.WIN:
            m = self._menu()
            m.addAction("Open Recycle Bin", apps.open_recycle_bin)
            m.addSeparator()
            empty = m.addAction("Empty Recycle Bin…", lambda: apps.empty_recycle_bin(int(self.winId())))
            empty.setEnabled(apps.recycle_bin_count() > 0)
            m.exec(pos)
            return
        tdir = trash_dir()
        m = self._menu()
        m.addAction("Open Trash", self.open_trash)
        m.addAction("Open in New Tab", lambda: (os.makedirs(tdir, exist_ok=True), self.new_tab(tdir)))
        m.addSeparator()
        empty = m.addAction("Empty Trash…", self.empty_trash)
        try:
            has_items = os.path.isdir(tdir) and any(os.scandir(tdir))
        except OSError:
            has_items = False
        empty.setEnabled(has_items)
        m.exec(pos)

    def empty_trash(self) -> None:
        import shutil
        from PySide6.QtWidgets import QMessageBox
        tdir = trash_dir()
        if not os.path.isdir(tdir):
            return
        reply = QMessageBox.question(
            self, "Empty Trash",
            "Permanently delete every item in the Trash? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        info_dir = os.path.join(os.path.dirname(tdir), "info")
        failed = 0
        for folder in (tdir, info_dir):
            if not os.path.isdir(folder):
                continue
            try:
                for entry in os.scandir(folder):
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            shutil.rmtree(entry.path)
                        else:
                            os.unlink(entry.path)
                    except OSError:
                        failed += 1
            except OSError:
                failed += 1
        self.status("Trash emptied" if not failed else f"Emptied Trash ({failed} items could not be removed)")
        if self.current_folder == tdir:
            self.load_folder(keep=False)

    def place_menu(self, path: str, pos: QPoint) -> None:
        self.build_place_menu(path).exec(pos)

    def build_place_menu(self, path: str):
        m = self._menu()
        m.addAction("Open in New Tab", lambda: self.new_tab(path))
        m.addAction("Open on the Right Side", lambda: self.open_on_right(path))
        m.addAction("Color…", lambda: self.choose_color([path]))
        if not self.is_favorite(path):
            m.addAction("Add to Favorites", lambda: self.add_favorites([path]))
        drive = next((d for d in self.known_drives if d.path == path), None)
        if drive is not None and eject.can(path):
            m.addSeparator()
            m.addAction(f"Eject “{self._amp(drive.title)}”", lambda: self.eject_drive(drive))
        self._add_properties(m, [path])
        return m

    def eject_drive(self, drive) -> None:
        """Lets go of everything on the drive, then ejects it safely; goes back when that did not work."""
        root = drive.path
        if self.ejecting:
            return
        if any(c.job.phase in ("counting", "copying") and any(plat.inside(p, root) for p in [c.job.dest, *c.job.sources]) for c in self.copies.cards):
            self.say(f"“{drive.title}” is still copying. Eject it when the copy is finished.", bad=True)
            return
        self.ejecting = drive.title
        left = self.current_folder if plat.inside(self.current_folder, root) else ""
        right = self.right_pane.folder if self.right_pane is not None and plat.inside(self.right_pane.folder, root) else ""
        if self.expanded:
            self.toggle_expanded()
        if any(plat.inside(p, root) for p in self.fav_canvas.selected_keys()):
            self.fav_canvas.select([])
        if left:
            self.tab.folder = HOME
            self.load_folder()
        if right:
            self.right_pane.folder = HOME
            self.right_pane.reload(keep=False)
        self._selection_changed()               # the preview lets go of its file
        self.status(f"Ejecting “{drive.title}”…")
        self.busy(True)

        def done(why):
            self.busy(False)
            self.ejecting = ""
            if isinstance(why, Exception):
                why = str(why)
            if not why:
                now = [d for d in self.known_drives if d.path != root]
                if len(now) != len(self.known_drives):
                    self.drives_changed(now)
                    self.drive_watch.seen(now)
                self.say(f"“{drive.title}” is ejected. You can take it out now.")
                return
            if left and self.current_folder == HOME:
                self.tab.folder = left
                self.load_folder()
            if right and self.right_pane.folder == HOME:
                self.right_pane.folder = right
                self.right_pane.reload(keep=False)
            self.say(f"“{drive.title}” is not ejected: {why}. Close it, then eject again." if "open" in why else f"“{drive.title}” is not ejected: {why}", bad=True)
        self.bg.run(eject.eject, root, done=done)

    def say(self, text: str, bad: bool = False) -> None:
        """A clear message near the bottom of the window for a few seconds, also in the status line."""
        self.status(text)
        old = getattr(self, "toast", None)
        if old is not None:
            old.hide()
            old.deleteLater()
        t = self.toast = QLabel(text, self)
        t.setTextFormat(Qt.TextFormat.PlainText)
        t.setFont(look.ui(13))
        t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        t.setStyleSheet("background: rgba(42, 42, 42, 242); color: #ffffff; border: 1px solid rgba(255, 255, 255, 30); border-radius: 18px; padding: 9px 18px;")
        t.adjustSize()
        t.move((self.width() - t.width()) // 2, self.height() - t.height() - 100)
        t.show()
        t.raise_()

        def away():
            if self.toast is t:
                self.toast = None
                t.hide()
                t.deleteLater()
        QTimer.singleShot(8000 if bad else 5000, t, away)

    def tab_menu(self, i: int, pos: QPoint) -> None:
        m = self._menu()
        path = self.tabs[i].folder
        m.addAction("Close Tab", lambda: self.close_tab(i)).setEnabled(len(self.tabs) > 1)
        m.addAction("Close Other Tabs", lambda: self.close_other_tabs(i)).setEnabled(len(self.tabs) > 1)
        m.addSeparator()
        m.addAction("Color…", lambda: self.choose_color([path]))
        if not self.is_favorite(path):
            m.addAction("Add to Favorites", lambda: self.add_favorites([path]))
        m.addAction("Show in Folder", lambda: self.reveal([path]))
        self._add_properties(m, [path])
        m.exec(pos)

    # ================================================================ moving files

    def _canvas_drop(self, paths: list[str], target: str, mods) -> None:
        self.drop_into(paths, target or self.current_folder, mods)

    def drop_into(self, paths: list[str], folder: str, mods=None) -> None:
        mode = "auto"
        if mods is not None:
            if mods & Qt.KeyboardModifier.ControlModifier:
                mode = "copy"
            elif mods & Qt.KeyboardModifier.ShiftModifier:
                mode = "move"
        self.transfer(paths, folder, mode)

    def transfer(self, paths: list[str], folder: str, mode: str, after=None) -> None:
        valid, reason = ops.check_targets(paths, folder)
        if not valid:
            self.status(reason)
            return
        verb = {"copy": "Copying", "move": "Moving"}.get(mode, "Moving")
        self.status(f"{verb} {plural(len(valid), 'item')} into {os.path.basename(folder) or folder}…")
        self.busy(True)
        job = copying.Job(valid, folder, mode)
        if job.to_copy:                 # a move on the same drive is instant and needs no window
            self.copies.start(job)

        def done(result):
            self.busy(False)
            if job.to_copy:
                self.copies.finished(job, result)
            if isinstance(result, Exception):
                self.status(f"Could not move: {result}")
                return
            moved, copied, failed = result["moved"], result["copied"], result["failed"]
            for a, b in moved:
                self.follow_move(a, b)
            name = os.path.basename(folder) or folder
            parts = []
            if len(moved) == 1:
                parts.append(f"Moved “{os.path.basename(moved[0][0])}” into {name}")
            elif moved:
                parts.append(f"Moved {len(moved)} items into {name}")
            if len(copied) == 1:
                parts.append(f"Copied “{os.path.basename(copied[0])}” into {name}")
            elif copied:
                parts.append(f"Copied {len(copied)} items into {name}")
            if failed:
                parts.append(f"{len(failed)} could not be {'copied' if job.to_copy else 'moved'}: {failed[0]}")
            if result["stopped"]:
                parts.append(f"Stopped · {len(moved) + len(copied)} of {len(valid)} are in {name}")
            self.status("  ·  ".join(parts))
            if moved:
                self.set_undo("Undo move", "move", moved)
            self.load_folder(keep=True, select=[b for _, b in moved] + copied
                             if plat.same(os.path.abspath(folder), self.current_folder) else None)
            if after:
                after(result)
        self.bg.run(job.run, done=done)

    def follow_move(self, old: str, new: str) -> None:
        """Favorites and folder colours follow a moved or renamed folder."""
        changed = False
        for f in self.favorites:
            if f.path == old or f.path.startswith(old + "/"):
                f.path = new + f.path[len(old):]
                changed = True
        for key in list(self.colors):
            if key == old or key.startswith(old + "/"):
                self.colors[new + key[len(old):]] = self.colors.pop(key)
                self.store.save_colors(self.colors)
        for t in self.tabs:
            if t.folder == old or t.folder.startswith(old + "/"):
                t.folder = new + t.folder[len(old):]
        if self.right_pane is not None:
            self.right_pane.follow_move(old, new)
        self.cut_paths.discard(old)
        if changed:
            self.store.save_favorites(self.favorites)
            self.sidebar.rebuild()
            self.rebuild_favorites()

    def undo_last(self) -> None:
        u = self.undo
        if not u:
            self.status("Nothing to undo")
            return
        self.set_undo("", "", [])
        if u["kind"] == "series":
            back = ops.move_two_phase([(b, a) for a, b in u["pairs"]])
            self._follow_steps(back["steps"])
            self.status(f"Put back the old names of {len(back['done'])} items" if not back["failed"]
                        else f"Put back {len(back['done'])} names · could not: {back['failed'][0]}")
            self.load_folder(keep=True, select=[b for _, b in back["done"]] or None)
            return
        self.busy(True)
        fn = ops.put_back if u["kind"] == "trash" else ops.undo_moves

        def done(result):
            self.busy(False)
            if isinstance(result, Exception):
                self.status(f"Could not undo: {result}")
                return
            for now, original in result["back"]:
                self.follow_move(now, original)
            if result["failed"]:
                self.status(f"Could not undo: {result['failed'][0]}")
            else:
                self.status("Put back" if u["kind"] == "trash" else "Moved back")
            self.load_folder(keep=True, select=[o for _, o in result["back"]] if result["back"] else None)
        self.bg.run(fn, u["pairs"], done=done)

    def trash_selection(self) -> None:
        if self.typefind.active:   # Delete while typing a name only closes the box
            self.typefind.close()
            return
        if self.workspace != "browse" or self.search_active() and not self.selection_paths():
            return
        paths = self.selection_paths()
        if paths:
            self.trash_paths(paths)

    def trash_paths(self, paths: list[str]) -> None:
        if not paths:
            return
        self.busy(True)

        def done(result):
            self.busy(False)
            if isinstance(result, Exception):
                self.status(f"Could not move to the {plat.TRASH}: {result}")
                return
            trashed = result["trashed"]
            if trashed:
                self.status(f"Moved “{os.path.basename(trashed[0][0])}” to the {plat.TRASH}" if len(trashed) == 1
                            else f"Moved {len(trashed)} items to the {plat.TRASH}")
                self.set_undo("Put back", "trash", trashed)
            if result["failed"]:
                self.status(f"Could not move to the {plat.TRASH}: {', '.join(result['failed'][:3])}")
            if self.search_active():
                gone = {a for a, _ in trashed}
                self.search_results = [r for r in self.search_results if r.path not in gone]
                self.recompute(keep=True)
            self.load_folder(keep=True)
        self.bg.run(ops.trash, paths, done=done)

    # ================================================================ clipboard: copy, cut, paste

    def _set_clipboard(self, data: QMimeData) -> None:
        if self.private_clip is not None:
            self.private_clip = data
        else:
            QGuiApplication.clipboard().setMimeData(data)

    def _clipboard_data(self) -> QMimeData | None:
        if self.private_clip is not None:
            return self.private_clip
        clip = QGuiApplication.clipboard()
        return clip.mimeData() if clip is not None else None

    def _clipboard_files(self) -> tuple[list[str], bool]:
        return ops.clipboard_files(self._clipboard_data())

    def copy_selection(self, paths: list[str] | None = None) -> None:
        paths = self.selection_paths() if paths is None else paths
        if not paths:
            return
        self._set_clipboard(ops.clipboard_data(paths, cut=False))
        self.cut_paths = set()
        self._repaint_views()
        self.status(f"Copied “{os.path.basename(paths[0])}”" if len(paths) == 1 else f"Copied {len(paths)} items")

    def cut_selection(self, paths: list[str] | None = None) -> None:
        if self.workspace != "browse":
            return
        paths = self.selection_paths() if paths is None else paths
        if not paths:
            return
        self._set_clipboard(ops.clipboard_data(paths, cut=True))
        self.cut_paths = set(paths)
        self._repaint_views()
        self.status(f"Cut {plural(len(paths), 'item')} — open another folder and Paste (Ctrl+V) to move "
                    + ("it" if len(paths) == 1 else "them") + " there · Esc cancels")

    def cancel_cut(self) -> None:
        self.cut_paths = set()
        data = self._clipboard_data()
        paths, cut = ops.clipboard_files(data)
        if cut:
            self._set_clipboard(ops.clipboard_data(paths, cut=False) if paths else QMimeData())
        self._repaint_views()
        self.status("Cut cancelled")

    def _clipboard_changed(self) -> None:
        if not self.cut_paths:
            return
        paths, cut = self._clipboard_files()
        if not cut or set(paths) != self.cut_paths:
            self.cut_paths = set()
            self._repaint_views()

    def paste(self, into: str | None = None, force_move: bool = False) -> None:
        if self.search_active() and not self.right_active and into is None:
            self.status("Paste needs a folder: clear the search first")
            return
        paths, cut = self._clipboard_files()
        if not paths:
            self.status("Nothing to paste: copy or cut some files first")
            return
        folder = into or self.action_folder
        move = cut or force_move

        def after(result):
            if cut and result["moved"]:
                self.cut_paths = set()
                self._set_clipboard(QMimeData())
        self.transfer(paths, folder, "move" if move else "copy", after=after)

    # ================================================================ new folder, rename, colour

    def new_folder(self, into: str | None = None) -> None:
        if self.search_active() and not self.right_active and into is None:
            return
        folder = into or self.action_folder
        d = dialogs.TextDialog(self, "New folder", f"In “{os.path.basename(folder) or 'This PC'}”",
                               "New Folder", "Create", "folder-plus", select_stem=False)
        if not d.exec():
            return
        name = ops.sanitize(d.value()) or "New Folder"
        dest = ops.unique_path(folder, name)
        try:
            os.mkdir(dest)
        except OSError as exc:
            self.status(f"Could not create the folder: {exc.strerror}")
            return
        self.status(f"Created the folder “{os.path.basename(dest)}”")
        if plat.same(folder, self.current_folder):
            self.load_folder(select=[dest])
        if self.right_pane is not None and plat.same(folder, self.right_pane.folder):
            self.right_pane.reload()
            self.right_pane.canvas.select([plat.norm(dest)], notify=False)
            self._selection_changed()

    def rename(self, paths: list[str] | None = None, canvas: ItemCanvas | None = None) -> None:
        paths = self.selection_paths() if paths is None else paths
        if len(paths) > 1 and self.workspace == "browse":
            self.rename_series(paths, canvas=canvas)
            return
        if len(paths) != 1 or self.workspace != "browse":
            return
        old = paths[0]
        d = dialogs.TextDialog(self, "Rename", os.path.basename(old), os.path.basename(old), "Rename", "pencil")
        if not d.exec():
            return
        self.rename_to(old, d.value(), canvas)

    def rename_to(self, old: str, name: str, canvas: ItemCanvas | None = None) -> None:
        name = ops.sanitize(name)
        if not name or name == os.path.basename(old):
            return
        new = plat.norm(os.path.join(os.path.dirname(old), name))
        if os.path.lexists(new) and os.path.realpath(new) != os.path.realpath(old):
            self.status(f"“{name}” already exists here")
            return
        try:
            os.rename(old, new)
        except OSError as exc:
            self.status(f"Could not rename: {exc.strerror}")
            return
        self.follow_move(old, new)
        self.status(f"Renamed to “{name}”")
        if self.search_active():
            self._run_search()
        else:
            self.load_folder(select=[new])
        if self.right_pane is not None and canvas is self.right_pane.canvas:
            self.right_pane.reload()
            canvas.select([new], notify=False)
            self._selection_changed()

    def rename_series(self, paths: list[str], name: str | None = None, start: int = 1, pad: bool = False, *, canvas: ItemCanvas | None = None) -> None:
        """Rename the items in one go: 'Lobby 1.jpg', 'Lobby 2.jpg' … in the order of the list."""
        order = {e.key: i for i, e in enumerate((canvas or self.active_canvas()).flat)}
        paths = sorted(paths, key=lambda p: order.get(p, 10 ** 6))
        if len(paths) < 2:
            return
        if name is None:
            d = dialogs.SeriesDialog(self, paths)
            if not d.exec():
                return
            name, start, pad = d.values()
        plan = ops.series_plan(paths, name, start, pad)
        if not plan:
            self.status("Type a name for the series")
            return
        clash = ops.series_clash(plan)
        if clash:
            self.status(f"“{clash}” already exists in this folder · choose another name")
            return
        changes = [(a, b) for a, b in plan if os.path.abspath(a) != os.path.abspath(b)]
        if not changes:
            self.status("The names are already like that")
            return
        result = ops.move_two_phase(changes)
        self._follow_steps(result["steps"])
        if result["done"]:
            self.set_undo("Undo rename", "series", result["done"])
        first, last = os.path.basename(plan[0][1]), os.path.basename(plan[-1][1])
        self.status(f"Renamed {len(plan)} items: “{first}” … “{last}”" if not result["failed"] else
                    f"Renamed {len(result['done'])} of {len(changes)} · could not rename {result['failed'][0]}")
        if self.search_active():
            self._run_search()
        else:
            self.load_folder(select=[b for _, b in plan])

    def _follow_steps(self, steps: list[tuple[str, str, str]]) -> None:
        """Favorites and colours follow names that changed at the same time (old → temp → new, never chained)."""
        for src, temp, _ in steps:
            self.follow_move(src, temp)
        for _, temp, dst in steps:
            self.follow_move(temp, dst)

    def choose_color(self, paths: list[str]) -> None:
        folders = [p for p in paths if os.path.isdir(p)]
        if not folders:
            self.status("Colors are for folders · select a folder")
            return
        current = self.colors.get(folders[0])
        d = dialogs.ColorDialog(self, [os.path.basename(f) or f for f in folders], current, self.settings["recent_colors"])
        if not d.exec():
            return
        hx = None if d.none_chosen else d.result_hex
        self.set_folder_color(hx, folders)

    def set_folder_color(self, hx: str | None, folders: list[str]) -> None:
        for f in folders:
            key = path_key(f)
            if hx:
                self.colors[key] = hx
            else:
                self.colors.pop(key, None)
        self.store.save_colors(self.colors)
        if hx:
            recent = [c for c in self.settings["recent_colors"] if c != hx]
            self.settings["recent_colors"] = ([hx] + recent)[:12]
            self.save_settings()
            self.status(f"Colored “{os.path.basename(folders[0])}” {hx}" if len(folders) == 1
                        else f"Colored {len(folders)} folders {hx}")
        else:
            self.status(f"“{os.path.basename(folders[0])}” is back to its normal color" if len(folders) == 1
                        else f"{len(folders)} folders back to normal")
        self.sidebar.repaint_rows()
        self.tab_strip.refresh()
        self._repaint_views()
        self.preview.refresh()

    # ================================================================ unzip, zip, one PDF

    def output_folder(self, paths: list[str]) -> str:
        parents = {os.path.dirname(p) for p in paths}
        return parents.pop() if len(parents) == 1 else self.current_folder

    def unzip(self, paths: list[str]) -> None:
        archives = [p for p in paths if ops.can_unzip(p)]
        if not archives:
            self.status("Select a zip or rar file to unzip")
            return
        for archive in archives:
            self.status(f"Unzipping “{os.path.basename(archive)}”…")
            self.busy(True)

            def done(result, archive=archive):
                self.busy(False)
                if isinstance(result, Exception):
                    msg = str(result) if isinstance(result, PermissionError) else (str(result) or type(result).__name__)
                    self.status(f"Could not unzip “{os.path.basename(archive)}”: {msg}")
                    return
                self.status(f"Unzipped “{os.path.basename(archive)}” into the folder “{os.path.basename(result)}”")
                if os.path.dirname(result) == self.current_folder and self.workspace == "browse":
                    self.load_folder(select=[result])
            self.bg.run(ops.unzip, archive, done=done)

    def compress(self, paths: list[str]) -> None:
        if not paths:
            return
        folder = self.output_folder(paths)
        name = (os.path.basename(paths[0].rstrip("/")) + ".zip") if len(paths) == 1 else "Archive.zip"
        dest = ops.unique_path(folder, name)
        self.status(f"Making “{os.path.basename(dest)}”…")
        self.busy(True)

        def done(result):
            self.busy(False)
            if isinstance(result, Exception):
                self.status(f"Could not make the zip: {result}")
                return
            self.status(f"Made “{os.path.basename(result)}” ({fmt_size(os.path.getsize(result))})")
            if folder == self.current_folder:
                self.load_folder(select=[result])
        self.bg.run(ops.compress, paths, dest, done=done)

    def combine(self, paths: list[str], name: str | None = None) -> None:
        files = [p for p in paths if ops.can_combine(p)]
        if not files:
            self.status("Select PDFs or photos to make one PDF")
            return
        from .items import today_stamp
        if name is None:
            d = dialogs.TextDialog(self, "One PDF", f"{plural(len(files), 'file')} into one PDF", f"{today_stamp()} Combined",
                                   "Make PDF", "file-stack",
                                   note="Pages follow the list order. Each photo becomes a page in its own shape, "
                                        "long side 420 mm (A3).", select_stem=False)
            if not d.exec():
                return
            name = d.value()
        name = ops.sanitize(name) or f"{today_stamp()} Combined"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        order = {e.key: i for i, e in enumerate(self.canvas.flat)}
        files.sort(key=lambda p: order.get(p, 10 ** 6))
        folder = self.output_folder(files)
        dest = ops.unique_path(folder, name)
        self.status(f"Making “{os.path.basename(dest)}”…")
        self.busy(True)

        def done(result):
            self.busy(False)
            if isinstance(result, Exception):
                self.status(f"Could not make the PDF: {result}")
                return
            extra = f"  ·  skipped {', '.join(result['skipped'][:3])}" if result["skipped"] else ""
            self.status(f"Made “{os.path.basename(result['dest'])}” — {plural(result['pages'], 'page')}{extra}")
            if folder == self.current_folder:
                self.load_folder(select=[result["dest"]])
        self.bg.run(ops.combine_pdf, files, dest, done=done)

    # ================================================================ search

    def _update_search_placeholder(self) -> None:
        name = os.path.basename(self.current_folder.rstrip("/")) or "This PC"
        scope = self.search_scope if self.workspace == "browse" else "favorites"
        text = {"folder": f"Search {name}", "subfolders": f"Search {name} and subfolders",
                "favorites": "Search all favorites", "computer": "Search this PC"}[scope]
        self.search_field.setPlaceholderText(text)

    def set_scope(self, scope: str) -> None:
        self.search_scope = scope
        self.settings["search_scope"] = scope
        self._update_search_placeholder()
        self.save_settings()
        if self.search_active():
            self._run_search()

    def _search_changed(self, text: str) -> None:
        self.search_text = text
        if not text.strip():
            self.guide.close()       # emptied by hand (going into a folder clears it quietly and keeps the guide)
            self._end_search()
            return
        self._search_timer.start()

    def _run_search(self) -> None:
        text = self.search_text.strip()
        if not text:
            return
        if self.workspace != "browse":
            self.search_scope_effective = "favorites"
            self.workspace = "browse"
            self.switch.choose("browse")
            self.center.setCurrentWidget(self.browse_page)
            self._place_nav()
            self.fav_title_host.setVisible(False)
            self.sort_btn.setVisible(True)
            self.group_btn.setVisible(True)
            self.order_btn.setVisible(False)
            scope = "favorites"
        else:
            scope = getattr(self, "search_scope_effective", None) or self.search_scope
        self.search_scope_effective = None
        self.search_results = []
        self.search_limited = False
        if scope == "folder":
            from .items import fold
            words = [fold(w) for w in text.split()]
            self.search_results = [it for it in self.items if all(w in fold(it.name) for w in words)]
            self.search_running = False
            self.searcher.cancel()
        else:
            if scope == "subfolders":
                roots, include = [self.current_folder], False
            elif scope == "favorites":
                roots, include = [f.path for f in self.favorites], True
            else:
                roots, include = computer_roots(), False
            self.search_running = True
            self._search_serial = self.searcher.start(text, roots, include, self.settings["show_hidden"])
        self._search_scope_shown = scope
        self.recompute(keep=False)
        self.sidebar.mark()
        self.guide.search(text, scope)

    def _search_batch(self, serial: int, found: list) -> None:
        if serial != getattr(self, "_search_serial", -1) or not self.search_active():
            return
        self.search_results.extend(found)
        self.recompute(keep=True)

    def _search_done(self, serial: int, limited: bool) -> None:
        if serial != getattr(self, "_search_serial", -1):
            return
        self.search_running = False
        self.search_limited = limited
        self.recompute(keep=True)
        if self.workspace == "browse":
            self.status(f"Found {plural(len(self.search_results), 'item')}" + (" (first 3000)" if limited else ""))

    def _end_search(self) -> None:
        self.searcher.cancel()
        self.search_text = ""
        self.search_results = []
        self.search_running = False
        self.recompute(keep=True)
        self.sidebar.mark()
        self._selection_changed()

    # ================================================================ painting helpers

    def _thumb_ready(self, _path: str) -> None:
        if not self._thumb_timer.isActive():
            self._thumb_timer.start()

    def _repaint_views(self) -> None:
        self.canvas.viewport().update()
        self.fav_canvas.viewport().update()
        if self.right_pane is not None:
            self.right_pane.canvas.viewport().update()

    # ================================================================ closing

    # ================================================================ drives that come and go

    def drives_changed(self, now: list) -> None:
        """A USB stick, disk or network drive was connected or removed: the sidebar follows by itself."""
        old = {d.path: d for d in self.known_drives}
        new = {d.path: d for d in now}
        self.known_drives = now
        added = [d for p, d in new.items() if p not in old]
        gone = [d for p, d in old.items() if p not in new]
        for d in gone:
            if plat.inside(self.current_folder, d.path):
                self.tab.folder = HOME
                self.load_folder()
            if self.right_pane is not None and plat.inside(self.right_pane.folder, d.path):
                self.right_pane.folder = HOME
                self.right_pane.reload(keep=False)
        self.sidebar.rebuild()
        if self.workspace == "favorites":
            self.rebuild_favorites()
        if added:
            self.sidebar.show_path(added[-1].path)
            self.status(f"“{added[-1].title}” connected · it is under Drives in the sidebar")
        elif gone:
            self.status(f"“{gone[-1].title}” was removed")

    def closeEvent(self, e):  # noqa: N802
        if self.copies.busy():
            d = dialogs.NourDialog(self, "Nour Files  /  Copy", "Files are still being copied.", "Keep copying", "check", cancel=False)
            d.body.addWidget(look.MutedLabel("If you close now, the copy stops and the item being copied is removed again."))
            anyway = look.quiet("Close anyway")
            anyway.clicked.connect(d.reject)
            d.extra.addWidget(anyway)
            if d.exec():
                e.ignore()
                return
            self.copies.stop_all()
            self.bg.wait()
        self._session_timer.stop()
        self.keep_session()
        self.drive_watch.stop()
        g = self.normalGeometry() if (self.isMaximized() or self.isFullScreen()) else self.geometry()
        self.settings["window"] = [g.x(), g.y(), g.width(), g.height()]
        self.save_settings()
        self.searcher.cancel()
        super().closeEvent(e)


class QPushButtonLink(QFrame):
    """A small underlined button for the status line (Undo move / Put back)."""

    def __init__(self, text: str):
        super().__init__()
        from PySide6.QtWidgets import QPushButton
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.btn = QPushButton(text)
        self.btn.setProperty("kind", "link")
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setFont(look.ui(12, look.SEMI))
        lay.addWidget(self.btn)
        self.clicked = self.btn.clicked

    def setText(self, text: str) -> None:  # noqa: N802
        self.btn.setText(text)


class _Context:
    """What the drawing code needs to know from the window."""

    def __init__(self, win: MainWindow, right: bool = False):
        self.win = win
        self.right = right
        self.thumbs = win.thumbs

    def folder_color(self, path: str):
        return self.win.folder_color(path)

    def is_cut(self, path: str) -> bool:
        return path in self.win.cut_paths

    def searching(self) -> bool:
        return not self.right and self.win.search_active()

    def background_accepts(self, dragging: set) -> bool:
        w = self.win
        if self.searching() or w.workspace != "browse":
            return False
        folder = w.right_pane.folder if self.right else w.current_folder
        return any(not plat.same(os.path.dirname(p), folder) for p in dragging)

    def short_path(self, path: str) -> str:
        return self.win.short_path(path)

    def item_for(self, path: str):
        return make_item(path)

    def list_size(self) -> int:
        return self.win.right_pane.list_size if self.right and self.win.right_pane else self.win.settings["list_size"]

    def columns(self) -> list:
        return self.win.right_pane.columns if self.right and self.win.right_pane else self.win.settings["columns"]

    def set_columns(self, widths: list) -> None:
        if self.right and self.win.right_pane:
            self.win.right_pane.columns = list(widths)
        else:
            self.win.settings["columns"] = list(widths)

    def reset_columns(self) -> None:
        self.set_columns(DEFAULTS["columns"])

    def delegate_counts_reset(self) -> None:
        d = getattr(self.win, "fav_canvas", None)
        if d is not None:
            d.d.counts.clear()


__all__ = ["MainWindow", "QSize"]
