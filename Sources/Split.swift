import SwiftUI
import AppKit

// MARK: - Split View: a second folder next to the first
//
// The right pane is an AppModel of its own (folder, back / forward, selection, sizes) tied to the main one, its
// host. Favorites, folder colours, cut files, sort and theme are kept the same on both sides; messages and Undo go to
// the one status line. `active` is the side you last clicked: the preview, the keys and the menus follow it.

/// Where the panes and the path field are in the window (to know which one a click lands in).
final class FrameBox { var left = CGRect.zero, right = CGRect.zero, path = CGRect.zero }

extension AppModel {
    var peer: AppModel? { host ?? pane }

    var active: AppModel {
        if let host { return host.active }
        if paneActive, splitView, workspace == .browse, let pane { return pane }
        return self
    }

    func toggleSplit() {
        setSecond(secondPanel == .off ? .split : .off)
    }

    func openSecond() {
        if workspace != .browse { setWorkspace(.browse) }
        previewExpanded = false
        if pane == nil {
            let other = tabs.first { $0.id != activeTab && $0.folder != currentFolder.path && isDirectory($0.url) }?.url
            let home = Locations.home.standardizedFileURL
            pane = AppModel(host: self, folder: other ?? (currentFolder == home ? home.deletingLastPathComponent() : home))
        } else {
            pane?.load()
        }
        splitView = true
    }

    /// Two folders are on screen now (not the Favorites page).
    var sideBySide: Bool { let h = host ?? self; return h.splitView && h.workspace == .browse }

    /// Which side the sidebar, the preview and the keys work on.
    func useSide(right: Bool) {
        let h = host ?? self
        guard h.sideBySide, h.paneActive != right, !(right && h.pane?.detailIdle == true) else { return }
        h.paneActive = right
    }

    /// Opens a folder in the right pane, starting Split View if it is off.
    func openOnRight(_ url: URL) {
        let h = host ?? self
        h.setSecond(.split)
        h.pane?.go(to: url)
        h.paneActive = true
    }

    /// The other side keeps the same look, sort and choices; each side keeps its own sizes.
    func mirrorSettings() {
        guard !mirroring, let peer else { return }
        let a = settings, b = peer.settings
        let sort = a.sortKey != b.sortKey || a.ascending != b.ascending || a.groupMode != b.groupMode || a.foldersFirst != b.foldersFirst
        let hidden = a.showHidden != b.showHidden
        guard sort || hidden || a.theme != b.theme || a.browseView != b.browseView || a.recentColors != b.recentColors
                || a.openWith != b.openWith else { return }
        var s = b
        s.sortKey = a.sortKey; s.ascending = a.ascending; s.groupMode = a.groupMode; s.foldersFirst = a.foldersFirst
        s.showHidden = a.showHidden; s.theme = a.theme; s.browseView = a.browseView
        s.recentColors = a.recentColors; s.openWith = a.openWith
        peer.mirroring = true
        peer.settings = s
        peer.mirroring = false
        if hidden { peer.load() } else if sort { peer.recompute() }
    }

    func mirror(_ change: (AppModel) -> Void) {
        guard !mirroring, let peer else { return }
        peer.mirroring = true
        change(peer)
        peer.mirroring = false
    }

    /// The folder on this side was moved or renamed from the other side: stay in it.
    func followFolder(_ old: String, _ new: String) {
        let here = currentFolder.path
        guard here == old || here.hasPrefix(old + "/") else { return }
        go(to: URL(fileURLWithPath: new + here.dropFirst(old.count)), record: false)
    }

    /// A click in the window: which side it belongs to, and whether it leaves the full path field.
    func mouseDown(at p: CGPoint) {
        if fullPathShown && !frames.path.contains(p) { fullPathShown = false }
        guard splitView, workspace == .browse, !previewExpanded, dialog == nil, active.dialog == nil, openMenu == nil else { return }
        if frames.right.contains(p) { if !paneActive && pane?.detailIdle != true { paneActive = true } }
        else if frames.left.contains(p) { if paneActive { paneActive = false } }
    }
}

extension View {
    func frameInWindow(_ store: @escaping (CGRect) -> Void) -> some View {
        background(GeometryReader { g in
            Color.clear.onAppear { store(g.frame(in: .global)) }
                .onChange(of: g.frame(in: .global)) { _, f in store(f) }
        })
    }
}

