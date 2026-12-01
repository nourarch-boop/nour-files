import SwiftUI
import AppKit
import UniformTypeIdentifiers

// MARK: - Folder guide
//
// When what you search for is not in the folder you are looking at but deeper down, a small floating card lists
// the folders that hold matches, each with how many and its whole path from where you are
// ("Projects › Drawings › Rev B › Sheets"). Click a folder to go straight there, or click a name in its path to go
// down one step at a time: the card stays up, on top of the window, and works its suggestions out again for every
// folder you open, until you reach the folder where the match really is. There it selects the matches, says
// "found here" and closes by itself. Esc or the × closes it early; leaving the folder you started from (another
// tab, Favorites, a folder elsewhere) closes it too.
//
// The looking happens on a background thread, breadth first (the nearest folders first), restarted with every
// letter you type and cancelled as soon as you move; it goes 12 levels down and stops after a time and a size
// limit so big trees (OneDrive, the home folder) never keep the Mac busy.

struct GuideRow: Identifiable, Equatable {
    let url: URL                  // a folder that holds matches
    var count = 0                 // how many, right inside it
    var rel: [String] = []        // the folder names from the one you are in down to it
    var id: String { url.path }
    var name: String { url.lastPathComponent }
}

enum GuideLimit: Equatable {
    case depth, time, size
}

struct GuideState: Equatable {
    var query: String
    var root: URL                 // where the guide started; it follows you only below this folder
    var folder: URL               // the folder it is showing suggestions for
    var rows: [GuideRow] = []     // the nearest folders with matches (up to 12)
    var total = 0                 // matches below `folder`
    var folders = 0               // folders below `folder` that hold matches
    var searching = true
    var limit: GuideLimit?
    var here: [URL] = []          // matches right inside `folder`
    var arrived = false
    var steps = 0                 // folders opened since the card first appeared

    /// The card shows once there is something to say.
    var visible: Bool { arrived || !rows.isEmpty || steps > 0 }
    var nothing: Bool { !searching && rows.isEmpty && here.isEmpty }
}

/// What the card shows, observed by the card alone.
final class GuideBox: ObservableObject {
    @Published var state: GuideState?
    @Published var offset: CGSize = .zero
}

/// Looks through the sub folders of one folder on a background thread.
final class GuideWalker {
    static let maxDepth = 12            // folders below the one you are in
    static let maxSeconds = 6.0
    static let maxFolders = 40_000
    static let maxRows = 12
    static let skipNames: Set<String> = ["node_modules", "__pycache__", ".git", ".Trash"]

    struct Result {
        var here: [URL] = []
        var rows: [GuideRow] = []
        var total = 0
        var folders = 0
        var done = false
        var limit: GuideLimit?
    }

    final class Flag { var on = false }
    private var flag: Flag?

    func cancel() {
        flag?.on = true
        flag = nil
    }

