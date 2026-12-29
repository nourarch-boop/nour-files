import Foundation

enum Workspace: String, Codable { case favorites, browse }
enum ViewMode: String, Codable { case list, icons }
enum ThemeName: String, Codable { case standard, photoshop }

enum SortKey: String, Codable, CaseIterable {
    case name, kind, modified, created, added, size
    var title: String {
        switch self {
        case .name: return "Name"
        case .kind: return "Kind"
        case .modified: return "Date modified"
        case .created: return "Date created"
        case .added: return "Date added"
        case .size: return "Size"
        }
    }
    var naturalAscending: Bool { self == .name || self == .kind }
}

enum GroupMode: String, Codable, CaseIterable {
    case none, kind, date
    var title: String {
        switch self {
        case .none: return "None"
        case .kind: return "Kind"
        case .date: return "Date modified"
        }
    }
}

enum SearchScope: String, Codable, CaseIterable {
    case folder, subfolders, favorites, mac
    var title: String {
        switch self {
        case .folder: return "This folder"
        case .subfolders: return "With subfolders"
        case .favorites: return "All favorites"
        case .mac: return "Whole Mac"
        }
    }
    var icon: String {
        switch self {
        case .folder: return "folder"
        case .subfolders: return "folder.badge.plus"
        case .favorites: return "star"
        case .mac: return "desktopcomputer"
        }
    }
}

enum FavSort: String, Codable, CaseIterable {
    case manual, name, added, modified
    var title: String {
        switch self {
        case .manual: return "My order"
        case .name: return "Name"
        case .added: return "Date added"
        case .modified: return "Last modified"
        }
    }
}

struct Settings: Codable {
    var theme: ThemeName = .standard
    var browseView: ViewMode = .list
    var favoritesView: ViewMode = .icons
    var iconSize: Double = 120
    var listSize: Double = 24        // list rows: icon size (the dock's size slider in list view)
    var colKind: Double = 150        // list columns (Columns.swift)
    var colDate: Double = 148
    var colSize: Double = 78
    var favCardSize: Double = 214    // favorite cards (the dock's size slider on Favorites)
    var sortKey: SortKey = .name
    var ascending = true
    var groupMode: GroupMode = .none
    var foldersFirst = true
    var showHidden = false
    var previewWidth: Double = 400
    var lastFolder: String?
    var welcomeShown = false
    var favSort: FavSort = .manual
    var searchScope: SearchScope = .subfolders
    var openTabs: [String] = []
    var recentColors: [String] = []
    /// "Always open with": file extension → app path (Nour Files honours it even if macOS could not be told).
    var openWith: [String: String] = [:]
    var activeTabIndex = 0

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let d = Settings()
        theme = (try? c.decodeIfPresent(ThemeName.self, forKey: .theme)) ?? d.theme
        browseView = (try? c.decodeIfPresent(ViewMode.self, forKey: .browseView)) ?? d.browseView
        favoritesView = (try? c.decodeIfPresent(ViewMode.self, forKey: .favoritesView)) ?? d.favoritesView
        iconSize = (try? c.decodeIfPresent(Double.self, forKey: .iconSize)) ?? d.iconSize
        listSize = (try? c.decodeIfPresent(Double.self, forKey: .listSize)) ?? d.listSize
        colKind = min(900, max(44, (try? c.decodeIfPresent(Double.self, forKey: .colKind)) ?? d.colKind))
        colDate = min(900, max(60, (try? c.decodeIfPresent(Double.self, forKey: .colDate)) ?? d.colDate))
        colSize = min(900, max(48, (try? c.decodeIfPresent(Double.self, forKey: .colSize)) ?? d.colSize))
        favCardSize = (try? c.decodeIfPresent(Double.self, forKey: .favCardSize)) ?? d.favCardSize
        sortKey = (try? c.decodeIfPresent(SortKey.self, forKey: .sortKey)) ?? d.sortKey
        ascending = (try? c.decodeIfPresent(Bool.self, forKey: .ascending)) ?? d.ascending
        groupMode = (try? c.decodeIfPresent(GroupMode.self, forKey: .groupMode)) ?? d.groupMode
        foldersFirst = (try? c.decodeIfPresent(Bool.self, forKey: .foldersFirst)) ?? d.foldersFirst
        showHidden = (try? c.decodeIfPresent(Bool.self, forKey: .showHidden)) ?? d.showHidden
        previewWidth = (try? c.decodeIfPresent(Double.self, forKey: .previewWidth)) ?? d.previewWidth
        lastFolder = try? c.decodeIfPresent(String.self, forKey: .lastFolder)
        openTabs = (try? c.decodeIfPresent([String].self, forKey: .openTabs)) ?? []
        recentColors = (try? c.decodeIfPresent([String].self, forKey: .recentColors)) ?? []
        openWith = (try? c.decodeIfPresent([String: String].self, forKey: .openWith)) ?? [:]
        activeTabIndex = (try? c.decodeIfPresent(Int.self, forKey: .activeTabIndex)) ?? 0
        welcomeShown = (try? c.decodeIfPresent(Bool.self, forKey: .welcomeShown)) ?? d.welcomeShown
        favSort = (try? c.decodeIfPresent(FavSort.self, forKey: .favSort)) ?? d.favSort
        searchScope = (try? c.decodeIfPresent(SearchScope.self, forKey: .searchScope)) ?? d.searchScope
    }
}