struct SplitPanes: View {
    @EnvironmentObject var m: AppModel
    let pane: AppModel
    @State private var share: CGFloat = 0.5

    var body: some View {
        GeometryReader { g in
            let room = max(0, g.size.width - 10)
            let left = room * share
            HStack(spacing: 0) {
                BrowsePanel()
                    .frame(width: left)
                    .overlay(ring(!m.paneActive))
                    .frameInWindow { m.frames.left = $0 }
                ZStack {
                    Color.clear
                    Capsule().fill(m.p.border).frame(width: 3, height: 38)
                }
                .frame(width: 10).contentShape(Rectangle())
                .onHover { if $0 { NSCursor.resizeLeftRight.push() } else { NSCursor.pop() } }
                .gesture(DragGesture(minimumDistance: 1, coordinateSpace: .named("split"))
                    .onChanged { v in share = min(0.7, max(0.3, v.location.x / max(1, g.size.width))) })
                .onTapGesture(count: 2) { share = 0.5 }
                RightPanel()
                    .environmentObject(pane)
                    .frame(width: room - left)
                    .overlay(ring(m.paneActive))
                    .frameInWindow { m.frames.right = $0 }
            }
            .coordinateSpace(name: "split")
        }
    }

    private func ring(_ on: Bool) -> some View {
        RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous)
            .strokeBorder(on ? m.p.accentBorder : .clear, lineWidth: 1.3).allowsHitTesting(false)
    }
}

/// The right side: its own Back / Forward / Up, a path you can type, and the same list, menus and dock as the left.
struct RightPanel: View {
    @EnvironmentObject var m: AppModel
    @State private var dropping = false

    var body: some View {
        if m.detailIdle {
            DetailHint().overlay(alignment: .topTrailing) {
                QuietButton(title: "", icon: "xmark", inset: true, compact: true) { m.setSecond(.off) }.help("Close Detail View").padding(.top, 14).padding(.trailing, 12)
            }
            .nourPanel()
        } else { folder }
    }

    private var folder: some View {
        VStack(spacing: 0) {
            HStack(spacing: 8) {
                Text(FileManager.default.displayName(atPath: m.currentFolder.path))
                    .font(NFont.headline(24)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                Spacer(minLength: 0)
                if m.isLoading { ProgressView().controlSize(.small) }
                QuietButton(title: "", icon: "xmark", inset: true, compact: true) { m.setSecond(.off) }.help(m.detailRoot == nil ? "Close Split View" : "Close Detail View")
            }
            .frame(height: 32).padding(.leading, 18).padding(.trailing, 12).padding(.top, 12).padding(.bottom, 2)
            PathRow()
            Hairline()
            ZStack {
                if m.loadError != nil { AccessMessage() }
                else if m.flat.isEmpty { EmptyMessage() }
                else if m.settings.browseView == .list { FileListView() }
                else { IconGridView() }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .overlay(alignment: .bottom) { BrowseDock().padding(.horizontal, 12).padding(.bottom, 12) }
        }
        .overlay(alignment: .topTrailing) {
            if !m.typeText.isEmpty { TypeFindBox().padding(.top, 10).padding(.trailing, 14) }
        }
        .nourPanel()
        .overlay(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous)
            .strokeBorder(m.p.accentBorder, lineWidth: dropping ? 2 : 0))
        .onDrop(of: [.fileURL], isTargeted: $dropping) { providers in
            DropKit.urls(providers) { m.dropFiles($0, into: m.currentFolder) }
            return true
        }
    }
}

/// Back, Forward, Up and a path you can type, inside each panel while two are on screen (with one panel: the top bar).
struct PathRow: View {
    @EnvironmentObject var m: AppModel
    @State private var address = ""
    @FocusState private var typing: Bool