    func walk(folder: URL, text: String, showHidden: Bool, update: @escaping (Result) -> Void) {
        cancel()
        let f = Flag()
        flag = f
        let match = Search.matcher(text)
        let rootPath = folder.standardizedFileURL.path
        DispatchQueue.global(qos: .userInitiated).async {
            let started = Date()
            var res = Result()
            func send(_ r: Result) { DispatchQueue.main.async { if !f.on { update(r) } } }
            func join(_ parent: String, _ name: String) -> String { parent == "/" ? "/" + name : parent + "/" + name }

            // 1. The folder itself: matches right here end the guide's job.
            guard let top = Self.list(rootPath, showHidden: showHidden) else { res.done = true; send(res); return }
            var queue: [(path: String, depth: Int)] = []
            for e in top {
                let full = join(rootPath, e.name)
                if match(e.name) { res.here.append(URL(fileURLWithPath: full, isDirectory: e.dir)) }
                if e.dir && !Self.skipNames.contains(e.name) { queue.append((full, 1)) }
            }
            if !res.here.isEmpty { res.done = true; send(res); return }

            // 2. The sub folders, breadth first: the nearest folders with matches come in first.
            var hits: [String: Int] = [:]      // folder → matches right inside it (the first 5,000 folders)
            var extraFolders = 0, total = 0
            var head = 0, folders = 0, changed = false, deeper = false
            var lastSend = Date(), sentOnce = false
            var limit: GuideLimit?
            func snapshot(done: Bool) -> Result {
                var r = Result()
                let skip = rootPath == "/" ? 1 : rootPath.count + 1
                r.rows = hits.map { path, n in
                    GuideRow(url: URL(fileURLWithPath: path, isDirectory: true), count: n,
                             rel: path.dropFirst(skip).split(separator: "/").map(String.init))
                }
                .sorted { a, b in
                    a.rel.count != b.rel.count ? a.rel.count < b.rel.count
                        : a.url.path.localizedStandardCompare(b.url.path) == .orderedAscending
                }
                if r.rows.count > Self.maxRows { r.rows = Array(r.rows.prefix(Self.maxRows)) }
                r.total = total
                r.folders = hits.count + extraFolders
                r.done = done
                r.limit = limit
                return r
            }
            while head < queue.count {
                if f.on { return }
                if Date().timeIntervalSince(started) > Self.maxSeconds { limit = .time; break }
                if folders >= Self.maxFolders { limit = .size; break }
                let (path, depth) = queue[head]
                head += 1
                folders += 1
                if head > 20_000 { queue.removeFirst(head); head = 0 }       // keep the queue small on big trees
                guard let entries = Self.list(path, showHidden: showHidden) else { continue }
                var found = 0
                for e in entries {
                    if match(e.name) { found += 1 }
                    if e.dir && !Self.skipNames.contains(e.name) {
                        if depth < Self.maxDepth { queue.append((join(path, e.name), depth + 1)) } else { deeper = true }
                    }
                }
                if found > 0 {
                    total += found
                    if hits.count < 5_000 { hits[path] = found } else { extraFolders += 1 }
                    changed = true
                }
                if changed && Date().timeIntervalSince(lastSend) > (sentOnce ? 0.35 : 0.1) {
                    sentOnce = true
                    send(snapshot(done: false))
                    changed = false
                    lastSend = Date()
                }
            }
            if f.on { return }
            if limit == nil && deeper { limit = .depth }
            send(snapshot(done: true))
        }
    }

    /// The names in one folder (fast: no file details), with whether each is a folder to look into.
    /// Links are not followed; packages (apps, Photos libraries…) count as files.
    static func list(_ path: String, showHidden: Bool) -> [(name: String, dir: Bool)]? {
        guard let d = opendir(path) else { return nil }
        defer { closedir(d) }
        var out: [(name: String, dir: Bool)] = []
        while let e = readdir(d) {
            let len = Int(e.pointee.d_namlen)
            let name = withUnsafeBytes(of: &e.pointee.d_name) { raw in
                String(decoding: raw.prefix(len), as: UTF8.self)
            }
            if name == "." || name == ".." { continue }
            if !showHidden && name.hasPrefix(".") { continue }
            let type = Int32(e.pointee.d_type)
            var dir = type == DT_DIR
            if type == DT_UNKNOWN || (dir && !showHidden) {
                var st = stat()
                guard lstat(path + "/" + name, &st) == 0 else { continue }
                dir = (st.st_mode & S_IFMT) == S_IFDIR
                if dir && !showHidden && (st.st_flags & UInt32(UF_HIDDEN)) != 0 { continue }   // e.g. ~/Library
            }
            if dir && name.contains("."),
               (try? URL(fileURLWithPath: path + "/" + name).resourceValues(forKeys: [.isPackageKey]))?.isPackage == true {
                dir = false
            }
            out.append((name, dir))
        }
        return out
    }
}

// MARK: - The guide's logic, kept by the model

