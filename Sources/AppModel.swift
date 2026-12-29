import SwiftUI
import AppKit
import UniformTypeIdentifiers
import PDFKit

/// Drag type used only inside Nour Files to reorder favorites.
let favoriteDragType = UTType(exportedAs: "com.richmind.nour-files.favorite")

struct FileGroup: Identifiable {
    let id: String
    let title: String
    let items: [FileItem]
}

struct FavEntry: Identifiable {
    let fav: Favorite
    let item: FileItem?
    var id: UUID { fav.id }
    var url: URL { fav.url }
    var exists: Bool { item != nil }
}

struct FolderInfo {
    var count = 0
    var folders = 0
    var files = 0
    var modified: Date?
    var previews: [URL] = []

    static func read(_ url: URL) -> FolderInfo {
        var info = FolderInfo()
        let keys: [URLResourceKey] = [.isDirectoryKey, .isPackageKey, .contentModificationDateKey, .contentTypeKey]
        info.modified = try? url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate
        guard let urls = try? FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: keys, options: [.skipsHiddenFiles]) else { return info }
        info.count = urls.count
        var pics: [(URL, Date)] = []
        var subfolders: [URL] = []
        for u in urls {
            let v = try? u.resourceValues(forKeys: Set(keys))
            let dir = (v?.isDirectory ?? false) && !(v?.isPackage ?? false)
            if dir { info.folders += 1; subfolders.append(u); continue }
            info.files += 1
            if let t = v?.contentType, t.conforms(to: .image) || t.conforms(to: .pdf) {
                pics.append((u, v?.contentModificationDate ?? .distantPast))
            }
        }
        // A project folder often holds only subfolders: look one level down for pictures.
        if pics.isEmpty {
            for sub in subfolders.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }).prefix(6) {
                let inner = (try? FileManager.default.contentsOfDirectory(at: sub, includingPropertiesForKeys: keys, options: [.skipsHiddenFiles])) ?? []
                for u in inner.prefix(200) {
                    if let v = try? u.resourceValues(forKeys: Set(keys)), let t = v.contentType, t.conforms(to: .image) {
                        pics.append((u, v.contentModificationDate ?? .distantPast))
                    }
                }
                if pics.count >= 4 { break }
            }
        }
        info.previews = pics.sorted { $0.1 > $1.1 }.prefix(4).map { $0.0 }
        return info
    }
}

enum DialogKind: Equatable {
    case openWith([URL])
    case folderColor([URL])
    case combinePDF([URL])
    case newFolder
    case rename(URL)
    case renameSeries([URL])
    case properties([URL])
    case welcome
    case about
}

struct MenuEntry: Identifiable {
    let id = UUID()
    var title: String
    var checked = false
    var header = false
    var divider = false
    var action: (() -> Void)? = nil

    static var line: MenuEntry { MenuEntry(title: "", divider: true) }
    static func head(_ t: String) -> MenuEntry { MenuEntry(title: t, header: true) }
}

enum MoveDir { case up, down, left, right, home, end }

/// One tab in the top row: its own folder, Back / Forward history and selection.
struct BrowseTab: Identifiable, Equatable {
    var id = UUID()
    var folder: String
    var back: [String] = []
    var forward: [String] = []
    var selection: [String] = []

    var url: URL { URL(fileURLWithPath: folder) }
    var title: String { FileManager.default.displayName(atPath: folder) }
}

/// One step that can be undone: each item goes back from `to` to `from`.
struct UndoStep {
    let label: String
    let pairs: [(from: URL, to: URL)]
    var twoPhase = false      // a series rename: put all old names back at once
}

/// Reads file URLs out of a drag and drop.
enum DropKit {
    static func urls(_ providers: [NSItemProvider], _ done: @escaping ([URL]) -> Void) {
        var urls: [URL] = []
        let lock = NSLock()
        let group = DispatchGroup()
        for p in providers {
            group.enter()
            _ = p.loadObject(ofClass: URL.self) { u, _ in
                if let u { lock.lock(); urls.append(u); lock.unlock() }
                group.leave()
            }
        }
        group.notify(queue: .main) { done(urls) }
    }
}

final class AppModel: ObservableObject {
    let store: Store
    let options: LaunchOptions
    /// The system clipboard (test runs use a private one so the real clipboard is never touched).
    let pasteboard: NSPasteboard

    // Split View (Split.swift): the right pane is a model of its own, tied to the main one
    weak var host: AppModel?
    @Published var pane: AppModel?
    @Published var splitView = false
    @Published var detailView = false        // the second panel follows the folder picked on the left (Detail.swift)
    @Published var detailIdle = false        // on the right side: nothing is picked
    @Published var detailRoot: URL?          // on the right side: the picked folder
    var detailPick: URL?
    var detailWork: DispatchWorkItem?
    var detailKeep = false
    @Published var paneActive = false { didSet { if paneActive != oldValue { cameHere = Date() } } }
    /// USB sticks, external disks and network drives, kept up to date by itself (Drives.swift).
    @Published var drives = Locations.volumes()
    @Published var newDrive: String?
    var ejecting: String?                    // the drive that is being ejected (Eject.swift)
    @Published var toast: Toast?
    /// Copies that are running or just finished (Copying.swift); kept by the main model.
    @Published var copies: [CopyJob] = []
    /// The item whose name is being typed in the list (InlineRename.swift).
    @Published var renaming: URL?
    var renameWork: DispatchWorkItem?
    var cameHere = Date.distantPast          // when the window or the side was last switched to
    var mirroring = false
    var savedSession: Session?               // what session.json has (Session.swift)
    let frames = FrameBox()
    @Published var fullPathShown = false

    @Published var settings: Settings { didSet { scheduleSave(); mirrorSettings() } }
    @Published var favorites: [Favorite] = [] { didSet { mirror { $0.favorites = favorites } } }
    @Published private(set) var favEntries: [FavEntry] = []
    @Published var favFilter = 0 { didSet { recomputeFavorites() } }     // 0 all, 1 folders, 2 files

    @Published var workspace: Workspace = .browse { didSet { if workspace != oldValue { typeFindClose(); if workspace != .browse { guideClose() } } } }
    @Published var currentFolder: URL { didSet { if currentFolder != oldValue { fullPathShown = false; typeFindClose(); syncActiveTab(); guideFolderChanged() } } }
    // the floating sub folder guide (FolderGuide.swift)
    // kept in its own small model, so the card's updates repaint the card only, never the file list
    let guideBox = GuideBox()
    var guide: GuideState? { get { guideBox.state } set { guideBox.state = newValue } }
    var guideOffset: CGSize { get { guideBox.offset } set { guideBox.offset = newValue } }
    let guideWalker = GuideWalker()
    let launched = Date()      // test aid (timings)
    var guideToken = 0
    var guideCloseWork: DispatchWorkItem?
    private var clearingSearch = false
    // type to find (TypeFind.swift)
    @Published var typeText = ""
    @Published var typeMatches: [URL] = []
    @Published var typeIndex = 0
    var typeTimer: Timer?
    @Published var tabs: [BrowseTab] = []
    @Published var activeTab = UUID()
    @Published private(set) var items: [FileItem] = []
    @Published private(set) var groups: [FileGroup] = []
    @Published private(set) var flat: [FileItem] = []
    @Published private(set) var kindCounts: [KindCategory: Int] = [:]
    @Published var kindFilter: KindCategory? { didSet { recompute() } }
    @Published var loadError: String?
    @Published var isLoading = false

    @Published var selection: Set<URL> = [] { didSet { if selection != oldValue { selectionChanged() } } }
    @Published var focusURL: URL?
    @Published var scrollTarget: URL?
    @Published var scrollToken = 0

    @Published var searchText = "" { didSet { if searchText != oldValue { scheduleSearch() } } }
    @Published var searchScope: SearchScope = .subfolders
    @Published private(set) var searchResults: [FileItem] = []
    @Published private(set) var searching = false
    @Published private(set) var searchTruncated = false
    @Published var focusSearchToken = 0