    var body: some View {
        HStack(spacing: 5) {
            QuietButton(title: "", icon: "chevron.left", compact: true, enabled: !m.back.isEmpty) { m.goBack() }.help("Back")
            QuietButton(title: "", icon: "chevron.right", compact: true, enabled: !m.forward.isEmpty) { m.goForward() }.help("Forward")
            QuietButton(title: "", icon: "arrow.up", compact: true, enabled: m.canGoUp) { m.goUp() }.help("Enclosing folder")
            if m.detailRoot != nil {
                Text(m.detailTrail).font(NFont.ui(12)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.head)
                    .padding(.horizontal, 6).frame(maxWidth: .infinity, minHeight: 28, alignment: .leading)
                    .help(m.currentFolder.path)
            } else {
                TextField("", text: $address)
                    .textFieldStyle(.plain).font(NFont.ui(12)).foregroundStyle(m.p.text).focused($typing)
                    .onSubmit(open)
                    .onExitCommand { address = m.currentFolder.path; m.endEditing() }
                    .padding(.horizontal, 9).frame(height: 28)
                    .background(RoundedRectangle(cornerRadius: m.p.r(9)).fill(m.p.surface))
                    .overlay(RoundedRectangle(cornerRadius: m.p.r(9)).strokeBorder(typing ? m.p.accentBorder : m.p.border, lineWidth: 1.2))
                    .help(m.currentFolder.path + "\nType a folder path and press Return")
                QuietButton(title: "", icon: "folder", compact: true) { choose() }.help("Choose a folder for this side")
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
        .onAppear { address = m.currentFolder.path }
        .onChange(of: m.currentFolder) { _, u in address = u.path }
    }

    private func open() {
        let text = (address.trimmingCharacters(in: .whitespaces) as NSString).expandingTildeInPath
        let u = text.hasPrefix("/") ? URL(fileURLWithPath: text) : m.currentFolder.appendingPathComponent(text)
        if m.isDirectory(u) { m.go(to: u); address = m.currentFolder.path }
        else { m.status = "Folder not found: \(text)" }
        m.endEditing()
    }

    private func choose() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.prompt = "Open"
        panel.directoryURL = m.currentFolder
        guard let w = m.window else { return }
        panel.beginSheetModal(for: w) { if $0 == .OK, let u = panel.url { m.go(to: u) } }
    }
}

// MARK: - The full path, for a moment (click the folder you are in)

struct FullPathField: NSViewRepresentable {
    let path: String
    let close: () -> Void

    func makeCoordinator() -> Closer { Closer(close: close) }
    final class Closer: NSObject, NSTextFieldDelegate {
        let close: () -> Void
        init(close: @escaping () -> Void) { self.close = close }
        func control(_ control: NSControl, textView: NSTextView, doCommandBy s: Selector) -> Bool {
            if s == #selector(NSResponder.cancelOperation(_:)) || s == #selector(NSResponder.insertNewline(_:)) { close(); return true }
            return false
        }
    }

    func makeNSView(context: Context) -> NSTextField {
        let f = NSTextField(string: path)
        f.isEditable = false
        f.isSelectable = true
        f.isBordered = false
        f.drawsBackground = false
        f.focusRingType = .none
        f.usesSingleLineMode = true
        f.cell?.isScrollable = true
        f.delegate = context.coordinator
        f.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        DispatchQueue.main.async {
            // long paths get smaller letters, down to 11
            for size in [13.0, 12, 11] {
                f.font = .systemFont(ofSize: size, weight: .medium)
                if (path as NSString).size(withAttributes: [.font: f.font!]).width < f.bounds.width - 8 { break }
            }
            f.window?.makeFirstResponder(f)
            f.currentEditor()?.selectAll(nil)
        }
        return f
    }
    func updateNSView(_ f: NSTextField, context: Context) {}
}

struct FullPathBar: View {
    @EnvironmentObject var m: AppModel
    @State private var closer: DispatchWorkItem?

    var body: some View {
        FullPathField(path: m.currentFolder.path) { hide() }
            .frame(height: 18).padding(.horizontal, 9).frame(height: 30).frame(maxWidth: .infinity)
            .background(RoundedRectangle(cornerRadius: m.p.r(9)).fill(m.p.surface))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(9)).strokeBorder(m.p.accentBorder, lineWidth: 1.3))
            .help(m.currentFolder.path + "\n⌘C copies it")
            .frameInWindow { m.frames.path = $0 }
            .onAppear { later(6) }
            .onHover { inside in if inside { closer?.cancel() } else { later(2.5) } }
            .onDisappear { closer?.cancel(); m.endEditing() }
    }

    private func hide() { m.fullPathShown = false }
    private func later(_ s: Double) {
        closer?.cancel()
        let w = DispatchWorkItem { hide() }
        closer = w
        DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: w)
    }
}

// MARK: - Sidebar: which side it opens on