extension AppModel {
    /// A new search was typed (or its scope changed): offer the folders below if the folder itself has no match.
    func guideSearch() {
        let q = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !q.isEmpty, workspace == .browse, searchOrigin == .browse,
              searchScope == .folder || searchScope == .subfolders else { guideClose(); return }
        guideCloseWork?.cancel()
        if var g = guide, g.visible {
            // keep the card where it is, with its old suggestions, until the new ones come in
            g.query = q; g.root = currentFolder; g.folder = currentFolder; g.steps = 0
            g.arrived = false; g.searching = true; g.limit = nil; g.here = []
            guide = g
        } else {
            guide = GuideState(query: q, root: currentFolder, folder: currentFolder)
        }
        // a moment after the search itself, so the card and the file list never redraw in the same frame
        guideToken += 1
        guideWalker.cancel()
        let token = guideToken
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) { [weak self] in
            guard let self, token == self.guideToken, self.guide != nil else { return }
            self.guideWalk()
        }
    }

    /// You opened another folder: follow you if it is below where the guide started.
    func guideFolderChanged() {
        guard var g = guide else { return }
        guideCloseWork?.cancel()
        let f = currentFolder.standardizedFileURL
        let rootPath = g.root.standardizedFileURL.path
        let inside = f.path == rootPath || f.path.hasPrefix(rootPath == "/" ? "/" : rootPath + "/")
        guard inside, g.visible else { guideClose(); return }
        g.folder = f
        g.steps += 1
        g.rows = []
        g.total = 0
        g.folders = 0
        g.here = []
        g.arrived = false
        g.searching = true
        g.limit = nil
        guide = g
        guideWalk()
    }

    private func guideWalk() {
        guard let g = guide else { return }
        guideToken += 1
        let token = guideToken
        guideWalker.walk(folder: g.folder, text: g.query, showHidden: settings.showHidden) { [weak self] r in
            guard let self, token == self.guideToken, var g = self.guide else { return }
            if !r.here.isEmpty {
                if g.steps == 0 { self.guideClose(); return }   // the match is in the folder you searched: nothing to guide
                g.here = r.here.sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
                g.rows = []
                g.searching = false
                g.arrived = true
                self.guide = g
                self.guideArrived(g.here, query: g.query)
                return
            }
            g.rows = r.rows
            g.total = r.total
            g.folders = r.folders
            g.searching = !r.done
            g.limit = r.limit
            if r.done && r.rows.isEmpty && g.steps == 0 { self.guideClose(); return }   // nothing anywhere below
            self.guide = g
            if self.options.printGuide { self.printGuide(r.done ? "done" : "update") }
        }
    }

    /// The folder you reached holds the match: select it, say so, and close after a moment.
    private func guideArrived(_ urls: [URL], query: String) {
        let n = urls.count
        status = "“\(query)” is here: \(n == 1 ? "1 item" : "\(n) items") selected"
        let want = Set(urls.map { $0.resolvingSymlinksInPath().path })
        if isLoading {
            pendingSelect = urls
        } else {
            let pick = flat.filter { want.contains($0.url.resolvingSymlinksInPath().path) }.map(\.url)
            if !pick.isEmpty {
                selection = Set(pick)
                anchor = pick.first
                focusURL = pick.first
                scroll(to: pick[0])
            }
        }
        if options.printGuide { printGuide("arrived") }
        let w = DispatchWorkItem { [weak self] in
            guard let self, self.guide?.arrived == true else { return }
            self.guideClose()
        }
        guideCloseWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.8, execute: w)
    }

    func guideClose() {
        guideWalker.cancel()
        guideCloseWork?.cancel()
        guideCloseWork = nil
        guideToken += 1
        if guide != nil { guide = nil }
    }

    /// Straight to the folder that holds the matches.
    func guideGo(_ row: GuideRow) {
        openMenu = nil
        go(to: row.url)
    }

    /// To one folder on the row's path (step 0 = the first folder below where you are); the card follows.
    func guideStep(_ row: GuideRow, _ step: Int) {
        guard let base = guide?.folder, step >= 0, step < row.rel.count else { return }
        openMenu = nil
        go(to: row.rel.prefix(step + 1).reduce(base) { $0.appendingPathComponent($1, isDirectory: true) })
    }

    /// Test aid: what the card shows, on one line.
    func printGuide(_ what: String) {
        guard let g = guide else { print("GUIDE \(what): closed"); fflush(stdout); return }
        let rows = g.rows.map { "\($0.rel.joined(separator: "/"))=\($0.count)" }
        if options.lagProbe { print(String(format: "GUIDE at %.2f", Date().timeIntervalSince(launched))) }
        print("GUIDE \(what): in \(g.folder.lastPathComponent) “\(g.query)” rows [\(rows.joined(separator: ", "))] (\(g.total) in \(g.folders) folders) here \(g.here.map(\.lastPathComponent)) arrived \(g.arrived) searching \(g.searching) limit \(String(describing: g.limit))")
        fflush(stdout)
    }
}

// MARK: - The floating card
//
// The card's views do not watch the app model (which changes many times a second while a search fills the file
// list): they get the palette, the folder colours and the model to call as plain values, so they redraw only when
// the card's own contents change.

private let guideCardWidth: CGFloat = 380