struct Favorite: Codable, Identifiable, Hashable {
    var id = UUID()
    var path: String
    var label: String?
    var added = Date()
    var bookmark: Data?

    var url: URL { URL(fileURLWithPath: path) }
    var title: String { label ?? FileManager.default.displayName(atPath: path) }
}

/// Everything Nour Files keeps lives in one folder:
/// ~/Library/Application Support/Nour Files (or --data-dir for tests).
final class Store {
    let dir: URL
    private let enc: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        e.dateEncodingStrategy = .iso8601
        return e
    }()
    private let dec: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    init(dir: URL) {
        self.dir = dir
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    }

    var settingsURL: URL { dir.appendingPathComponent("settings.json") }
    var favoritesURL: URL { dir.appendingPathComponent("favorites.json") }
    var colorsURL: URL { dir.appendingPathComponent("folder-colors.json") }

    func loadColors() -> [String: String] {
        guard let data = try? Data(contentsOf: colorsURL), let c = try? dec.decode([String: String].self, from: data) else { return [:] }
        return c
    }

    func saveColors(_ c: [String: String]) {
        if let data = try? enc.encode(c) { try? data.write(to: colorsURL, options: .atomic) }
    }

    func loadSettings() -> Settings {
        guard let data = try? Data(contentsOf: settingsURL), let s = try? dec.decode(Settings.self, from: data) else { return Settings() }
        return s
    }

    func save(_ s: Settings) {
        if let data = try? enc.encode(s) { try? data.write(to: settingsURL, options: .atomic) }
    }

    func loadFavorites() -> [Favorite] {
        guard let data = try? Data(contentsOf: favoritesURL), var favs = try? dec.decode([Favorite].self, from: data) else { return [] }
        // Follow folders that were moved or renamed since they were starred.
        var changed = false
        for i in favs.indices {
            guard !FileManager.default.fileExists(atPath: favs[i].path), let bm = favs[i].bookmark else { continue }
            var stale = false
            if let u = try? URL(resolvingBookmarkData: bm, options: [.withoutUI], relativeTo: nil, bookmarkDataIsStale: &stale),
               FileManager.default.fileExists(atPath: u.path) {
                favs[i].path = u.path
                favs[i].bookmark = try? u.bookmarkData()
                changed = true
            }
        }
        if changed { save(favs) }
        return favs
    }

    func save(_ favs: [Favorite]) {
        if let data = try? enc.encode(favs) { try? data.write(to: favoritesURL, options: .atomic) }
    }
}

/// Command-line options, used for testing and for screenshots.
struct LaunchOptions {
    var dataDir: URL?
    var openFolder: URL?
    var workspace: Workspace?
    var view: ViewMode?
    var select: [URL] = []
    var search: String?
    var scope: SearchScope?
    var theme: ThemeName?
    var size: CGSize?
    var group: GroupMode?
    var sort: SortKey?
    var descending = false
    var kind: KindCategory?
    var noWelcome = false
    var splitTest = false
    var featureTest = false
    var sessionTest: String?
    var ejectTest: String?
    var fullPath = false
    var mediaTest = false
    var testWindow = false       // test runs (--data-dir or --test-window): built-in screen only, no keyboard
    var welcome = false
    var printWindow = false
    var quickLook = false
    var hitTest = false
    var pdfSteps = 0
    var expand = false
    var dropSource: URL?
    var dropInto: URL?
    var undoAfter = false
    var unzip: URL?
    var wallpaperTest: URL?
    var typeTest: String?
    var typeStep = 0
    var printGuide = false
    var guideScript: [String] = []
    var lagProbe = false
    var series: [URL] = []
    var seriesName: String?
    var seriesStart = 1
    var seriesPad = false
    var fill = false
    var pasteFrom: URL?
    var combine: [URL] = []
    var tabs: [URL] = []
    var cut: [URL] = []
    var privatePasteboard = false
    var compress: [URL] = []
    var moveFrom: URL?