    @Published var status = "" { didSet { host?.status = status } }
    @Published var undoStep: UndoStep? = nil { didSet { if let host { host.undoStep = undoStep } } }
    /// Files marked with Cut: the next Paste moves them (like Windows).
    @Published var cutItems: Set<URL> = [] {
        didSet { mirror { $0.cutChangeCount = cutChangeCount; $0.cutItems = cutItems } }
    }
    private var cutChangeCount = -1
    /// Items being dragged from inside the app (all selected items move together).
    var dragging: [URL] = [] { didSet { mirror { $0.dragging = dragging } } }
    @Published var dialog: DialogKind?
    @Published var openMenu: String?
    @Published var folderInfo: [String: FolderInfo] = [:]
    /// Folder colours chosen in Nour Files: path → "#RRGGBB" (kept in folder-colors.json).
    @Published var folderColors: [String: String] = [:] { didSet { mirror { $0.folderColors = folderColors } } }
    @Published var previewExpanded = false { didSet { if previewExpanded != oldValue { mirror { $0.previewExpanded = previewExpanded } } } }
    @Published var fullScreen = false
    @Published var working = 0 { didSet { host?.working += working - oldValue } }           // background jobs (unzipping) — shows a spinner in the status line
    @Published var pdfPage = 0
    @Published var pdfPages = 0
    weak var pdfView: PDFView?
    var pdfCache: (url: URL, doc: PDFDocument)?
    var pdfLastIndex = 0

    var back: [URL] = []
    var forward: [URL] = []
    var gridColumns = 1
    var anchor: URL?
    weak var window: NourWindow?

    private(set) var index: [URL: Int] = [:]
    var pendingSelect: [URL] = []
    private var infoPending = Set<String>()
    private var watcher: DispatchSourceFileSystemObject?
    private var reloadWork: DispatchWorkItem?
    private var searchWork: DispatchWorkItem?
    private var saveWork: DispatchWorkItem?
    private let engine = SearchEngine()
    private var loadToken = 0
    private var searchToken = 0
    private(set) var searchOrigin: Workspace = .browse

    var p: Palette { settings.theme == .photoshop ? .photoshop : .standard }

    init(options: LaunchOptions) {
        self.options = options
        pasteboard = options.privatePasteboard ? NSPasteboard(name: NSPasteboard.Name("com.richmind.nour-files.test")) : .general
        let dir = options.dataDir ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Nour Files")
        store = Store(dir: dir)
        var s = store.loadSettings()
        if let t = options.theme { s.theme = t }
        if let g = options.group { s.groupMode = g }
        if let k = options.sort { s.sortKey = k; s.ascending = !options.descending }
        let favs = store.loadFavorites()
        let ws = options.workspace ?? (favs.isEmpty ? .browse : .favorites)
        if let v = options.view {
            if ws == .favorites { s.favoritesView = v } else { s.browseView = v }
        }
        var start = options.openFolder ?? s.lastFolder.map { URL(fileURLWithPath: $0) } ?? Locations.home
        var isDir: ObjCBool = false
        if !FileManager.default.fileExists(atPath: start.path, isDirectory: &isDir) || !isDir.boolValue { start = Locations.home }
        // Tabs: the ones open last time (unless a folder was given on the command line)
        func exists(_ p: String) -> Bool { var d: ObjCBool = false; return FileManager.default.fileExists(atPath: p, isDirectory: &d) && d.boolValue }
        var tabList: [BrowseTab] = []
        var activeIndex = 0
        if options.openFolder == nil {
            tabList = s.openTabs.filter(exists).map { BrowseTab(folder: $0) }
            activeIndex = min(max(s.activeTabIndex, 0), max(tabList.count - 1, 0))
        }
        if tabList.isEmpty {
            tabList = [BrowseTab(folder: start.standardizedFileURL.path)] + options.tabs.map { BrowseTab(folder: $0.standardizedFileURL.path) }
            activeIndex = 0
        } else {
            start = tabList[activeIndex].url
        }
        settings = s
        favorites = favs
        folderColors = store.loadColors()
        workspace = ws
        currentFolder = start.standardizedFileURL
        tabs = tabList
        activeTab = tabList[activeIndex].id
        kindFilter = options.kind
        pendingSelect = options.select
        recomputeFavorites()
        if ws == .favorites && !options.select.isEmpty {
            selection = Set(options.select)
            focusURL = options.select.first
        }
        load()
        watchDrives()
        if let q = options.search {
            searchScope = options.scope ?? .subfolders
            searchText = q
            scheduleSearch()
        }
        if options.welcome || (!s.welcomeShown && !options.noWelcome) { dialog = .welcome }
    }

    /// The right pane of Split View.
    init(host: AppModel, folder: URL) {
        options = host.options
        pasteboard = host.pasteboard
        store = host.store
        settings = host.settings
        favorites = host.favorites
        folderColors = host.folderColors
        currentFolder = folder.standardizedFileURL
        cutItems = host.cutItems
        cutChangeCount = host.cutChangeCount
        window = host.window
        self.host = host
        load()
    }

    // MARK: - Settings