/// The layer over the window that holds the card. Equatable: the window redrawing (often, while a search fills the
/// list) leaves it alone; it redraws when the card's own state changes.
struct GuideLayer: View, Equatable {
    @ObservedObject var box: GuideBox
    let model: AppModel
    let dark: Bool

    static func == (a: GuideLayer, b: GuideLayer) -> Bool { a.box === b.box && a.model === b.model && a.dark == b.dark }

    var body: some View {
        ZStack(alignment: .topTrailing) {
            if let g = box.state, g.visible {
                FolderGuideCard(g: g, box: box, model: model, p: dark ? .photoshop : .standard)
                    .padding(.top, 134).padding(.trailing, 26)
                    .offset(box.offset)
                    .transition(.opacity.combined(with: .scale(scale: 0.94, anchor: .topTrailing)))
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
        .animation(.easeOut(duration: 0.16), value: box.state?.visible == true)
    }
}

struct FolderGuideCard: View {
    let g: GuideState
    @ObservedObject var box: GuideBox
    let model: AppModel
    let p: Palette
    @State private var dragStart: CGSize?
    @State private var handCursor = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            if g.arrived {
                arrivedBody
            } else if !g.rows.isEmpty {
                line
                rowList
                line
                footer
            } else if g.nothing {
                nothingBody
            } else {
                lookingBody
            }
        }
        .frame(width: guideCardWidth)
        .background(RoundedRectangle(cornerRadius: p.r(18), style: .continuous).fill(p.surface))
        .overlay(RoundedRectangle(cornerRadius: p.r(18), style: .continuous).strokeBorder(p.borderStrong, lineWidth: 1))
        .shadow(color: .black.opacity(p.dark ? 0.45 : 0.16), radius: 18, y: 8)
        .contentShape(RoundedRectangle(cornerRadius: p.r(18), style: .continuous))
    }

    private var line: some View { Rectangle().fill(p.border).frame(height: 1).padding(.horizontal, 14) }

