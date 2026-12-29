import SwiftUI
import AppKit
import UniformTypeIdentifiers

// MARK: - Properties: everything about one item, or about all the selected items together
//
// Right-click ▸ Properties… (red, last in every menu) or ⌘I. Counting runs in the background and fills the window
// live; closing it stops the count. Nothing is ever downloaded: files that are only in the cloud are counted, not opened.

struct PropScan {
    struct Share { var files = 0; var size: Int64 = 0; var exts: [String: Int] = [:] }
    struct Big: Identifiable { let url: URL; let size: Int64; var id: URL { url } }
    var files = 0, folders = 0, hidden = 0, empty = 0, unreadable = 0
    var size: Int64 = 0, disk: Int64 = 0
    var cloudFiles = 0, cloudFolders = 0
    var cloudSize: Int64 = 0
    var kinds: [KindCategory: Share] = [:]
    var largest: [Big] = []
    var newest: (URL, Date)?
    var oldest: (URL, Date)?
    var perItem: [URL: Share] = [:]
    var done = false
}

enum PropScanner {
    /// Walks the items (never into other drives, never through aliases) and reports about five times a second.
    static func run(_ urls: [URL], cancel: SearchEngine.CancelFlag, report: @escaping (PropScan) -> Void) {
        let type = Int32(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES), scope = Int32(IOPOL_SCOPE_THREAD)
        let before = getiopolicy_np(type, scope)
        setiopolicy_np(type, scope, Int32(IOPOL_MATERIALIZE_DATALESS_FILES_OFF))
        defer { setiopolicy_np(type, scope, before) }

        var s = PropScan()
        var known: [String: KindCategory] = [:]
        var last = Date()
        for top in urls {
            var share = PropScan.Share()
            let roots = [strdup(top.path), nil]
            defer { free(roots[0]) }
            guard let fts = fts_open(roots, FTS_PHYSICAL | FTS_NOCHDIR | FTS_XDEV, nil) else { s.unreadable += 1; continue }
            defer { fts_close(fts) }
            var appLevel: Int16?                 // inside an app: everything counts as that one app
            while let p = fts_read(fts) {
                if cancel.on { return }
                let e = p.pointee, info = Int32(e.fts_info), level = e.fts_level
                if info == FTS_DP {
                    if appLevel == level { appLevel = nil }
                    else if appLevel == nil, e.fts_number == 0, let st = e.fts_statp, st.pointee.st_flags & UInt32(SF_DATALESS) == 0 { s.empty += 1 }
                    continue
                }
                if info == FTS_DNR || info == FTS_ERR || info == FTS_NS {
                    if let st = e.fts_statp, info == FTS_DNR, st.pointee.st_flags & UInt32(SF_DATALESS) != 0 { s.cloudFolders += 1 } else { s.unreadable += 1 }
                    continue
                }
                guard info != FTS_DC, let st = e.fts_statp?.pointee else { continue }
                if level > 0, let parent = e.fts_parent { parent.pointee.fts_number += 1 }
                let path = String(cString: e.fts_path)
                let name = (path as NSString).lastPathComponent
                let ext = (name as NSString).pathExtension.lowercased()
                if level > 0, name.hasPrefix(".") || st.st_flags & UInt32(UF_HIDDEN) != 0 { s.hidden += 1 }
                if info == FTS_D {
                    if appLevel == nil {
                        if ext == "app" { appLevel = level; s.files += 1; share.files += 1; s.kinds[.app, default: .init()].files += 1; s.kinds[.app]!.exts["app", default: 0] += 1 }
                        else if level > 0 { s.folders += 1 }
                    }
                    continue
                }
                let size = info == FTS_F ? Int64(st.st_size) : 0
                s.size += size
                share.size += size
                s.disk += Int64(st.st_blocks) * 512
                if appLevel != nil { s.kinds[.app, default: .init()].size += size; continue }
                s.files += 1
                share.files += 1
                if st.st_flags & UInt32(SF_DATALESS) != 0 { s.cloudFiles += 1; s.cloudSize += size }
                let cat: KindCategory
                if let c = known[ext] { cat = c } else {
                    cat = KindCategory.of(type: ext.isEmpty ? nil : UTType(filenameExtension: ext), ext: ext, isFolder: false)
                    known[ext] = cat
                }
                s.kinds[cat, default: .init()].files += 1
                s.kinds[cat]!.size += size
                s.kinds[cat]!.exts[ext, default: 0] += 1
                if s.largest.count < 6 || size > s.largest.last!.size {
                    s.largest.append(.init(url: URL(fileURLWithPath: path), size: size))
                    s.largest.sort { $0.size > $1.size }
                    if s.largest.count > 6 { s.largest.removeLast() }
                }
                let when = Date(timeIntervalSince1970: Double(st.st_mtimespec.tv_sec))
                if !name.hasPrefix(".") {
                    if s.newest == nil || when > s.newest!.1 { s.newest = (URL(fileURLWithPath: path), when) }
                    if s.oldest == nil || when < s.oldest!.1 { s.oldest = (URL(fileURLWithPath: path), when) }
                }
                if s.files % 200 == 0, Date().timeIntervalSince(last) > 0.2 {
                    last = Date()
                    s.perItem[top] = share
                    let now = s
                    DispatchQueue.main.async { if !cancel.on { report(now) } }
                }
            }
            s.perItem[top] = share
        }
        s.done = true
        let final = s
        DispatchQueue.main.async { if !cancel.on { report(final) } }
    }
}