    static func parse(_ args: [String]) -> LaunchOptions {
        var o = LaunchOptions()
        var i = 1
        func next() -> String? { i += 1; return i < args.count ? args[i] : nil }
        while i < args.count {
            switch args[i] {
            case "--data-dir": o.dataDir = next().map { URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath) }
                o.testWindow = true   // a test run: keep it on the built-in screen, away from the keyboard
            case "--open": o.openFolder = next().map { URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath) }
            case "--workspace": o.workspace = next().flatMap(Workspace.init(rawValue:))
            case "--view": o.view = next().flatMap(ViewMode.init(rawValue:))
            case "--select": if let s = next() { o.select.append(URL(fileURLWithPath: (s as NSString).expandingTildeInPath)) }
            case "--search": o.search = next()
            case "--scope": o.scope = next().flatMap(SearchScope.init(rawValue:))
            case "--theme": o.theme = next().flatMap(ThemeName.init(rawValue:))
            case "--group": o.group = next().flatMap(GroupMode.init(rawValue:))
            case "--sort": o.sort = next().flatMap(SortKey.init(rawValue:))
            case "--desc": o.descending = true
            case "--kind": o.kind = next().flatMap(KindCategory.init(rawValue:))
            case "--split-test": o.splitTest = true
            case "--feature-test": o.featureTest = true
            case "--eject-test": o.ejectTest = next()
            case "--session-test": o.sessionTest = next()
            case "--media-test": o.mediaTest = true
            case "--full-path": o.fullPath = true
            case "--no-welcome": o.noWelcome = true
            case "--test-window": o.testWindow = true
            case "--welcome": o.welcome = true
            case "--print-window": o.printWindow = true
            case "--hit": o.hitTest = true
            case "--pdf-steps": o.pdfSteps = Int(next() ?? "0") ?? 0
            case "--expand": o.expand = true
            case "--drop": o.dropSource = next().map { URL(fileURLWithPath: $0) }
            case "--into": o.dropInto = next().map { URL(fileURLWithPath: $0) }
            case "--undo-after": o.undoAfter = true
            case "--fill": o.fill = true
            case "--private-pasteboard": o.privatePasteboard = true
            case "--cut": if let s = next() { o.cut.append(URL(fileURLWithPath: s).standardizedFileURL) }
            case "--tab": if let s = next() { o.tabs.append(URL(fileURLWithPath: s)) }
            case "--combine": if let s = next() { o.combine.append(URL(fileURLWithPath: s)) }
            case "--compress": if let s = next() { o.compress.append(URL(fileURLWithPath: s)) }
            case "--paste-from": o.pasteFrom = next().map { URL(fileURLWithPath: $0) }
            case "--move-from": o.moveFrom = next().map { URL(fileURLWithPath: $0) }
            case "--unzip": o.unzip = next().map { URL(fileURLWithPath: $0) }
            case "--wallpaper-test": o.wallpaperTest = next().map { URL(fileURLWithPath: $0) }
            case "--type": o.typeTest = next()
            case "--type-step": o.typeStep = Int(next() ?? "0") ?? 0
            case "--print-guide": o.printGuide = true
            case "--lag-probe": o.lagProbe = true
            case "--guide-script":   // e.g. "row,row,esc" — see runTestSteps
                o.guideScript = (next() ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
                o.printGuide = true
            case "--series": if let s = next() { o.series.append(URL(fileURLWithPath: s).standardizedFileURL) }
            case "--series-name": o.seriesName = next()
            case "--series-start": o.seriesStart = Int(next() ?? "1") ?? 1
            case "--series-pad": o.seriesPad = true
            case "--size":
                if let s = next() {
                    let parts = s.split(separator: "x").compactMap { Double($0) }
                    if parts.count == 2 { o.size = CGSize(width: parts[0], height: parts[1]) }
                }
            default: break
            }
            i += 1
        }
        return o
    }
}