    // grip + eyebrow + close, then the search words and what was found
    private var header: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 8) {
                Grip(p: p)
                Text((g.arrived ? "Found" : g.nothing ? "Not this way" : "Found further down").uppercased())
                    .font(NFont.ui(11, .semibold)).tracking(2.6).foregroundStyle(p.muted).lineLimit(1)
                Spacer(minLength: 4)
                CloseDot(p: p) { model.guideClose() }.help("Close (Esc)")
            }
            .frame(height: 22)
            Text("“\(g.query)”")
                .font(NFont.headline(20)).foregroundStyle(p.text).lineLimit(1).truncationMode(.tail)
                .padding(.top, 2)
            Text(subline).font(NFont.ui(12)).foregroundStyle(p.muted).lineLimit(2)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.horizontal, 16).padding(.top, 12).padding(.bottom, 12)
        .contentShape(Rectangle())
        .gesture(drag)
        .onHover { inside in
            if inside && !handCursor { NSCursor.openHand.push(); handCursor = true }
            if !inside && handCursor { NSCursor.pop(); handCursor = false }
        }
        .onDisappear { if handCursor { NSCursor.pop(); handCursor = false } }   // the card closed under the mouse
    }

    private var folderName: String { FileManager.default.displayName(atPath: g.folder.path) }

    private var subline: String {
        if g.arrived {
            let n = g.here.count
            return "Here, in \(folderName) · \(n == 1 ? "1 item" : "\(n) items") selected"
        }
        if g.rows.isEmpty { return g.searching ? "Looking in \(folderName)…" : "Not in \(folderName) or the folders inside it" }
        let folders = g.folders == 1 ? "1 folder" : "\(g.folders.formatted()) folders"
        return "Not in \(folderName) itself · \(g.total.formatted()) in \(folders) further down"
    }

    /// As tall as the rows, up to 400 pt; more rows scroll.
    @ViewBuilder private var rowList: some View {
        if estimatedRowsHeight() <= 400 {
            rows
        } else {
            ScrollView(.vertical) { rows }.frame(height: 400)
        }
    }

    private var rows: some View {
        let base = folderName
        return VStack(spacing: 2) {
            ForEach(g.rows) { r in
                GuideRowView(row: r, base: base, colorHex: model.folderColorHex(r.url), model: model, p: p).equatable()
            }
        }
        .padding(.horizontal, 8).padding(.vertical, 6)
    }

    /// About how tall the rows are (each path wraps onto as many lines as it needs), to decide whether they scroll.
    private func estimatedRowsHeight() -> CGFloat {
        let regular = NSFont(name: "Inter", size: 11.5) ?? .systemFont(ofSize: 11.5)
        let semi = NSFont(name: "Inter SemiBold", size: 11.5) ?? .systemFont(ofSize: 11.5, weight: .semibold)
        func width(_ s: String, _ f: NSFont) -> CGFloat { ceil((s as NSString).size(withAttributes: [.font: f]).width) }
        let available = guideCardWidth - 72          // card and row padding, the icon and its gap
        let baseWidth = min(width(folderName, regular), 140)
        var total: CGFloat = 12
        for r in g.rows {
            var x: CGFloat = 0, lines: CGFloat = 1
            for w in [baseWidth] + r.rel.map({ min(width($0, semi), 200) + width("› ", semi) }) {
                if x > 0 && x + w > available { lines += 1; x = 0 }
                x += w + 3
            }
            total += 7 + 22 + 3 + lines * 16 + 7 + 2
            if total > 400 { break }
        }
        return total
    }

    private var footer: some View {
        HStack(alignment: .top, spacing: 8) {
            if g.searching { ProgressView().controlSize(.mini) }
            Text(footerText).font(NFont.ui(11)).foregroundStyle(p.muted).lineLimit(3)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 16).padding(.vertical, 10)
    }

    private var footerText: String {
        var parts: [String] = []
        if g.searching { parts.append("Looking deeper…") }
        else {
            switch g.limit {
            case .time?: parts.append("Big folder: stopped looking after 6 s.")
            case .size?: parts.append("Big folder: looked through 40,000 folders.")
            case .depth?: parts.append("Looked \(GuideWalker.maxDepth) levels down.")
            case nil: break
            }
        }
        if g.folders > g.rows.count { parts.append("Showing the nearest \(g.rows.count) of \(g.folders.formatted()) folders.") }
        parts.append("Click a folder to go straight there, or a name in its path to go one step.")
        return parts.joined(separator: " ")
    }

    private var lookingBody: some View {
        HStack(spacing: 8) {
            ProgressView().controlSize(.small)
            Text("Looking for matches…").font(NFont.ui(12)).foregroundStyle(p.muted)
        }
        .padding(.horizontal, 16).padding(.bottom, 16)
    }

    private var nothingBody: some View {
        HStack(spacing: 10) {
            Text("This way has no matches.").font(NFont.ui(12)).foregroundStyle(p.muted)
            Spacer()
            QuietButton(title: "Back", icon: "chevron.left", inset: true, compact: true, enabled: !model.back.isEmpty) { model.goBack() }
        }
        .padding(.horizontal, 16).padding(.bottom, 14)
    }

    private var arrivedBody: some View {
        HStack(spacing: 10) {
            ZStack {
                Circle().fill(p.accent)
                Image(systemName: "checkmark").font(.system(size: 11, weight: .bold)).foregroundStyle(p.accentText)
            }
            .frame(width: 22, height: 22)
            Text(g.here.prefix(3).map(\.lastPathComponent).joined(separator: ", ") + (g.here.count > 3 ? "…" : ""))
                .font(NFont.ui(12.5, .semibold)).foregroundStyle(p.text).lineLimit(1).truncationMode(.middle)
        }
        .padding(.horizontal, 16).padding(.bottom, 16)
    }

    /// Drag the card by its top part; it stays inside the window.
    private var drag: some Gesture {
        DragGesture(minimumDistance: 2, coordinateSpace: .global)
            .onChanged { v in
                if dragStart == nil { dragStart = box.offset }
                let s = dragStart ?? .zero
                box.offset = CGSize(width: s.width + v.translation.width, height: s.height + v.translation.height)
            }
            .onEnded { _ in
                dragStart = nil
                box.offset = model.clampedGuideOffset(box.offset)
            }
    }
}

/// One folder that holds matches: its icon, name and count, and its path from where you are; every name on the
/// path can be clicked to go there.
struct GuideRowView: View, Equatable {
    let row: GuideRow
    let base: String
    let colorHex: String?
    let model: AppModel
    let p: Palette
    @State private var hover = false

