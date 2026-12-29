import AppKit

// MARK: - Reopen where you left off
//
// session.json keeps what was on screen: the page, every tab with its Back history, Split View with the right folder and
// the side in use, the selection, the search, the kind filter, the enlarged preview and full screen. It is written every
// few seconds when something changed, so it is also right after a restart of the Mac.

struct Session: Codable, Equatable {
    struct Place: Codable, Equatable {
        var folder: String
        var back: [String] = []
        var forward: [String] = []
        var selection: [String] = []
    }
    var page = "browse"
    var tabs: [Place] = []
    var tab = 0
    var split = false
    var detail: Bool?                     // the second panel is Detail View
    var right: Place?
    var rightActive = false
    var rightIconSize: Double?
    var rightListSize: Double?
    var rightColumns: [Double]?
    var kind: String?
    var search = ""
    var scope: String?
    var favorites: [String] = []          // selected on the Favorites page
    var enlarged = false
    var fullScreen = false
}

extension Store {
    var sessionURL: URL { dir.appendingPathComponent("session.json") }
    func loadSession() -> Session? { (try? Data(contentsOf: sessionURL)).flatMap { try? JSONDecoder().decode(Session.self, from: $0) } }
    func save(_ s: Session) {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        if let d = try? e.encode(s) { try? d.write(to: sessionURL, options: .atomic) }
    }
}

extension AppModel {
    /// Where this side is now.
    private var place: Session.Place {
        .init(folder: currentFolder.path, back: back.suffix(30).map(\.path), forward: forward.suffix(30).map(\.path),
              selection: workspace == .browse && !isSearchActive ? orderedSelection.prefix(500).map(\.path) : [])
    }

    var session: Session {
        var s = Session()
        s.page = workspace.rawValue
        s.tabs = tabs.map { $0.id == activeTab ? place : .init(folder: $0.folder, back: Array($0.back.suffix(30)), forward: Array($0.forward.suffix(30)), selection: Array($0.selection.prefix(500))) }
        s.tab = tabs.firstIndex { $0.id == activeTab } ?? 0
        if let pane, splitView {
            s.split = true
            s.detail = detailView
            s.right = pane.place
            s.rightActive = paneActive
            s.rightIconSize = pane.settings.iconSize
            s.rightListSize = pane.settings.listSize
            s.rightColumns = [pane.settings.colKind, pane.settings.colDate, pane.settings.colSize]
        }
        s.kind = kindFilter?.rawValue
        if isSearchActive { s.search = searchText; s.scope = searchScope.rawValue }
        if workspace == .favorites { s.favorites = orderedSelection.prefix(500).map(\.path) }
        s.enlarged = previewExpanded
        s.fullScreen = fullScreen
        return s
    }

    /// The folder itself, or the nearest one that is still there; Home when its drive is not connected.
    static func nearest(_ path: String) -> URL {
        let home = Locations.home.standardizedFileURL
        var u = URL(fileURLWithPath: path).standardizedFileURL
        var d: ObjCBool = false
        while !(FileManager.default.fileExists(atPath: u.path, isDirectory: &d) && d.boolValue) {
            u = u.deletingLastPathComponent()
            if u.path == "/" || u.path == "/Volumes" { return home }
        }
        return u
    }

    /// Before the window shows. Not when a folder, page or search was asked for on the command line.
    func restoreSession() {
        guard options.openFolder == nil, options.workspace == nil, options.search == nil, let s = store.loadSession(), !s.tabs.isEmpty else { return }
        let urls = { (p: [String]) in p.map { URL(fileURLWithPath: $0) } }
        let at = min(max(s.tab, 0), s.tabs.count - 1)
        var list: [BrowseTab] = [], active: BrowseTab?
        for (i, p) in s.tabs.enumerated() {
            let there = Self.nearest(p.folder)
            guard i == at || there.path == p.folder else { continue }      // a tab whose folder is gone is left out
            let t = BrowseTab(folder: there.path, back: p.back, forward: p.forward, selection: p.selection)
            list.append(t)
            if i == at { active = t }
        }
        guard let active else { return }
        tabs = list
        activeTab = active.id
        workspace = Workspace(rawValue: s.page) ?? .browse
        currentFolder = active.url
        back = urls(active.back)
        forward = urls(active.forward)
        kindFilter = s.kind.flatMap(KindCategory.init(rawValue:))
        pendingSelect = urls(active.selection)
        load()
        if workspace == .favorites {
            recomputeFavorites()
            pendingSelect = []
            let have = Set(favEntries.map(\.url))
            selection = Set(urls(s.favorites)).intersection(have)
            focusURL = selection.first
        }
        if s.split, let r = s.right {
            let p = AppModel(host: self, folder: Self.nearest(r.folder))
            p.back = urls(r.back)
            p.forward = urls(r.forward)
            p.pendingSelect = urls(r.selection)
            if let v = s.rightIconSize { p.settings.iconSize = v }
            if let v = s.rightListSize { p.settings.listSize = v }
            if let c = s.rightColumns, c.count == 3 { p.settings.colKind = c[0]; p.settings.colDate = c[1]; p.settings.colSize = c[2] }
            pane = p
            splitView = true
            if s.detail == true {
                detailView = true
                detailKeep = active.selection.count == 1
                pane?.detailRoot = detailKeep ? URL(fileURLWithPath: active.selection[0]).standardizedFileURL : nil
                pane?.detailIdle = !detailKeep
            }
            // the search box has the focus for a moment while the window opens, and that chooses the left side
            if s.rightActive { DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in self?.paneActive = true } }
        }
        if !s.search.isEmpty {
            searchScope = s.scope.flatMap(SearchScope.init(rawValue:)) ?? searchScope
            searchText = s.search
        }
        if s.enlarged {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { [weak self] in
                guard let self, self.active.previewItem != nil, self.dialog == nil else { return }
                self.previewExpanded = true
            }
        }
        if s.fullScreen, !options.testWindow {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in
                if let w = self?.window, !w.styleMask.contains(.fullScreen) { w.toggleFullScreen(nil) }
            }
        }
    }

    /// Writes the session when it changed.
    func keepSession() {
        let now = session
        guard now != savedSession else { return }
        savedSession = now
        store.save(now)
    }
}