struct PropSection: Identifiable { let title: String; var rows: [InfoRow]; var id: String { title } }

final class PropModel: ObservableObject {
    let urls: [URL]
    @Published var items: [FileItem] = []
    @Published var scan = PropScan()
    @Published var about: [InfoRow] = []
    @Published var details: [InfoRow] = []
    @Published var dates: [InfoRow] = []
    @Published var access: [InfoRow] = []
    private let flag = SearchEngine.CancelFlag()

    init(_ urls: [URL]) {
        // in search results a folder and something inside it can both be selected: count it once
        self.urls = urls
        let paths = Set(urls.map(\.path))
        let tops = urls.filter { u in
            var up = u.deletingLastPathComponent()
            while up.path != "/" { if paths.contains(up.path) { return false }; up = up.deletingLastPathComponent() }
            return true
        }
        let flag = flag
        DispatchQueue.global(qos: .userInitiated).async { PropScanner.run(tops, cancel: flag) { [weak self] in self?.scan = $0 } }
    }
    deinit { flag.on = true }

    func load(_ m: AppModel) {
        let urls = urls
        let favorites = urls.filter(m.isFavorite).count
        let colour = urls.count == 1 ? m.folderColorHex(urls[0]) : nil
        let opener = urls.count == 1 && !m.isDirectory(urls[0])
            ? (m.openWithApp(for: urls[0]) ?? NSWorkspace.shared.urlForApplication(toOpen: urls[0])).map(AppModel.appName) : nil
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let items = urls.compactMap { FileItem(url: $0) }
            let one = items.count == 1 && urls.count == 1 ? items[0] : nil
            let cloudOnly = one.map { Self.flags($0.url) & UInt32(SF_DATALESS) != 0 } ?? false
            var about: [InfoRow] = [], details: [InfoRow] = [], dates: [InfoRow] = [], access: [InfoRow] = []
            func add(_ list: inout [InfoRow], _ l: String, _ v: String?) { if let v, !v.isEmpty { list.append(InfoRow(label: l, value: v)) } }

            if let i = one {
                add(&about, "Kind", i.kind + (i.ext.isEmpty || i.isFolder ? "" : "  (.\(i.ext))"))
                if i.isFolder {
                    let f = FolderInfo.read(i.url)
                    add(&about, "Directly inside", f.count == 0 ? "Nothing" : "\(Self.n(f.folders, "folder")), \(Self.n(f.files, "file"))")
                }
                add(&about, "Opens with", opener)
                add(&about, "Path", i.url.path)
                if let to = try? FileManager.default.destinationOfSymbolicLink(atPath: i.url.path) { add(&about, "Points to", to) }
                add(&about, "Tags", (try? i.url.resourceValues(forKeys: [.tagNamesKey]).tagNames)?.joined(separator: ", "))
                add(&about, "Colour", colour)
                add(&about, "Downloaded from", Self.whereFrom(i.url))
                if cloudOnly && !i.isFolder { add(&details, "Details", "Shown once the file is on this Mac") }
                else if i.category == .image { details = Metadata.image(i.url) }
                else if i.category == .pdf { details = Metadata.pdf(i.url) }
                else if Unzipper.canUnzip(i.url) { details = Metadata.archive(i.url) }
                add(&dates, "Created", Fmt.date(i.created))
                add(&dates, "Changed", Fmt.date(i.modified))
                if let a = i.added { add(&dates, "Added here", Fmt.date(a)) }
                if let md = MDItemCreate(nil, i.url.path as CFString), let used = MDItemCopyAttribute(md, kMDItemLastUsedDate) as? Date { add(&dates, "Last opened", Fmt.date(used)) }
            } else {
                var kinds: [String: Int] = [:]
                for i in items { kinds[i.kind, default: 0] += 1 }
                let sorted = kinds.sorted { ($0.value, $1.key) > ($1.value, $0.key) }
                add(&about, "Kinds", sorted.prefix(6).map { "\($0.value) × \($0.key)" }.joined(separator: "\n") + (sorted.count > 6 ? "\n… and \(sorted.count - 6) more kinds" : ""))
                let places = Set(urls.map { $0.deletingLastPathComponent().path })
                add(&about, "Where", places.count == 1 ? Fmt.shortPath(URL(fileURLWithPath: places.first!)) : "\(places.count) different folders")
                func range(_ d: [Date]) -> String? { d.min().map { a in Fmt.day(a) == Fmt.day(d.max()) ? Fmt.day(a) : "\(Fmt.day(a))  to  \(Fmt.day(d.max()))" } }
                add(&dates, "Created", range(items.compactMap(\.created)))
                add(&dates, "Changed", range(items.compactMap(\.modified)))
                add(&dates, "Added here", range(items.compactMap(\.added)))
            }

            let fm = FileManager.default
            let locked = urls.filter { Self.flags($0) & UInt32(UF_IMMUTABLE) != 0 }.count
            let writable = urls.filter { fm.isWritableFile(atPath: $0.path) }.count
            let readable = urls.filter { fm.isReadableFile(atPath: $0.path) }.count
            add(&access, "You can", readable < urls.count ? "Not read \(urls.count == 1 ? "it" : "\(urls.count - readable) of them")"
                : writable == urls.count ? "Read and change" : writable == 0 ? "Read only" : "Read all, change \(writable) of \(urls.count)")
            if locked > 0 { add(&access, "Locked", urls.count == 1 ? "Yes" : "\(locked) of \(urls.count)") }
            if let i = one, let a = try? fm.attributesOfItem(atPath: i.url.path) {
                let p = (a[.posixPermissions] as? Int) ?? 0
                let bits = "rwxrwxrwx".enumerated().map { p & (0o400 >> $0.offset) != 0 ? String($0.element) : "-" }.joined()
                add(&access, "Owner", "\(a[.ownerAccountName] as? String ?? "—")  ·  \(bits)")
            }
            add(&access, "Favorite", favorites == 0 ? "No" : urls.count == 1 ? "Yes" : "\(favorites) of \(urls.count)")
            if let u = urls.first, let v = try? u.resourceValues(forKeys: [.volumeNameKey, .volumeLocalizedFormatDescriptionKey, .volumeTotalCapacityKey, .volumeAvailableCapacityKey, .volumeAvailableCapacityForImportantUsageKey]) {
                let imp = v.volumeAvailableCapacityForImportantUsage ?? 0
                let free = imp > 0 ? imp : Int64(v.volumeAvailableCapacity ?? 0)
                add(&access, "Drive", v.volumeName.map { "\($0)  ·  \(Fmt.size(free)) free of \(Fmt.size(Int64(v.volumeTotalCapacity ?? 0)))" })
                add(&access, "Format", v.volumeLocalizedFormatDescription)
            }
            DispatchQueue.main.async {
                guard let self else { return }
                self.items = items
                self.about = about; self.details = details; self.dates = dates; self.access = access
                if let i = one, !cloudOnly, i.category == .video || i.category == .audio {
                    Metadata.media(i.url) { [weak self] in self?.details = $0 }
                }
            }
        }
    }

    // MARK: words

    static func n(_ v: Int, _ word: String) -> String { "\(num(v)) \(word)\(v == 1 ? "" : "s")" }
    static func num<T: BinaryInteger>(_ v: T) -> String { NumberFormatter.localizedString(from: NSNumber(value: Int64(v)), number: .decimal) }
    static func flags(_ u: URL) -> UInt32 { var st = stat(); return lstat(u.path, &st) == 0 ? st.st_flags : 0 }

    static func whereFrom(_ u: URL) -> String? {
        let key = "com.apple.metadata:kMDItemWhereFroms"
        let size = getxattr(u.path, key, nil, 0, 0, 0)
        guard size > 0 else { return nil }
        var data = Data(count: size)
        guard data.withUnsafeMutableBytes({ getxattr(u.path, key, $0.baseAddress, size, 0, 0) }) == size,
              let list = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String],
              let first = list.first(where: { !$0.isEmpty }) else { return nil }
        return URL(string: first)?.host ?? first
    }

    var single: FileItem? { urls.count == 1 ? items.first : nil }
    var title: String { urls.count == 1 ? (single?.name ?? urls[0].lastPathComponent) : "\(Self.num(urls.count)) items together" }
    var sentence: String {
        if let i = single { return "\(i.kind)  ·  in \(Fmt.shortPath(i.url.deletingLastPathComponent()))" }
        let folders = items.filter(\.isFolder).count, files = items.count - folders
        return [folders > 0 ? Self.n(folders, "folder") : nil, files > 0 ? Self.n(files, "file") : nil].compactMap { $0 }.joined(separator: " and ")
            + (items.isEmpty ? "" : " selected, added up")
    }
    /// Several things to add up (a folder, or more than one item).
    var many: Bool { urls.count > 1 || single?.isFolder == true }

    var inside: [InfoRow] {
        guard many else { return [] }
        var r: [InfoRow] = []
        func add(_ l: String, _ v: String) { r.append(InfoRow(label: l, value: v)) }
        if let n = scan.newest { add("Newest file", "\(n.0.lastPathComponent)\n\(Fmt.date(n.1))") }
        if let o = scan.oldest, scan.files > 1 { add("Oldest file", "\(o.0.lastPathComponent)\n\(Fmt.date(o.1))") }
        if scan.files > 1 { add("Average file", Fmt.size(scan.size / Int64(scan.files))) }
        if scan.empty > 0 { add("Empty folders", Self.num(scan.empty)) }
        if scan.hidden > 0 { add("Hidden", Self.n(scan.hidden, "item")) }
        if scan.cloudFiles > 0 { add("Cloud only", "\(Self.n(scan.cloudFiles, "file"))  ·  \(Fmt.size(scan.cloudSize))") }
        if scan.cloudFolders > 0 { add("Not counted", "\(Self.n(scan.cloudFolders, "folder")) not yet read from the cloud") }
        if scan.unreadable > 0 { add("No access", Self.n(scan.unreadable, "item")) }
        return r
    }

    var sections: [PropSection] {
        [PropSection(title: "About", rows: about), PropSection(title: "Details", rows: details), PropSection(title: "Inside", rows: inside),
         PropSection(title: "Dates", rows: dates), PropSection(title: "Access and drive", rows: access)].filter { !$0.rows.isEmpty }
    }

    var text: String {
        var out = [title, sentence, "", "Size: \(Fmt.size(scan.size)) (\(Self.num(scan.size)) bytes)", "On this Mac: \(Fmt.size(scan.disk))"]
        if many { out.append("Contents: \(Self.n(scan.files, "file")), \(Self.n(scan.folders, "folder"))") }
        for s in sections { out += ["", s.title.uppercased()] + s.rows.map { "\($0.label): \($0.value.replacingOccurrences(of: "\n", with: ", "))" } }
        if many && scan.files > 1 {
            out += ["", "BY KIND"] + shares.map { "\($0.0.title): \(Self.n($0.1.files, "file")), \(Fmt.size($0.1.size))" }
        }
        if urls.count > 1 { out += ["", "ITEMS"] + bySize.map { "\($0.url.lastPathComponent): \(Fmt.size($0.size))" } }
        return out.joined(separator: "\n")
    }

    var shares: [(KindCategory, PropScan.Share)] { scan.kinds.sorted { ($0.value.size, $0.value.files) > ($1.value.size, $1.value.files) }.map { ($0.key, $0.value) } }
    var bySize: [PropScan.Big] { urls.map { .init(url: $0, size: scan.perItem[$0]?.size ?? 0) }.sorted { $0.size > $1.size } }
}