    private func scheduleSave() {
        guard host == nil else { return }      // the main model saves for both
        saveWork?.cancel()
        let w = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.store.save(self.settings)
        }
        saveWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: w)
    }

    var viewMode: ViewMode { workspace == .favorites ? settings.favoritesView : settings.browseView }

    func setView(_ v: ViewMode) {
        if workspace == .favorites { settings.favoritesView = v } else { settings.browseView = v }
    }

    func setSort(_ k: SortKey) {
        if settings.sortKey == k {
            settings.ascending.toggle()
        } else {
            settings.sortKey = k
            settings.ascending = k.naturalAscending
        }
        recompute()
    }

    func setGroup(_ g: GroupMode) { settings.groupMode = g; recompute() }

    func setTheme(_ t: ThemeName) {
        if let host { host.setTheme(t); return }
        settings.theme = t
        window?.applyTheme(p)
    }

    func setShowHidden(_ on: Bool) { settings.showHidden = on; load() }

    func iconBigger(_ step: Double) {
        settings.iconSize = min(256, max(64, settings.iconSize + step))
    }

    // MARK: - Workspaces and navigation

    // MARK: - Tabs

    var activeTabIndex: Int? { tabs.firstIndex { $0.id == activeTab } }

    /// Keeps the active tab's folder up to date as you browse.
    private func syncActiveTab() {
        guard let i = activeTabIndex, tabs[i].folder != currentFolder.path else { return }
        tabs[i].folder = currentFolder.path
        persistTabs()
    }

    private func persistTabs() {
        settings.openTabs = tabs.map(\.folder)
        settings.activeTabIndex = activeTabIndex ?? 0
    }

    /// Stores what the active tab is showing before switching away from it.
    private func captureTab() {
        guard let i = activeTabIndex else { return }
        tabs[i].folder = currentFolder.path
        tabs[i].back = back.map(\.path)
        tabs[i].forward = forward.map(\.path)
        tabs[i].selection = workspace == .browse && !isSearchActive ? orderedSelection.map(\.path) : []
    }

    private func restoreTab(_ t: BrowseTab) {
        guideClose()
        if isSearchActive { clearSearch(restore: false) }
        openMenu = nil
        previewExpanded = false
        workspace = .browse
        back = t.back.map { URL(fileURLWithPath: $0) }
        forward = t.forward.map { URL(fileURLWithPath: $0) }
        var folder = t.url
        if !isDirectory(folder) { folder = Locations.home }
        currentFolder = folder.standardizedFileURL
        kindFilter = nil
        selection = []
        focusURL = nil
        pendingSelect = t.selection.map { URL(fileURLWithPath: $0) }
        load()
        persistTabs()
    }

    func selectTab(_ id: UUID) {
        guard let t = tabs.first(where: { $0.id == id }) else { return }
        if id == activeTab {
            if workspace != .browse { setWorkspace(.browse) }
            return
        }
        captureTab()
        activeTab = id
        paneActive = false
        restoreTab(t)
    }

    /// A new tab next to the current one, showing `url` (or the folder you are in).
    func newTab(at url: URL? = nil) {
        if let host { host.newTab(at: url ?? currentFolder); return }
        paneActive = false
        captureTab()
        let folder = (url ?? currentFolder).standardizedFileURL
        let t = BrowseTab(folder: folder.path)
        let at = (activeTabIndex ?? (tabs.count - 1)) + 1
        tabs.insert(t, at: min(at, tabs.count))
        activeTab = t.id
        restoreTab(t)
        status = "New tab: \(t.title)"
    }

    func closeTab(_ id: UUID) {
        guard tabs.count > 1, let i = tabs.firstIndex(where: { $0.id == id }) else { return }
        let wasActive = id == activeTab
        tabs.remove(at: i)
        if wasActive {
            let next = tabs[min(i, tabs.count - 1)]
            activeTab = next.id
            restoreTab(next)
        } else {
            persistTabs()
        }
    }

    func closeOtherTabs(_ id: UUID) {
        guard let keep = tabs.first(where: { $0.id == id }) else { return }
        if id != activeTab { captureTab() }
        tabs = [keep]
        if activeTab != id { activeTab = id; restoreTab(keep) } else { persistTabs() }
    }

    func showNextTab(_ step: Int) {
        guard tabs.count > 1, let i = activeTabIndex else { return }
        let j = (i + step + tabs.count) % tabs.count
        selectTab(tabs[j].id)
    }

    func toggleExpanded() {
        openMenu = nil
        previewExpanded.toggle()
    }

    /// Next / previous page of the PDF in the preview.
    func pdfStep(_ d: Int) {
        guard let v = pdfView else { return }
        if d > 0 { v.goToNextPage(nil) } else { v.goToPreviousPage(nil) }
    }

    func setWorkspace(_ w: Workspace) {
        if let host { host.setWorkspace(w); return }
        guard w != workspace else { return }
        openMenu = nil
        previewExpanded = false
        if isSearchActive { clearSearch(restore: false) }
        workspace = w
        selection = []
        focusURL = nil
        if w == .favorites { recomputeFavorites() }
    }

    func go(to url: URL, record: Bool = true, select: [URL] = []) {
        let target = url.standardizedFileURL
        if record && target != currentFolder {
            back.append(currentFolder)
            forward.removeAll()
        }
        if isSearchActive { clearSearch(restore: false, keepGuide: true) }   // the sub folder guide follows you
        openMenu = nil
        previewExpanded = false
        workspace = .browse
        if host == nil { paneActive = false }
        currentFolder = target
        cancelRenameClick()
        renaming = nil
        kindFilter = nil
        selection = []
        focusURL = nil
        pendingSelect = select
        load()
        settings.lastFolder = target.path
    }

    func goBack() {
        guard let u = back.popLast() else { return }
        forward.append(currentFolder)
        go(to: u, record: false)
    }

    /// Backspace: one step back from wherever you are on this side.
    func stepBack() {
        if previewExpanded { previewExpanded = false }
        else if isSearchActive && guide?.visible != true { clearSearch() }
        else if workspace == .favorites { setWorkspace(.browse) }
        else if back.isEmpty { status = "No earlier folder to go back to" }
        else { goBack() }
    }

    func goForward() {
        guard let u = forward.popLast() else { return }
        back.append(currentFolder)
        go(to: u, record: false)
    }

    func goUp() {
        let parent = currentFolder.deletingLastPathComponent()
        guard canGoUp, parent.path != currentFolder.path else { return }
        go(to: parent, select: [currentFolder])
    }

    var canGoUp: Bool { currentFolder.path != "/" && currentFolder != detailRoot }

    // MARK: - Loading the folder

    func load() {
        loadToken += 1
        let token = loadToken
        let folder = currentFolder
        let hidden = settings.showHidden
        isLoading = true
        watch(folder)
        folderInfo[folder.path] = nil
        DispatchQueue.global(qos: .userInitiated).async {
            var result: [FileItem] = []
            var err: String?
            do {
                let urls = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: FileItem.keys,
                                                                       options: hidden ? [] : [.skipsHiddenFiles])
                result = urls.compactMap { FileItem(url: $0) }
            } catch {
                let ns = error as NSError
                err = (ns.code == NSFileReadNoPermissionError || ns.code == 257) ? "permission" : ns.localizedDescription
            }
            DispatchQueue.main.async {
                guard token == self.loadToken else { return }
                self.items = result
                self.loadError = err
                self.isLoading = false
                self.recompute()
                if !self.pendingSelect.isEmpty {
                    // match by the real path, so /tmp vs /private/tmp style aliases still find the file
                    let want = Set(self.pendingSelect.map { $0.resolvingSymlinksInPath().path })
                    let pick = self.flat.filter { want.contains($0.url.resolvingSymlinksInPath().path) }.map(\.url)
                    self.pendingSelect = []
                    if !pick.isEmpty {
                        self.selection = Set(pick)
                        self.anchor = pick.first
                        self.focusURL = pick.first
                        self.scroll(to: pick[0])
                        // once more after the grid has laid out its tiles
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.scroll(to: pick[0]) }
                    }
                }
            }
        }
    }

    private func watch(_ url: URL) {
        watcher?.cancel()
        watcher = nil
        let fd = Darwin.open(url.path, O_EVTONLY)
        guard fd >= 0 else { return }
        let src = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: [.write, .delete, .rename, .link], queue: .main)
        src.setEventHandler { [weak self] in self?.scheduleReload() }
        src.setCancelHandler { Darwin.close(fd) }
        src.resume()
        watcher = src
    }

    private func scheduleReload() {
        reloadWork?.cancel()
        let w = DispatchWorkItem { [weak self] in
            guard let self else { return }
            // the folder itself is gone (moved to the Trash from the other side, or in Finder): show the nearest one left
            var u = self.currentFolder
            let parts = u.pathComponents      // on a USB stick that was taken out: go Home
            if parts.count > 2, parts[1] == "Volumes", !Locations.volumes().contains(where: { $0.url.lastPathComponent == parts[2] }) {
                self.go(to: Locations.home, record: false)
                return
            }
            while !FileManager.default.fileExists(atPath: u.path), u.path != "/" { u = u.deletingLastPathComponent() }
            if u != self.currentFolder { self.go(to: u, record: false) } else { self.load() }
        }
        reloadWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35, execute: w)
    }

    // MARK: - Sorting, grouping, filtering

    func recompute() {
        var base: [FileItem]
        if isSearchActive && searchScope != .folder {
            base = searchResults
        } else if isSearchActive {
            let match = Search.matcher(searchText)
            base = items.filter { match($0.name) }
        } else {
            base = items
        }
        var counts: [KindCategory: Int] = [:]
        for i in base { counts[i.category, default: 0] += 1 }
        kindCounts = counts
        if let k = kindFilter { base = base.filter { $0.category == k } }
        let sorted = sortItems(base)
        let g = makeGroups(sorted)
        groups = g
        let f = g.flatMap { $0.items }
        flat = f
        var idx: [URL: Int] = [:]
        idx.reserveCapacity(f.count)
        for (n, it) in f.enumerated() where idx[it.url] == nil { idx[it.url] = n }
        index = idx
        if workspace == .browse {
            let valid = selection.filter { idx[$0] != nil }
            if valid != selection { selection = valid }
        }
    }

    private func cmp<T: Comparable>(_ a: T?, _ b: T?) -> ComparisonResult {
        switch (a, b) {
        case (nil, nil): return .orderedSame
        case (nil, _): return .orderedAscending
        case (_, nil): return .orderedDescending
        case let (x?, y?): return x < y ? .orderedAscending : (x > y ? .orderedDescending : .orderedSame)
        }
    }

    func sortItems(_ list: [FileItem]) -> [FileItem] {
        let key = settings.sortKey, asc = settings.ascending, ff = settings.foldersFirst
        return list.sorted { a, b in
            if ff && a.isFolder != b.isFolder { return a.isFolder }
            var r: ComparisonResult
            switch key {
            case .name: r = a.name.localizedStandardCompare(b.name)
            case .kind: r = a.kind.localizedStandardCompare(b.kind)
            case .modified: r = cmp(a.modified, b.modified)
            case .created: r = cmp(a.created, b.created)
            case .added: r = cmp(a.added, b.added)
            case .size: r = cmp(a.size ?? -1, b.size ?? -1)
            }
            if r == .orderedSame {
                return a.name.localizedStandardCompare(b.name) == .orderedAscending
            }
            return asc ? r == .orderedAscending : r == .orderedDescending
        }
    }

    private func makeGroups(_ list: [FileItem]) -> [FileGroup] {
        switch settings.groupMode {
        case .none:
            return [FileGroup(id: "all", title: "", items: list)]
        case .kind:
            var dict: [KindCategory: [FileItem]] = [:]
            for i in list { dict[i.category, default: []].append(i) }
            return dict.keys.sorted { $0.order < $1.order }.map { FileGroup(id: $0.rawValue, title: $0.title, items: dict[$0]!) }
        case .date:
            var dict: [Int: (String, [FileItem])] = [:]
            for i in list {
                let (rank, title) = Self.dateBucket(i.modified)
                if dict[rank] == nil { dict[rank] = (title, []) }
                dict[rank]!.1.append(i)
            }
            return dict.keys.sorted().map { FileGroup(id: "d\($0)", title: dict[$0]!.0, items: dict[$0]!.1) }
        }
    }

    static func dateBucket(_ d: Date?) -> (Int, String) {
        guard let d else { return (9999, "No date") }
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        if d >= today { return (0, "Today") }
        if d >= cal.date(byAdding: .day, value: -1, to: today)! { return (1, "Yesterday") }
        if d >= cal.date(byAdding: .day, value: -7, to: today)! { return (2, "Previous 7 days") }
        if d >= cal.date(byAdding: .day, value: -30, to: today)! { return (3, "Previous 30 days") }
        let y = cal.component(.year, from: d), ny = cal.component(.year, from: Date())
        if y == ny {
            let mth = cal.component(.month, from: d)
            return (10 + (12 - mth), Fmt.monthF.string(from: d))
        }
        return (100 + (ny - y), String(y))
    }

    func item(for url: URL) -> FileItem? {
        if workspace == .favorites { return favEntries.first { $0.url == url }?.item }
        if let i = index[url], i < flat.count { return flat[i] }
        return nil
    }

    // MARK: - Favorites

    func recomputeFavorites() {
        var e = favorites.map { FavEntry(fav: $0, item: FileItem(url: $0.url)) }
        switch favFilter {
        case 1: e = e.filter { $0.item?.isFolder ?? true }
        case 2: e = e.filter { !($0.item?.isFolder ?? true) }
        default: break
        }
        switch settings.favSort {
        case .manual: break
        case .name: e.sort { $0.fav.title.localizedStandardCompare($1.fav.title) == .orderedAscending }
        case .added: e.sort { $0.fav.added > $1.fav.added }
        case .modified: e.sort { ($0.item?.modified ?? .distantPast) > ($1.item?.modified ?? .distantPast) }
        }
        favEntries = e
        if workspace == .favorites {
            let valid = selection.filter { u in e.contains { $0.url == u } }
            if valid != selection { selection = valid }
        }
    }

    func isFavorite(_ url: URL) -> Bool {
        let p = url.standardizedFileURL.path
        return favorites.contains { $0.path == p }
    }

    func addFavorites(_ urls: [URL]) {
        var added: [String] = []
        for u in urls {
            let su = u.standardizedFileURL
            guard !isFavorite(su) else { continue }
            favorites.append(Favorite(path: su.path, bookmark: try? su.bookmarkData()))
            added.append(FileManager.default.displayName(atPath: su.path))
        }
        persistFavorites()
        if added.isEmpty { status = "Already in Favorites" }
        else if added.count == 1 { status = "Added “\(added[0])” to Favorites" }
        else { status = "Added \(added.count) items to Favorites" }
    }

    func removeFavorites(_ urls: [URL]) {
        let paths = Set(urls.map { $0.standardizedFileURL.path })
        let gone = favorites.filter { paths.contains($0.path) }
        favorites.removeAll { paths.contains($0.path) }
        persistFavorites()
        status = gone.count == 1 ? "Removed “\(gone[0].title)” from Favorites (the folder itself is untouched)"
                                 : "Removed \(gone.count) items from Favorites (the folders themselves are untouched)"
    }

    func moveFavorite(_ url: URL, by delta: Int) {
        guard let i = favorites.firstIndex(where: { $0.path == url.standardizedFileURL.path }) else { return }
        let j = min(max(i + delta, 0), favorites.count - 1)
        guard i != j else { return }
        let f = favorites.remove(at: i)
        favorites.insert(f, at: j)
        settings.favSort = .manual
        persistFavorites()
    }

    /// The favorite being dragged to a new place (reordering).
    var draggingFavorite: UUID?

    /// Dragging a favorite only reorders favorites: it carries no file, so it can never
    /// move the folder itself by accident (into another folder, or onto the Desktop).
    func favoriteDrag(_ f: Favorite) -> NSItemProvider {
        draggingFavorite = f.id
        let p = NSItemProvider()
        p.registerDataRepresentation(forTypeIdentifier: favoriteDragType.identifier, visibility: .ownProcess) { done in
            done(Data(f.id.uuidString.utf8), nil)
            return nil
        }
        p.suggestedName = f.title
        return p
    }

    /// Live reorder while dragging: the dragged favorite takes the place of the one under the pointer.
    func reorderFavorite(_ id: UUID, onto target: UUID) {
        guard let from = favorites.firstIndex(where: { $0.id == id }),
              let to = favorites.firstIndex(where: { $0.id == target }), from != to else { return }
        let f = favorites.remove(at: from)
        favorites.insert(f, at: to)
        settings.favSort = .manual
        persistFavorites()
    }

    func finishFavoriteDrag() {
        if let id = draggingFavorite, let f = favorites.first(where: { $0.id == id }),
           let i = favorites.firstIndex(where: { $0.id == id }) {
            status = "“\(f.title)” is now number \(i + 1) of \(favorites.count) in Favorites"
        }
        draggingFavorite = nil
    }

    func persistFavorites() {
        store.save(favorites)
        recomputeFavorites()
        peer?.recomputeFavorites()
    }

    func chooseFoldersToFavorite() {
        openMenu = nil
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = true
        panel.prompt = "Add to Favorites"
        panel.message = "Choose folders or files to keep in Nour Files Favorites"
        panel.directoryURL = currentFolder
        guard let w = window else { return }
        panel.beginSheetModal(for: w) { resp in
            if resp == .OK { self.addFavorites(panel.urls) }
        }
    }

    // MARK: - Main action (the card button)

    var cardTitle: String {
        if workspace == .favorites { return "Add folder…" }
        let targets = cardTargets
        if !targets.isEmpty && targets.allSatisfy(isFavorite) { return "In Favorites" }
        if selection.count > 1 { return "Add \(selection.count) to Favorites" }
        return "Add to Favorites"
    }

    var cardIcon: String {
        if workspace == .favorites { return "plus" }
        return cardTitle == "In Favorites" ? "checkmark" : "star.fill"
    }

    var cardTargets: [URL] { selection.isEmpty ? [currentFolder] : orderedSelection }

    func cardAction() {
        if workspace == .favorites { chooseFoldersToFavorite(); return }
        let targets = cardTargets
        if targets.allSatisfy(isFavorite) {
            setWorkspace(.favorites)
            (host ?? self).selection = Set(targets)
            return
        }
        addFavorites(targets)
    }

    // MARK: - Selection

    var currentList: [URL] {
        workspace == .favorites ? favEntries.map(\.url) : flat.map(\.url)
    }

    var orderedSelection: [URL] {
        if selection.count <= 1 { return Array(selection) }
        return currentList.filter { selection.contains($0) }
    }

    var previewItem: FileItem? {
        guard selection.count == 1, let u = selection.first else { return nil }
        return item(for: u) ?? FileItem(url: u)
    }

    func scroll(to u: URL) {
        scrollTarget = u
        scrollToken += 1
    }

    /// Leaves the search field so arrows, Space and Return act on the files.
    func endEditing() {
        guard let w = window, w.firstResponder is NSTextView else { return }
        w.makeFirstResponder(w.contentView)
        if w.firstResponder is NSTextView { w.makeFirstResponder(nil) }
    }

    func click(_ url: URL) {
        openMenu = nil
        cancelRenameClick()
        endEditing()
        let flags = NSEvent.modifierFlags
        let clicks = NSApp.currentEvent?.clickCount ?? 1
        if flags.contains(.command) {
            if selection.contains(url) { selection.remove(url) } else { selection.insert(url) }
            anchor = url
        } else if flags.contains(.shift), let a = anchor {
            let list = currentList
            if let i = list.firstIndex(of: a), let j = list.firstIndex(of: url) {
                selection = Set(list[min(i, j)...max(i, j)])
            }
        } else {
            if selection != [url] { selection = [url] }
            anchor = url
        }
        focusURL = url
        if clicks >= 2 && flags.contains(.command) && isDirectory(url) { newTab(at: url); return }
        if clicks >= 2 && !flags.contains(.command) && !flags.contains(.shift) { openItem(url) }
    }

    func clearSelection() {
        openMenu = nil
        endEditing()
        if !selection.isEmpty { selection = [] }
        focusURL = nil
    }

    func selectAll() {
        selection = Set(currentList)
    }

    func move(_ d: MoveDir, extend: Bool) {
        let list = currentList
        guard !list.isEmpty else { return }
        let cols = viewMode == .icons ? max(1, gridColumns) : 1
        let cur = focusURL.flatMap { list.firstIndex(of: $0) }
        var i: Int
        if let c = cur {
            switch d {
            case .up: i = c - cols
            case .down: i = c + cols
            case .left: i = cols > 1 ? c - 1 : c
            case .right: i = cols > 1 ? c + 1 : c
            case .home: i = 0
            case .end: i = list.count - 1
            }
        } else {
            i = (d == .up || d == .left || d == .end) ? list.count - 1 : 0
        }
        i = min(max(i, 0), list.count - 1)
        let u = list[i]
        if extend, let a = anchor, let ai = list.firstIndex(of: a) {
            selection = Set(list[min(ai, i)...max(ai, i)])
        } else {
            selection = [u]
            anchor = u
        }
        focusURL = u
        scroll(to: u)
    }

    private func selectionChanged() {
        if pdfView == nil || previewItem?.category != .pdf { pdfPage = 0; pdfPages = 0 }
        if active === self { window?.refreshQuickLook(urls: orderedSelection) }
        followPick()
    }

    // MARK: - Opening

    func isDirectory(_ url: URL) -> Bool {
        let v = try? url.resourceValues(forKeys: [.isDirectoryKey, .isPackageKey])
        return (v?.isDirectory ?? false) && !(v?.isPackage ?? false)
    }

    func openItem(_ url: URL) {
        if isDirectory(url) { go(to: url) }
        else if let app = openWithApp(for: url) { open([url], with: app) }   // "Always open with" chosen here
        else if Unzipper.canUnzip(url) { unzip([url]) }      // zip / rar open here, no other unzipper
        else { NSWorkspace.shared.open(url) }
    }

    // MARK: - Open With

    static func appName(_ app: URL) -> String {
        FileManager.default.displayName(atPath: app.path).replacingOccurrences(of: ".app", with: "")
    }

    /// The app chosen with "Always open with" for this kind of file, if it is still installed.
    func openWithApp(for url: URL) -> URL? {
        let ext = url.pathExtension.lowercased()
        guard !ext.isEmpty, let p = settings.openWith[ext], FileManager.default.fileExists(atPath: p) else { return nil }
        return URL(fileURLWithPath: p)
    }

    /// Apps that say they can open the file: the default first, then A to Z.
    func appsToOpen(_ url: URL) -> (apps: [URL], defaultApp: URL?) {
        let def = openWithApp(for: url) ?? NSWorkspace.shared.urlForApplication(toOpen: url)
        var seen = Set<String>()
        var list: [URL] = []
        for a in [def].compactMap({ $0 }) + NSWorkspace.shared.urlsForApplications(toOpen: url).sorted(by: {
            Self.appName($0).localizedStandardCompare(Self.appName($1)) == .orderedAscending
        }) where seen.insert(a.standardizedFileURL.path).inserted {
            list.append(a)
        }
        return (list, def)
    }

    private func open(_ urls: [URL], with app: URL) {
        let cfg = NSWorkspace.OpenConfiguration()
        cfg.activates = true
        NSWorkspace.shared.open(urls, withApplicationAt: app, configuration: cfg) { _, err in
            if let err { DispatchQueue.main.async { self.status = "Could not open with \(Self.appName(app)): \(err.localizedDescription)" } }
        }
    }

    /// Opens the files with the app; with `always`, this kind of file opens with it from now on
    /// (in Nour Files, and in Finder when macOS accepts it).
    func openWith(_ urls: [URL], app: URL, always: Bool) {
        let files = urls.filter { !isDirectory($0) }
        guard !files.isEmpty else { return }
        open(files, with: app)
        let name = Self.appName(app)
        status = files.count == 1 ? "Opening “\(files[0].lastPathComponent)” with \(name)" : "Opening \(files.count) files with \(name)"
        guard always, let first = files.first else { return }
        let ext = first.pathExtension.lowercased()
        guard !ext.isEmpty else { return }
        settings.openWith[ext] = app.path
        NSWorkspace.shared.setDefaultApplication(at: app, toOpenContentTypeOfFileAt: first) { err in
            DispatchQueue.main.async {
                self.status = err == nil
                    ? "From now on .\(ext) files open with \(name), here and in Finder"
                    : "From now on .\(ext) files open with \(name) in Nour Files (macOS kept its own choice for Finder)"
            }
        }
    }

    // MARK: - Making new files from a selection (one PDF, a zip)

    /// Where a new PDF or zip is saved: the folder being browsed, or next to the files.
    func outputFolder(for urls: [URL]) -> URL {
        if workspace == .browse && !isSearchActive { return currentFolder }
        return urls.first?.deletingLastPathComponent().standardizedFileURL ?? currentFolder
    }

    /// The selection in the order shown on screen.
    func inListOrder(_ urls: [URL]) -> [URL] {
        let set = Set(urls)
        let ordered = currentList.filter { set.contains($0) }
        return ordered.count == urls.count ? ordered : urls
    }

    static var todayStamp: String {
        let f = DateFormatter()
        f.dateFormat = "yyyy.MM.dd"
        return f.string(from: Date())
    }

    func combinePDF(_ urls: [URL], name raw: String) {
        let list = inListOrder(urls)
        var name = Self.sanitize(raw)
        if name.isEmpty { name = "\(Self.todayStamp) Combined" }
        if !name.lowercased().hasSuffix(".pdf") { name += ".pdf" }
        let folder = outputFolder(for: list)
        let dest = Self.uniqueURL(in: folder, name: name)
        status = "Making one PDF from \(list.count) file\(list.count == 1 ? "" : "s")…"
        working += 1
        DispatchQueue.global(qos: .userInitiated).async {
            var msg: String
            var made = false
            do {
                let r = try PDFMaker.combine(list, to: dest)
                made = true
                msg = "Made “\(dest.lastPathComponent)” · \(r.pages) page\(r.pages == 1 ? "" : "s") from \(list.count - r.skipped.count) file\(list.count - r.skipped.count == 1 ? "" : "s")"
                if !r.skipped.isEmpty { msg += " · left out: \(r.skipped.joined(separator: ", "))" }
            } catch {
                msg = "Could not make the PDF: \(error.localizedDescription)"
            }
            DispatchQueue.main.async {
                self.working -= 1
                self.status = msg
                if made && folder == self.currentFolder { self.pendingSelect = [dest] }
                self.load()
            }
        }
    }

    /// Compress: one zip with everything selected, saved in the same folder.
    func compress(_ urls: [URL]) {
        let list = inListOrder(urls)
        guard !list.isEmpty else { return }
        let name: String
        if list.count == 1 {
            let one = list[0]
            name = (isDirectory(one) ? one.lastPathComponent : one.deletingPathExtension().lastPathComponent) + ".zip"
        } else {
            name = "Archive.zip"
        }
        let folder = outputFolder(for: list)
        let dest = Self.uniqueURL(in: folder, name: name)
        status = list.count == 1 ? "Compressing “\(list[0].lastPathComponent)”…" : "Compressing \(list.count) items…"
        working += 1
        DispatchQueue.global(qos: .userInitiated).async {
            var msg: String
            var made = false
            do {
                try Zipper.compress(list, to: dest)
                made = true
                let size = (try? dest.resourceValues(forKeys: [.fileSizeKey]).fileSize).map { Int64($0) }
                msg = "Made “\(dest.lastPathComponent)” (\(Fmt.size(size))) · rename it with Rename… if you like"
            } catch {
                msg = "Could not make the zip: \(error.localizedDescription)"
            }
            DispatchQueue.main.async {
                self.working -= 1
                self.status = msg
                if made && folder == self.currentFolder { self.pendingSelect = [dest] }
                self.load()
            }
        }
    }

    /// Unzips each zip / rar next to itself, into a folder named after it.
    func unzip(_ urls: [URL]) {
        let archives = urls.filter(Unzipper.canUnzip)
        guard !archives.isEmpty else { status = "Select a zip or rar file to unzip"; return }
        status = archives.count == 1 ? "Unzipping “\(archives[0].lastPathComponent)”…" : "Unzipping \(archives.count) files…"
        working += 1
        DispatchQueue.global(qos: .userInitiated).async {
            var made: [URL] = []
            var problems: [String] = []
            for a in archives {
                do { made.append(try Unzipper.extract(a)) }
                catch { problems.append("“\(a.lastPathComponent)”: \(error.localizedDescription)") }
            }
            DispatchQueue.main.async {
                self.working -= 1
                var parts: [String] = []
                if made.count == 1 { parts.append("Unzipped into the folder “\(made[0].lastPathComponent)”") }
                else if made.count > 1 { parts.append("Unzipped \(made.count) files, each into its own folder") }
                if let p = problems.first { parts.append("Could not unzip \(p)" + (problems.count > 1 ? " (+\(problems.count - 1) more)" : "")) }
                self.status = parts.joined(separator: " · ")
                let here = made.filter { $0.deletingLastPathComponent().standardizedFileURL == self.currentFolder }
                if !here.isEmpty { self.pendingSelect = here }
                self.load()
            }
        }
    }

    func openSelection() {
        let urls = orderedSelection
        guard !urls.isEmpty else { return }
        if urls.count == 1 { openItem(urls[0]); return }
        let files = urls.filter { !isDirectory($0) }
        if files.isEmpty { go(to: urls[0]); return }
        let archives = files.filter(Unzipper.canUnzip)
        if !archives.isEmpty { unzip(archives) }
        files.filter { !Unzipper.canUnzip($0) }.forEach { NSWorkspace.shared.open($0) }
    }

    func showInBrowse(_ url: URL) {
        if isDirectory(url) { go(to: url) }
        else { go(to: url.deletingLastPathComponent(), select: [url]) }
    }

    func quickLook() {
        let urls = orderedSelection
        guard !urls.isEmpty else { status = "Select a file first, then press Space for Quick Look"; return }
        MediaPlayer.current?.pause()
        window?.toggleQuickLook(urls: urls)
    }

    func revealInFinder(_ urls: [URL]) {
        NSWorkspace.shared.activateFileViewerSelecting(urls.isEmpty ? [currentFolder] : urls)
    }

    func copyPaths(_ urls: [URL]) {
        let list = urls.isEmpty ? [currentFolder] : urls
        pasteboard.clearContents()
        pasteboard.setString(list.map(\.path).joined(separator: "\n"), forType: .string)
        status = list.count == 1 ? "Copied the path of “\(list[0].lastPathComponent)”" : "Copied \(list.count) paths"
    }

    // MARK: - Saving into folders

    static func sanitize(_ name: String) -> String {
        name.trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: "/", with: "-")
            .replacingOccurrences(of: ":", with: "-")
    }

    static func uniqueURL(in folder: URL, name: String) -> URL {
        var candidate = folder.appendingPathComponent(name)
        guard FileManager.default.fileExists(atPath: candidate.path) else { return candidate }
        let base = (name as NSString).deletingPathExtension
        let ext = (name as NSString).pathExtension
        var n = 2
        repeat {
            let next = ext.isEmpty ? "\(base) \(n)" : "\(base) \(n).\(ext)"
            candidate = folder.appendingPathComponent(next)
            n += 1
        } while FileManager.default.fileExists(atPath: candidate.path)
        return candidate
    }

    func createFolder(named raw: String) {
        let name = Self.sanitize(raw)
        let dest = Self.uniqueURL(in: currentFolder, name: name.isEmpty ? "New Folder" : name)
        do {
            try FileManager.default.createDirectory(at: dest, withIntermediateDirectories: false)
            status = "Created the folder “\(dest.lastPathComponent)” in \(currentFolder.lastPathComponent)"
            pendingSelect = [dest]
            load()
        } catch {
            status = "Could not create the folder: \(error.localizedDescription)"
        }
    }

    func rename(_ url: URL, to raw: String) {
        let name = Self.sanitize(raw)
        guard !name.isEmpty, name != url.lastPathComponent else { return }
        let dest = url.deletingLastPathComponent().appendingPathComponent(name)
        let caseOnly = name.lowercased() == url.lastPathComponent.lowercased()
        if FileManager.default.fileExists(atPath: dest.path) && !caseOnly {
            status = "“\(name)” already exists in this folder"
            return
        }
        do {
            try FileManager.default.moveItem(at: url, to: dest)
            followMove(url, dest)
            status = "Renamed “\(url.lastPathComponent)” to “\(name)”"
            pendingSelect = [dest]
            load()
        } catch {
            status = "Could not rename: \(error.localizedDescription)"
        }
    }

    /// Favorites follow a folder (or anything inside it) when it is renamed or moved.
    func followMove(_ from: URL, _ to: URL) {
        followColors(from, to)
        let old = from.standardizedFileURL.path, new = to.standardizedFileURL.path
        var changed = false
        for i in favorites.indices {
            if favorites[i].path == old {
                favorites[i].path = new; changed = true
            } else if favorites[i].path.hasPrefix(old + "/") {
                favorites[i].path = new + favorites[i].path.dropFirst(old.count); changed = true
            }
            if changed { favorites[i].bookmark = try? URL(fileURLWithPath: favorites[i].path).bookmarkData() }
        }
        if changed { persistFavorites() }
        peer?.followFolder(old, new)
    }

    static func sameVolume(_ a: URL, _ b: URL) -> Bool {
        let ka = try? a.resourceValues(forKeys: [.volumeIdentifierKey]).volumeIdentifier
        let kb = try? b.resourceValues(forKeys: [.volumeIdentifierKey]).volumeIdentifier
        guard let x = ka ?? nil, let y = kb ?? nil else { return false }
        return x.isEqual(y)
    }

    func beginDrag(_ url: URL) -> NSItemProvider {
        cancelRenameClick()
        dragging = selection.contains(url) ? orderedSelection : [url]
        return NSItemProvider(object: url as NSURL)
    }

    /// Drop files into a folder: moved when on the same disk (like Finder), copied otherwise
    /// or when ⌥ Option is held. Moves can be undone from the status line.
    func dropFiles(_ dropped: [URL], into folder: URL, copy: Bool? = nil, useDragging: Bool = true) {
        let forceCopy = copy ?? NSEvent.modifierFlags.contains(.option)
        var urls = dropped.map { $0.standardizedFileURL }
        if useDragging && urls.contains(where: { dragging.contains($0) }) { urls = dragging.map { $0.standardizedFileURL } }
        dragging = []
        let dest = folder.standardizedFileURL
        let valid = urls.filter { u in
            u != dest && u.deletingLastPathComponent().standardizedFileURL != dest && !(dest.path + "/").hasPrefix(u.path + "/")
        }
        guard !valid.isEmpty else {
            status = urls.contains(dest) ? "A folder can't go inside itself" : "Already in “\(dest.lastPathComponent)”"
            return
        }
        let into = dest.lastPathComponent
        // on the same drive a move is instant; to another drive (or with ⌥) the files are copied, with the progress window
        let toCopy = valid.filter { forceCopy || !AppModel.sameVolume($0, dest) }
        let toMove = valid.filter { !toCopy.contains($0) }
        status = "\(toMove.isEmpty ? "Copying" : "Moving") \(valid.count) item\(valid.count == 1 ? "" : "s") into \(into)…"
        DispatchQueue.global(qos: .userInitiated).async {
            var moved: [(from: URL, to: URL)] = []
            var failed: [String] = []
            for s in toMove {
                let target = AppModel.uniqueURL(in: dest, name: s.lastPathComponent)
                do {
                    try FileManager.default.moveItem(at: s, to: target)
                    moved.append((s, target))
                } catch {
                    failed.append((error as NSError).localizedDescription)
                }
            }
            DispatchQueue.main.async {
                for (from, to) in moved { self.followMove(from, to) }
                var parts: [String] = []
                if moved.count == 1 { parts.append("Moved “\(moved[0].from.lastPathComponent)” into \(into)") }
                else if moved.count > 1 { parts.append("Moved \(moved.count) items into \(into)") }
                if !failed.isEmpty { parts.append("\(failed.count) could not be moved: \(failed[0])") }
                if !toMove.isEmpty {
                    self.status = parts.joined(separator: " · ")
                    self.undoStep = moved.isEmpty ? nil : UndoStep(label: "Undo move", pairs: moved)
                    if dest == self.currentFolder { self.pendingSelect = moved.map(\.to) }
                    self.load()
                }
                guard !toCopy.isEmpty else { return }
                if toMove.isEmpty { self.undoStep = nil }
                self.startCopy(toCopy, to: dest) { r in self.copied(r, toCopy.count, dest, after: parts, select: moved.map(\.to)) }
            }
        }
    }

    private func copied(_ r: CopyJob.Result, _ asked: Int, _ dest: URL, after: [String] = [], select: [URL] = []) {
        var parts = after
        let into = dest.lastPathComponent
        if r.stopped { parts.append("Copy stopped · \(r.copied.count) of \(asked) items are in \(into)") }
        else if r.copied.count == 1 { parts.append("Copied “\(r.copied[0].lastPathComponent)” into \(into)") }
        else if r.copied.count > 1 { parts.append("Copied \(r.copied.count) items into \(into)") }
        if let f = r.failed.first { parts.append("\(r.failed.count) could not be copied: \(f)") }
        status = parts.joined(separator: " · ")
        if dest == currentFolder.standardizedFileURL { pendingSelect = select + r.copied }
        load()
    }

    func trash(_ urls: [URL]) {
        guard !urls.isEmpty else { return }
        var moved: [(from: URL, to: URL)] = []
        var failed = 0
        for u in urls {
            var res: NSURL?
            do {
                try FileManager.default.trashItem(at: u, resultingItemURL: &res)
                if let r = res as URL? { moved.append((u, r)) }
            } catch { failed += 1 }
        }
        undoStep = moved.isEmpty ? nil : UndoStep(label: "Put back", pairs: moved)
        var msg = moved.count == 1 ? "Moved “\(moved[0].from.lastPathComponent)” to the Trash" : "Moved \(moved.count) items to the Trash"
        if failed > 0 { msg += " · \(failed) could not be moved" }
        status = msg
        selection = []
        load()
    }

    func undoLast() {
        guard let step = undoStep else { return }
        if step.twoPhase {
            let back = moveTwoPhase(step.pairs.map { (from: $0.to, to: $0.from) })
            undoStep = nil
            status = back.failed.isEmpty ? "Put back the old names of \(back.done.count) items"
                                         : "Put back \(back.done.count) names · \(back.failed.count) could not: \(back.failed[0])"
            pendingSelect = back.done.map(\.to)
            load()
            return
        }
        let list = step.pairs
        var back = 0
        for (from, to) in list where !FileManager.default.fileExists(atPath: from.path) {
            if (try? FileManager.default.moveItem(at: to, to: from)) != nil {
                back += 1
                followMove(to, from)
            }
        }
        undoStep = nil
        status = back == 1 ? "Put back “\(list[0].from.lastPathComponent)”" : "Put back \(back) items"
        pendingSelect = list.map(\.from)
        load()
    }

    /// A cut is waiting as long as nothing else was copied since.
    var cutPending: Bool { !cutItems.isEmpty && pasteboard.changeCount == cutChangeCount }

    func isCut(_ url: URL) -> Bool { cutPending && cutItems.contains(url.standardizedFileURL) }

    /// Cut: marks the selected files; Paste in another folder moves them there.
    func cutSelection() {
        let urls = orderedSelection
        guard !urls.isEmpty else { status = "Select files first, then Cut (⌘X)"; return }
        pasteboard.clearContents()
        pasteboard.writeObjects(urls as [NSURL])
        cutChangeCount = pasteboard.changeCount
        cutItems = Set(urls.map { $0.standardizedFileURL })
        status = (urls.count == 1 ? "Cut “\(urls[0].lastPathComponent)”" : "Cut \(urls.count) items")
            + " · open another folder or tab and Paste (⌘V) to move \(urls.count == 1 ? "it" : "them") there · Esc cancels"
    }

    func cancelCut() {
        guard !cutItems.isEmpty else { return }
        cutItems = []
        status = "Cut cancelled · nothing was moved"
    }

    func copySelectionToPasteboard() {
        let urls = orderedSelection
        guard !urls.isEmpty else { return }
        cutItems = []
        pasteboard.clearContents()
        pasteboard.writeObjects(urls as [NSURL])
        status = urls.count == 1 ? "Copied “\(urls[0].lastPathComponent)” · paste it into any folder" : "Copied \(urls.count) items · paste them into any folder"
    }

    /// Files copied with Copy / ⌘C, here or in Finder.
    func clipboardFiles() -> [URL] {
        (pasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]) ?? []
    }

    private let nothingCopied = "Nothing copied yet · select files and choose Copy (⌘C), here or in Finder"

    /// Paste: copies of the copied files go into the folder (the originals stay where they are).
    func pasteFiles(into folder: URL? = nil) {
        let urls = clipboardFiles()
        guard !urls.isEmpty else { status = nothingCopied; return }
        let dest = (folder ?? currentFolder).standardizedFileURL
        // After Cut, Paste moves the files (Undo move puts them back).
        if cutPending, Set(urls.map { $0.standardizedFileURL }).isSubset(of: cutItems) {
            if urls.allSatisfy({ $0.deletingLastPathComponent().standardizedFileURL == dest }) {
                status = "These are already in “\(dest.lastPathComponent)” · open another folder or tab to paste them"
                return
            }
            cutItems = []
            pasteboard.clearContents()
            dropFiles(urls, into: dest, copy: false, useDragging: false)
            return
        }
        cutItems = []
        copyIn(urls, into: folder)
    }

    /// Move Here: the copied files themselves move into the folder (Undo move puts them back).
    func moveClipboardHere(into folder: URL? = nil) {
        let urls = clipboardFiles()
        guard !urls.isEmpty else { status = nothingCopied; return }
        dropFiles(urls, into: folder ?? currentFolder, copy: false, useDragging: false)
    }

    /// Copies files into the current folder (originals are never moved or changed).
    func copyIn(_ urls: [URL], into folder: URL? = nil) {
        let dest = folder ?? currentFolder
        guard workspace == .browse || folder != nil, !urls.isEmpty else { return }
        status = "Copying \(urls.count) item\(urls.count == 1 ? "" : "s")…"
        startCopy(urls, to: dest) { r in self.copied(r, urls.count, dest.standardizedFileURL) }
    }

    // MARK: - Folder details (favorite tiles, folder previews)

    func requestInfo(_ url: URL) {
        let key = url.path
        guard folderInfo[key] == nil, !infoPending.contains(key) else { return }
        infoPending.insert(key)
        DispatchQueue.global(qos: .utility).async {
            let info = FolderInfo.read(url)
            DispatchQueue.main.async {
                self.folderInfo[key] = info
                self.infoPending.remove(key)
            }
        }
    }

    // MARK: - Search

    var isSearchActive: Bool { !searchText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func setScope(_ s: SearchScope) {
        guard s != searchScope else { return }
        searchScope = s
        if isSearchActive { runSearch() }
    }

    func clearSearch(restore: Bool = true, keepGuide: Bool = false) {
        engine.cancel()
        searchWork?.cancel()
        if !keepGuide { guideClose() }
        clearingSearch = true
        searchText = ""
        clearingSearch = false
        searchResults = []
        searching = false
        searchTruncated = false
        if restore && searchOrigin == .favorites { workspace = .favorites; recomputeFavorites() }
        searchOrigin = .browse
        recompute()
    }

    private func scheduleSearch() {
        searchWork?.cancel()
        guard isSearchActive else {
            engine.cancel()
            if !clearingSearch { guideClose() }      // the search box was emptied by hand
            searchResults = []
            searching = false
            searchTruncated = false
            if searchOrigin == .favorites { workspace = .favorites; recomputeFavorites() }
            searchOrigin = .browse
            recompute()
            return
        }
        if workspace == .favorites {
            searchOrigin = .favorites
            searchScope = .favorites
            workspace = .browse
            selection = []
        }
        let w = DispatchWorkItem { [weak self] in self?.runSearch() }
        searchWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: w)
    }

    func runSearch() {
        engine.cancel()
        searchToken += 1
        let token = searchToken
        let text = searchText
        selection = []
        searchResults = []
        searchTruncated = false
        guard isSearchActive else { searching = false; recompute(); return }
        var seen = Set<URL>()
        let batch: ([FileItem]) -> Void = { [weak self] list in
            guard let self, token == self.searchToken else { return }
            let fresh = list.filter { seen.insert($0.url).inserted }
            guard !fresh.isEmpty else { return }
            self.searchResults += fresh
            self.recompute()
        }
        let done: (Bool) -> Void = { [weak self] truncated in
            guard let self, token == self.searchToken else { return }
            self.searching = false
            self.searchTruncated = truncated
            self.recompute()
        }
        switch searchScope {
        case .folder:
            searching = false
            recompute()
        case .subfolders:
            searching = true
            recompute()
            engine.walk(roots: [currentFolder], includeRoots: false, text: text, showHidden: settings.showHidden,
                        limit: 3000, batch: batch, done: done)
        case .favorites:
            searching = true
            recompute()
            engine.walk(roots: favorites.map(\.url), includeRoots: true, text: text, showHidden: settings.showHidden,
                        limit: 3000, batch: batch, done: done)
        case .mac:
            searching = true
            recompute()
            engine.spotlight(text: text, limit: 2000, batch: batch, done: done)
        }
        guideSearch()
    }

    // MARK: - Folder access (macOS privacy)

    func requestAccess() {
        dialog = nil
        settings.welcomeShown = true
        let home = Locations.home
        var targets = ["Desktop", "Documents", "Downloads", "Pictures"].map { home.appendingPathComponent($0) }
        if let od = Locations.oneDrive { targets.append(od) }
        status = "macOS may ask once for each place: choose Allow"
        DispatchQueue.global(qos: .userInitiated).async {
            var ok: [String] = [], no: [String] = []
            for t in targets {
                let name = t.lastPathComponent.hasPrefix("OneDrive") ? "OneDrive" : t.lastPathComponent
                if (try? FileManager.default.contentsOfDirectory(atPath: t.path)) != nil { ok.append(name) } else { no.append(name) }
            }
            DispatchQueue.main.async {
                if no.isEmpty {
                    self.status = "Nour Files can open \(ok.joined(separator: ", "))"
                } else {
                    self.status = "Not allowed yet: \(no.joined(separator: ", ")) · use Full Disk Access… in the Help menu"
                }
                self.load()
            }
        }
    }

    func openPrivacySettings() {
        if let u = URL(string: "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_AllFiles") {
            NSWorkspace.shared.open(u)
        }
    }

    // MARK: - Dropdown menus

    func toggleMenu(_ id: String) { openMenu = openMenu == id ? nil : id }

    func menuEntries(_ id: String) -> [MenuEntry] {
        switch id {
        case "sort":
            var e = [MenuEntry.head("Sort by")]
            e += SortKey.allCases.map { k in MenuEntry(title: k.title, checked: settings.sortKey == k) { [weak self] in
                guard let self else { return }
                self.settings.sortKey = k; self.settings.ascending = k.naturalAscending; self.recompute() } }
            e.append(.line)
            e.append(MenuEntry(title: settings.sortKey.naturalAscending ? "A to Z" : "Oldest / smallest first",
                               checked: settings.ascending) { [weak self] in self?.settings.ascending = true; self?.recompute() })
            e.append(MenuEntry(title: settings.sortKey.naturalAscending ? "Z to A" : "Newest / largest first",
                               checked: !settings.ascending) { [weak self] in self?.settings.ascending = false; self?.recompute() })
            e.append(.line)
            e.append(MenuEntry(title: "Folders on top", checked: settings.foldersFirst) { [weak self] in
                guard let self else { return }
                self.settings.foldersFirst.toggle(); self.recompute() })
            return e
        case "group":
            var e = [MenuEntry.head("Group by")]
            e += GroupMode.allCases.map { g in MenuEntry(title: g.title, checked: settings.groupMode == g) { [weak self] in self?.setGroup(g) } }
            return e
        case "more":
            return [
                .head("Show"),
                MenuEntry(title: "Hidden files", checked: settings.showHidden) { [weak self] in
                    guard let self else { return }
                    self.setShowHidden(!self.settings.showHidden) },
                MenuEntry(title: "Folders on top", checked: settings.foldersFirst) { [weak self] in
                    guard let self else { return }
                    self.settings.foldersFirst.toggle(); self.recompute() },
                .line,
                .head("Appearance"),
                MenuEntry(title: "Nour Standard", checked: settings.theme == .standard) { [weak self] in self?.setTheme(.standard) },
                MenuEntry(title: "Photoshop Style", checked: settings.theme == .photoshop) { [weak self] in self?.setTheme(.photoshop) },
            ]
        case "favsort":
            var e = [MenuEntry.head("Order favorites by")]
            e += FavSort.allCases.map { s in MenuEntry(title: s.title, checked: settings.favSort == s) { [weak self] in
                self?.settings.favSort = s; self?.recomputeFavorites() } }
            return e
        default:
            return []
        }
    }

    // MARK: - Status line

    var summary: String {
        if workspace == .favorites {
            let n = favorites.count
            var s = n == 1 ? "1 favorite" : "\(n) favorites"
            if !selection.isEmpty { s += " · \(selection.count) selected" }
            return s
        }
        if isSearchActive {
            var s = "\(flat.count) found"
            if searching { s += " · searching…" }
            if searchTruncated { s += " · showing the first results only" }
            return s
        }
        var s = flat.count == 1 ? "1 item" : "\(flat.count) items"
        if kindFilter != nil { s += " of \(items.count)" }
        if !selection.isEmpty {
            s += " · \(selection.count) selected"
            let total = selection.compactMap { item(for: $0)?.size }.reduce(0, +)
            if total > 0 { s += " · \(Fmt.size(total))" }
        }
        return s
    }
}