/// On top of the sidebar while Split View is on. It follows the side you click, or choose here.
struct SidePicker: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 8) {
            Text("Open on").font(NFont.ui(12, .medium)).foregroundStyle(m.p.muted).fixedSize()
            Spacer(minLength: 0)
            SegmentedSwitch(options: [(false, "Left", nil), (true, "Right", nil)], selected: m.host != nil, height: 32) { m.useSide(right: $0) }
                .fixedSize()
                .help("Which side Favorites, Locations and Drives open on")
        }
        .padding(.leading, 20).padding(.trailing, 12).padding(.top, 12).padding(.bottom, 2)
    }
}

// MARK: - Sidebar: Trash and disk storage

extension AppModel {
    static let trashURL = Locations.home.appendingPathComponent(".Trash")

    /// macOS shows the Trash to other apps only with Full Disk Access; without it, Finder opens it.
    func openTrash() {
        if (try? FileManager.default.contentsOfDirectory(atPath: Self.trashURL.path)) != nil {
            go(to: Self.trashURL)
        } else {
            NSWorkspace.shared.open(Self.trashURL)
            status = "Trash opened in Finder · to see it here, allow Full Disk Access (Help menu)"
        }
    }
}

struct TrashRow: View {
    @EnvironmentObject var m: AppModel
    @State private var on = false
    var body: some View {
        SidebarRow(title: "Trash", icon: "trash", selected: m.workspace == .browse && m.currentFolder.path == AppModel.trashURL.path) { m.openTrash() }
            .overlay(RoundedRectangle(cornerRadius: m.p.r(10)).strokeBorder(m.p.accentBorder, lineWidth: on ? 2 : 0).allowsHitTesting(false))
            .onDrop(of: [.fileURL], isTargeted: $on) { providers in
                DropKit.urls(providers) { dropped in
                    let urls = dropped.contains { m.dragging.contains($0) } ? m.dragging : dropped
                    m.dragging = []
                    m.trash(urls.filter { !$0.path.hasPrefix(AppModel.trashURL.path + "/") })
                }
                return true
            }
            .contextMenu {
                Button("Open Trash") { m.openTrash() }
                Button("Open in Finder") { NSWorkspace.shared.open(AppModel.trashURL) }
            }
            .help("Drop files here to move them to the Trash")
    }
}

struct DiskStorageBar: View {
    @EnvironmentObject var m: AppModel
    @State private var name = "Disk Storage"
    @State private var total: Int64 = 0
    @State private var free: Int64 = 0

    var body: some View {
        let used = max(0, total - free)
        let part = total > 0 ? Double(used) / Double(total) : 0
        VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text(name).font(NFont.ui(11, .semibold)).foregroundStyle(m.p.text).lineLimit(1)
                Spacer(minLength: 4)
                Text(total > 0 ? "\(Fmt.size(free)) free" : "—").font(NFont.ui(11, .medium)).foregroundStyle(m.p.muted).fixedSize()
            }
            GeometryReader { g in
                Capsule().fill(m.p.border)
                Capsule().fill(part >= 0.92 ? Color(hex: 0xDC2626) : part >= 0.8 ? Color(hex: 0xD97706) : m.p.accent)
                    .frame(width: max(6, g.size.width * part))
            }
            .frame(height: 6)
            Text(total > 0 ? "\(Fmt.size(used)) of \(Fmt.size(total)) used (\(Int((part * 100).rounded()))%)" : "Storage unavailable")
                .font(NFont.ui(10)).foregroundStyle(m.p.muted).lineLimit(1)
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(RoundedRectangle(cornerRadius: m.p.r(10)).fill(m.p.inset))
        .padding(.horizontal, 12).padding(.vertical, 8)
        .task(id: m.currentFolder) {
            while !Task.isCancelled { read(); try? await Task.sleep(for: .seconds(30)) }
        }
    }

    private func read() {
        let u = m.currentFolder
        DispatchQueue.global(qos: .utility).async {
            let v = try? u.resourceValues(forKeys: [.volumeNameKey, .volumeTotalCapacityKey, .volumeAvailableCapacityForImportantUsageKey, .volumeAvailableCapacityKey])
            let t = Int64(v?.volumeTotalCapacity ?? 0)
            // "important usage" is what Finder shows; some drives only answer the plain one
            let imp = v?.volumeAvailableCapacityForImportantUsage ?? 0
            let f = imp > 0 ? imp : Int64(v?.volumeAvailableCapacity ?? 0)
            let n = u.path.hasPrefix("/Volumes/") ? (v?.volumeName ?? "Disk Storage") : "Disk Storage"
            DispatchQueue.main.async { name = n; total = t; free = f }
        }
    }
}