extension KindCategory {
    /// The same colours as the folders of that name.
    var tint: Color {
        switch self {
        case .folder, .document: return Color(hex: 0x245FB7)
        case .image: return Color(hex: 0xD08A2E)
        case .pdf: return Color(hex: 0xB93642)
        case .drawing: return Color(hex: 0x19804B)
        case .video: return Color(hex: 0x157D95)
        case .audio: return Color(hex: 0xB32463)
        case .archive: return Color(hex: 0x5C48B9)
        case .app: return Color(hex: 0x515D6D)
        case .other: return Color(hex: 0x9AA0A6)
        }
    }
}

// MARK: - The window

struct PropertiesCard: View {
    @EnvironmentObject var m: AppModel
    @StateObject private var pm: PropModel
    @State private var offset: CGSize = .zero
    @State private var dragStart: CGSize?
    @State private var natural: CGFloat = 420
    @State private var copied = false

    init(urls: [URL]) { _pm = StateObject(wrappedValue: PropModel(urls)) }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    HStack(alignment: .top, spacing: 14) {
                        well
                        tiles
                    }
                    if pm.many && pm.scan.files > 1 { kindBar }
                    HStack(alignment: .top, spacing: 28) {
                        column(pm.sections.filter { ["About", "Details", "Inside"].contains($0.title) })
                        column(pm.sections.filter { !["About", "Details", "Inside"].contains($0.title) })
                    }
                    if pm.urls.count > 1 { sizeList("Selected items", pm.bySize.prefix(60).map { $0 }, more: pm.urls.count - 60) }
                    if pm.many && pm.scan.files > 1 { sizeList("Largest files", pm.scan.largest, more: 0) }
                }
                .padding(.horizontal, 26).padding(.bottom, 4)
                .background(GeometryReader { g in
                    Color.clear.onAppear { natural = g.size.height }.onChange(of: g.size.height) { _, h in natural = h }
                })
            }
            .frame(height: min(natural, max(260, (m.window?.contentView?.bounds.height ?? 800) - 300)))
            .padding(.top, 16)
            footer
        }
        .frame(width: 780)
        .background(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
        .shadow(color: .black.opacity(m.p.dark ? 0.5 : 0.16), radius: 30, y: 14)
        .offset(offset)
        .onAppear { pm.load(m) }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .top) {
                SectionLabel(text: "Nour Files  /  Properties  /  ⌘I", eyebrow: true)
                Spacer()
                Button { m.dialog = nil } label: {
                    Image(systemName: "xmark").font(.system(size: 11, weight: .bold)).foregroundStyle(m.p.text)
                        .frame(width: 32, height: 32).background(RoundedRectangle(cornerRadius: m.p.r(10)).fill(m.p.inset))
                }
                .buttonStyle(.plain).help("Close (Esc)")
            }
            Text(pm.title).font(NFont.headline(28)).foregroundStyle(m.p.text).lineLimit(2).truncationMode(.middle)
                .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
            Text(pm.sentence).font(NFont.ui(12.5)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.middle).padding(.top, 5)
        }
        .padding(.horizontal, 26).padding(.top, 24)
        .contentShape(Rectangle())
        .gesture(DragGesture()
            .onChanged { v in
                if dragStart == nil { dragStart = offset }
                offset = CGSize(width: (dragStart?.width ?? 0) + v.translation.width, height: (dragStart?.height ?? 0) + v.translation.height)
            }
            .onEnded { _ in dragStart = nil })
    }

    /// The picture: a thumbnail or the folder; for several items, a small fan of the first ones.
    private var well: some View {
        ZStack {
            RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous).fill(m.p.canvas)
            ForEach(Array(pm.items.prefix(pm.urls.count == 1 ? 1 : 3).enumerated().reversed()), id: \.element.id) { i, item in
                let fan = pm.urls.count > 1
                ItemIcon(url: item.url, size: fan ? 84 : 112, isFolder: item.isFolder)
                    .rotationEffect(.degrees(fan ? Double(i) * 9 - 9 : 0))
                    .offset(x: fan ? CGFloat(i) * 30 - 30 : 0)
            }
        }
        .frame(width: 176, height: 148)
        .overlay(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
    }

    private var tiles: some View {
        let s = pm.scan
        let last = pm.single.map(\.modified) ?? pm.items.compactMap(\.modified).max()
        return VStack(spacing: 10) {
            HStack(spacing: 10) {
                tile("Size", Fmt.size(s.size), s.done ? "\(PropModel.num(s.size)) bytes" : "Counting…", strong: true)
                tile("Space on this Mac", Fmt.size(s.disk), s.cloudFiles > 0 ? "\(Fmt.size(s.cloudSize)) only in the cloud" : "What it really takes on the drive")
            }
            HStack(spacing: 10) {
                if pm.many {
                    tile("Contents", PropModel.n(s.files, "file"), s.done ? "in \(PropModel.n(s.folders, "sub folder"))" : "Counting…")
                } else if let d = pm.details.first(where: { ["Dimensions", "Pages", "Duration", "Contains"].contains($0.label) }) {
                    let parts = d.value.components(separatedBy: "  ·  ")
                    let second = d.label == "Pages" ? pm.details.first { $0.label == "Page size" }?.value : parts.count > 1 ? parts[1] : pm.details.first { $0.label == "Resolution" }?.value
                    tile(d.label, parts[0], second ?? pm.single?.kind ?? "")
                } else {
                    tile("Type", pm.single.map { $0.ext.isEmpty ? "—" : "." + $0.ext } ?? "—", pm.single?.kind ?? "")
                }
                tile("Last change", Fmt.day(last ?? nil), (last ?? nil).map(ago) ?? "")
            }
        }
        .frame(maxWidth: .infinity)
    }

    private func ago(_ d: Date) -> String {
        let f = RelativeDateTimeFormatter()
        f.locale = Locale(identifier: "en_GB")
        let time = Fmt.date(d).suffix(5)
        return "\(time)  ·  \(f.localizedString(for: min(d, Date()), relativeTo: Date()))"
    }

    private func tile(_ label: String, _ value: String, _ note: String, strong: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label.uppercased()).font(NFont.ui(10, .bold)).tracking(1.5).foregroundStyle(m.p.muted).lineLimit(1)
            Text(value).font(NFont.ui(strong ? 19 : 17, .semibold)).foregroundStyle(m.p.text).lineLimit(1).minimumScaleFactor(0.7).monospacedDigit()
            Text(note).font(NFont.ui(11)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.middle).monospacedDigit()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 13).frame(height: 69)
        .background(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous).fill(m.p.inset))
    }

    /// One bar for all the space, one colour per kind, then the numbers under it.
    private var kindBar: some View {
        let shares = pm.shares, total = max(1, pm.scan.size)
        return VStack(alignment: .leading, spacing: 10) {
            SectionLabel(text: "What takes the space")
            GeometryReader { g in
                HStack(spacing: 2) {
                    ForEach(shares, id: \.0) { k, s in
                        let w = (g.size.width - CGFloat(shares.count) * 2) * CGFloat(Double(s.size) / Double(total))
                        if w >= 1 { Rectangle().fill(k.tint).frame(width: w) }
                    }
                    Spacer(minLength: 0)
                }
            }
            .frame(height: 12).background(m.p.inset).clipShape(Capsule())
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 28), GridItem(.flexible())], alignment: .leading, spacing: 7) {
                ForEach(shares, id: \.0) { k, s in
                    let ext = s.exts.sorted { ($0.value, $1.key) > ($1.value, $0.key) }.prefix(3).map { "\($0.key.isEmpty ? "no type" : $0.key) \(PropModel.num($0.value))" }.joined(separator: ", ")
                    HStack(spacing: 8) {
                        Circle().fill(k.tint).frame(width: 9, height: 9)
                        Text(k.title).font(NFont.ui(12.5, .semibold)).foregroundStyle(m.p.text).fixedSize()
                        Text(ext).font(NFont.ui(11.5)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.tail)
                        Spacer(minLength: 4)
                        Text(Fmt.size(s.size)).font(NFont.ui(12)).foregroundStyle(m.p.text).monospacedDigit().fixedSize()
                        Text("\(Int((Double(s.size) / Double(total) * 100).rounded()))%").font(NFont.ui(11.5)).foregroundStyle(m.p.muted).monospacedDigit().frame(width: 34, alignment: .trailing)
                    }
                }
            }
        }
    }

    private func column(_ sections: [PropSection]) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            ForEach(sections) { s in
                VStack(alignment: .leading, spacing: 0) {
                    SectionLabel(text: s.title).padding(.bottom, 5)
                    ForEach(s.rows) { r in
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text(r.label).font(NFont.ui(12)).foregroundStyle(m.p.muted).frame(width: 96, alignment: .leading)
                            Text(r.value).font(NFont.ui(12.5)).foregroundStyle(m.p.text).textSelection(.enabled)
                                .fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
                        }
                        .padding(.vertical, 5)
                        Rectangle().fill(m.p.border.opacity(0.55)).frame(height: 1)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .topLeading)
    }

    private func sizeList(_ title: String, _ list: [PropScan.Big], more: Int) -> some View {
        let top = max(1, list.first?.size ?? 1)
        return VStack(alignment: .leading, spacing: 4) {
            SectionLabel(text: title).padding(.bottom, 3)
            ForEach(list) { b in
                PropSizeRow(big: b, part: Double(b.size) / Double(top), files: title == "Selected items" ? pm.scan.perItem[b.url]?.files : nil) {
                    m.dialog = nil
                    m.go(to: b.url.deletingLastPathComponent(), select: [b.url])
                }
            }
            if more > 0 { Text("… and \(PropModel.num(more)) more").font(NFont.ui(11.5)).foregroundStyle(m.p.muted).padding(.leading, 8) }
        }
    }

    private var footer: some View {
        HStack(spacing: 8) {
            QuietButton(title: copied ? "Copied" : "Copy as Text", icon: copied ? "checkmark" : "doc.on.doc", inset: true) {
                m.pasteboard.clearContents()
                m.pasteboard.setString(pm.text, forType: .string)
                copied = true
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.6) { copied = false }
            }
            QuietButton(title: pm.urls.count == 1 ? "Copy Path" : "Copy Paths", icon: "link", inset: true) { m.copyPaths(pm.urls) }
            QuietButton(title: "Reveal in Finder", icon: "macwindow", inset: true) { m.revealInFinder(pm.urls) }
            Spacer()
            if !pm.scan.done { ProgressView().controlSize(.small).padding(.trailing, 6) }
            CardButton(title: "Done", icon: "checkmark") { m.dialog = nil }.keyboardShortcut(.defaultAction)
        }
        .padding(.horizontal, 26).padding(.top, 18).padding(.bottom, 22)
    }
}