    static func == (a: GuideRowView, b: GuideRowView) -> Bool {
        a.row == b.row && a.base == b.base && a.colorHex == b.colorHex && a.p.dark == b.p.dark && a.model === b.model
    }

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            GuideFolderIcon(colorHex: colorHex).padding(.top, 1)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 8) {
                    Text(row.name).font(NFont.ui(13, .semibold)).foregroundStyle(p.text).lineLimit(1).truncationMode(.middle)
                    Spacer(minLength: 6)
                    Text("\(row.count)")
                        .font(NFont.ui(12, .bold).monospacedDigit()).foregroundStyle(p.accentText)
                        .padding(.horizontal, 8).frame(minWidth: 30).frame(height: 22)
                        .background(Capsule().fill(p.accent))
                }
                FlowLayout(spacing: 3, lineSpacing: 2) {
                    Text(base).font(NFont.ui(11.5)).foregroundStyle(p.muted).lineLimit(1).frame(maxWidth: 140, alignment: .leading)
                    ForEach(Array(row.rel.enumerated()), id: \.offset) { i, name in
                        PathStep(name: name, last: i == row.rel.count - 1, p: p) {
                            if i == row.rel.count - 1 { model.guideGo(row) } else { model.guideStep(row, i) }
                        }
                    }
                }
            }
        }
        .padding(.horizontal, 8).padding(.vertical, 7)
        .background(RoundedRectangle(cornerRadius: p.r(11), style: .continuous).fill(hover ? p.accentSoft : .clear))
        .contentShape(Rectangle())
        .onTapGesture { model.guideGo(row) }
        .onHover { hover = $0 }
    }
}

/// A folder icon that costs nothing to draw (the user's folder colour when there is one): the rows never wait for
/// macOS to hand over their icons.
private struct GuideFolderIcon: View {
    let colorHex: String?
    static let plain: NSImage = NSWorkspace.shared.icon(for: .folder)

    var body: some View {
        Group {
            if let hex = colorHex {
                FolderGlyph(hex: hex).padding(3)
            } else {
                Image(nsImage: Self.plain).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
            }
        }
        .frame(width: 30, height: 30)
    }
}

/// "› Name" on a row's path: click to go to that folder (its own tap wins over the row's).
private struct PathStep: View {
    let name: String
    let last: Bool
    let p: Palette
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        HStack(spacing: 3) {
            Text("›").font(NFont.ui(11.5, .semibold)).foregroundStyle(p.muted.opacity(0.8))
            Text(name).font(NFont.ui(11.5, last ? .semibold : .medium))
                .foregroundStyle(hover ? p.text : (last ? p.text.opacity(0.85) : p.muted))
                .underline(hover)
                .lineLimit(1).truncationMode(.middle)
                .frame(maxWidth: 200, alignment: .leading)
                .fixedSize(horizontal: true, vertical: false)
        }
        .contentShape(Rectangle())
        .onTapGesture(perform: action)
        .onHover { inside in
            hover = inside
            if inside { NSCursor.pointingHand.push() } else { NSCursor.pop() }
        }
        .onDisappear { if hover { NSCursor.pop(); hover = false } }
    }
}

/// Six dots: the card can be moved by its top part.
private struct Grip: View {
    let p: Palette
    var body: some View {
        VStack(spacing: 2.5) {
            ForEach(0..<3, id: \.self) { _ in
                HStack(spacing: 2.5) {
                    Circle().frame(width: 3, height: 3)
                    Circle().frame(width: 3, height: 3)
                }
            }
        }
        .foregroundStyle(p.muted.opacity(0.75))
        .frame(width: 12, height: 16)
    }
}

/// A small round × button.
private struct CloseDot: View {
    let p: Palette
    let action: () -> Void
    @State private var hover = false
    var body: some View {
        Button(action: action) {
            Image(systemName: "xmark").font(.system(size: 9.5, weight: .bold)).foregroundStyle(p.text.opacity(0.75))
                .frame(width: 22, height: 22)
                .background(Circle().fill(hover ? p.accentSoft : p.inset))
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
    }
}

extension AppModel {
    /// Keeps a dragged card on screen (at least its top part inside the window).
    func clampedGuideOffset(_ o: CGSize) -> CGSize {
        guard let size = window?.contentView?.bounds.size else { return o }
        // the card's home is 26 pt from the right edge and 134 pt from the top
        let minX = -(size.width - 26 - guideCardWidth - 12), maxX: CGFloat = 26 - 12
        let minY: CGFloat = -134 + 52, maxY = size.height - 134 - 90
        return CGSize(width: min(maxX, max(minX, o.width)), height: min(maxY, max(minY, o.height)))
    }
}