/// One file with its size as a soft bar behind it; a click shows it in its folder.
struct PropSizeRow: View {
    @EnvironmentObject var m: AppModel
    let big: PropScan.Big
    let part: Double
    let files: Int?
    let open: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: open) {
            HStack(spacing: 10) {
                Text(big.url.lastPathComponent).font(NFont.ui(12.5)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                Text(files.map { $0 > 1 ? PropModel.n($0, "file") : "" } ?? Fmt.shortPath(big.url.deletingLastPathComponent()))
                    .font(NFont.ui(11.5)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.head)
                Spacer(minLength: 8)
                Text(Fmt.size(big.size)).font(NFont.ui(12, .semibold)).foregroundStyle(m.p.text).monospacedDigit().fixedSize()
            }
            .padding(.horizontal, 10).frame(height: 27)
            .background(alignment: .leading) {
                GeometryReader { g in
                    RoundedRectangle(cornerRadius: m.p.r(7)).fill(hover ? m.p.surfaceAlt : .clear)
                    RoundedRectangle(cornerRadius: m.p.r(7)).fill(m.p.accentSoft.opacity(m.p.dark ? 0.55 : 0.75)).frame(width: max(4, g.size.width * part))
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain).onHover { hover = $0 }
        .help("Show “\(big.url.lastPathComponent)” in its folder")
    }
}

// MARK: - The red menu item

/// Last in every right-click menu.
struct PropertiesMenuItem: View {
    @EnvironmentObject var m: AppModel
    let urls: [URL]
    var body: some View {
        Divider()
        Button(PropertiesMenu.title(urls.count)) { m.dialog = .properties(urls) }
    }
}

enum PropertiesMenu {
    static func title(_ n: Int) -> String { n > 1 ? "Properties of \(n) Items…" : "Properties…" }

    static let red = NSColor(name: nil) { a in
        a.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(srgbRed: 0xFF / 255, green: 0x6B / 255, blue: 0x5A / 255, alpha: 1)
                                                           : NSColor(srgbRed: 0xC0 / 255, green: 0x39 / 255, blue: 0x2B / 255, alpha: 1)
    }

    /// SwiftUI menus cannot be coloured, so the item is painted when its menu opens.
    static func install() {
        NotificationCenter.default.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: nil) { n in
            (n.object as? NSMenu).map(paint)
        }
    }

    static func paint(_ menu: NSMenu) {
        for i in menu.items where i.title.hasPrefix("Properties") && i.title.hasSuffix("…") {
            i.attributedTitle = NSAttributedString(string: i.title, attributes: [.foregroundColor: red, .font: NSFont.menuFont(ofSize: 0).semibold])
            i.image = NSImage(systemSymbolName: "info.circle.fill", accessibilityDescription: nil)?
                .withSymbolConfiguration(.init(paletteColors: [.white, red]))
        }
    }
}

private extension NSFont {
    var semibold: NSFont { NSFont.systemFont(ofSize: pointSize, weight: .semibold) }
}
