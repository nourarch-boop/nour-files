import SwiftUI
import AppKit

struct MenuAnchorKey: PreferenceKey {
    static var defaultValue: [String: Anchor<CGRect>] = [:]
    static func reduce(value: inout [String: Anchor<CGRect>], nextValue: () -> [String: Anchor<CGRect>]) {
        value.merge(nextValue()) { $1 }
    }
}

struct RootView: View {
    @EnvironmentObject var m: AppModel
    @State private var dragStartWidth: Double?

    private var split: Bool { m.splitView && m.workspace == .browse }

    var body: some View {
        ZStack(alignment: .topLeading) {
            m.p.bg.ignoresSafeArea()
            VStack(spacing: 10) {
                GeometryReader { g in TopRow(narrow: g.size.width < 1300) }.frame(height: 48)
                ToolbarBar()
                GeometryReader { geo in HStack(spacing: 0) {
                    // Split View: Favorites, Locations and Drives open on the side you are working in
                    SidebarPanel().environmentObject(m.detailView ? m : m.active).frame(width: 238)
                    Spacer().frame(width: 10)
                    if m.previewExpanded && m.active.previewItem != nil {
                        // Enlarged preview: the file list steps aside (arrows still move through it, Esc brings it back)
                        PreviewPanel().environmentObject(m.active).frame(maxWidth: .infinity)
                    } else {
                        Group {
                            if m.workspace == .favorites { FavoritesPanel() }
                            else if m.splitView, let pane = m.pane { SplitPanes(pane: pane) }
                            else { BrowsePanel() }
                        }
                        .frame(minWidth: split ? 200 : 420, maxWidth: .infinity)
                        resizeHandle
                        // two folders need room: the preview gives some way while Split View is on
                        PreviewPanel().environmentObject(m.active)
                            .frame(width: split ? max(260, min(m.settings.previewWidth, geo.size.width - 258 - 760)) : m.settings.previewWidth)
                    }
                } }
                .frame(maxHeight: .infinity)
                StatusLine()
            }
            .padding(.horizontal, 12)
            .padding(.bottom, 6)
            // the floating sub folder guide (FolderGuide.swift): on top of the lists, under menus and dialogs
            GuideLayer(box: m.guideBox, model: m, dark: m.p.dark).equatable()
        }
        .ignoresSafeArea()
        .overlayPreferenceValue(MenuAnchorKey.self) { anchors in
            GeometryReader { geo in
                if let id = m.openMenu, let a = anchors[id] {
                    let r = geo[a]
                    ZStack(alignment: .topLeading) {
                        Color.black.opacity(0.001)
                            .contentShape(Rectangle())
                            .onTapGesture { m.openMenu = nil }
                        DropdownPanel(id: id)
                            .fixedSize()
                            .alignmentGuide(.leading) { d in
                                let x = min(r.minX, geo.size.width - d.width - 12)
                                return -max(12, x)
                            }
                            .alignmentGuide(.top) { _ in -(r.maxY + 6) }
                    }
                    .frame(width: geo.size.width, height: geo.size.height, alignment: .topLeading)
                }
            }
        }
        .overlay { CopyLayer() }
        .overlay { ToastLayer() }
        .overlay { DialogHost().environmentObject(m.active) }
        .environment(\.colorScheme, m.p.dark ? .dark : .light)
    }

    /// Drag to make the preview wider or narrower.
    private var resizeHandle: some View {
        ZStack {
            Color.clear
            Capsule().fill(m.p.border).frame(width: 3, height: 38)
        }
        .frame(width: 10)
        .contentShape(Rectangle())
        .onHover { inside in if inside { NSCursor.resizeLeftRight.push() } else { NSCursor.pop() } }
        .gesture(DragGesture(minimumDistance: 1)
            .onChanged { v in
                if dragStartWidth == nil { dragStartWidth = m.settings.previewWidth }
                let w = (dragStartWidth ?? 400) - v.translation.width
                m.settings.previewWidth = min(900, max(300, w))
            }
            .onEnded { _ in dragStartWidth = nil })
    }
}

// MARK: - Top row: workspace switch, search, the card button

struct TopRow: View {
    @EnvironmentObject var m: AppModel
    var narrow = false
    var body: some View {
        HStack(spacing: 12) {
            Spacer().frame(width: m.fullScreen ? 0 : 68)
            SegmentedSwitch(options: [(Workspace.favorites, "Favorites", "star"), (Workspace.browse, "Browse", "folder")],
                            selected: m.workspace) { m.setWorkspace($0) }
                .fixedSize()
            // tabs only get the space that is left; with many tabs they scroll sideways
            TabStrip()
                .frame(minWidth: 180, maxWidth: .infinity, alignment: .leading)
                .layoutPriority(-1)
            SearchField().frame(minWidth: 170, idealWidth: m.tabs.count > 3 ? 230 : 340, maxWidth: m.tabs.count > 3 ? 230 : 340)
            SecondPanelButtons(iconsOnly: narrow)
            TopCard().environmentObject(m.active)
        }
        .frame(height: 44)
        .padding(.top, 4)
        .background(TitleBarArea())
    }
}

/// The card button follows the side you are working in.
struct TopCard: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        CardButton(title: m.cardTitle, icon: m.cardIcon) { m.cardAction() }
            .fixedSize()
            .help(m.workspace == .favorites ? "Choose folders to keep in Favorites" : "Keep this folder (or the selected items) one click away")
    }
}

struct SummaryText: View {
    @EnvironmentObject var m: AppModel
    var body: some View { Text(m.summary).font(NFont.ui(12)).foregroundStyle(m.p.muted).lineLimit(1) }
}

struct SearchField: View {
    @EnvironmentObject var m: AppModel
    @FocusState private var focused: Bool
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass").font(.system(size: 13, weight: .semibold)).foregroundStyle(m.p.muted)
            TextField("", text: $m.searchText, prompt: Text(prompt).foregroundStyle(m.p.muted))
                .textFieldStyle(.plain)
                .font(NFont.ui(13))
                .foregroundStyle(m.p.text)
                .focused($focused)
            if !m.searchText.isEmpty {
                Button { m.clearSearch() } label: {
                    Image(systemName: "xmark.circle.fill").font(.system(size: 13)).foregroundStyle(m.p.muted)
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.horizontal, 12)
        .frame(height: 36)
        .background(RoundedRectangle(cornerRadius: m.p.r(11), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(11), style: .continuous)
            .strokeBorder(focused ? m.p.accentBorder : m.p.border, lineWidth: focused ? 1.5 : 1.2))
        .onChange(of: focused) { _, on in if on { m.paneActive = false } }
        .onChange(of: m.focusSearchToken) { _, _ in focused = true }
    }

    private var prompt: String {
        m.workspace == .favorites ? "Search all favorites" : "Search \(m.currentFolder.lastPathComponent)"
    }
}

// MARK: - Toolbar bar

struct ToolbarBar: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 8) {
            Text("Nour Files").font(NFont.ui(19, .bold)).tracking(-0.3).foregroundStyle(m.p.text).fixedSize()
            Pill(text: "Files 1.0")
            if !m.sideBySide { Hairline(vertical: true).frame(height: 26).padding(.horizontal, 4) }
            if m.sideBySide {
                EmptyView()          // each panel has its own Back, Forward, Up and path (PathRow)
            } else if m.workspace == .browse {
                QuietButton(title: "", icon: "chevron.left", compact: true, enabled: !m.back.isEmpty) { m.goBack() }.help("Back")
                QuietButton(title: "", icon: "chevron.right", compact: true, enabled: !m.forward.isEmpty) { m.goForward() }.help("Forward")
                QuietButton(title: "", icon: "arrow.up", compact: true, enabled: m.canGoUp) { m.goUp() }.help("Enclosing folder")
                if m.fullPathShown { FullPathBar().padding(.leading, 4) } else { Breadcrumbs().padding(.leading, 4) }
            } else {
                Image(systemName: "star.fill").font(.system(size: 12)).foregroundStyle(m.p.muted)
                Text("Favorites").font(NFont.ui(13, .semibold)).foregroundStyle(m.p.text)
                Text("· saved on this Mac").font(NFont.ui(12)).foregroundStyle(m.p.muted)
            }
            Spacer(minLength: 8)
            SegmentedSwitch(options: [(ViewMode.list, "List", "list.bullet"), (ViewMode.icons, "Icons", "square.grid.2x2")],
                            selected: m.viewMode, height: 32, iconOnly: true) { m.setView($0) }
            if m.workspace == .browse {
                DropButton(id: "sort", title: "Sort", value: m.settings.sortKey.title,
                           icon: m.settings.ascending ? "arrow.up" : "arrow.down")
                DropButton(id: "group", title: "Group", value: m.settings.groupMode.title, icon: nil)
            } else {
                DropButton(id: "favsort", title: "Order", value: m.settings.favSort.title, icon: nil)
            }
            DropButton(id: "more", title: "", value: "", icon: "ellipsis")
        }
        .padding(.horizontal, 14)
        .frame(height: 54)
        .background(TitleBarArea())
        .nourPanel()
    }
}

struct Breadcrumbs: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        let crumbs = Self.crumbs(for: m.currentFolder)
        HStack(spacing: 2) {
            ForEach(Array(crumbs.enumerated()), id: \.offset) { i, c in
                if i > 0 {
                    Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)).foregroundStyle(m.p.muted.opacity(0.7))
                }
                CrumbButton(title: c.title, icon: c.icon, last: i == crumbs.count - 1) {
                    if i == crumbs.count - 1 { m.fullPathShown = true } else { m.go(to: c.url) }
                }
                .help(i == crumbs.count - 1 ? "Click to see the full path" : c.url.path)
                    .folderDrop(i == crumbs.count - 1 ? nil : c.url, radius: 8)
            }
        }
        .lineLimit(1)
        .layoutPriority(-1)
    }

    struct Crumb { let title: String; let icon: String?; let url: URL }

    static func crumbs(for url: URL) -> [Crumb] {
        let (root, rootTitle, rootIcon) = Locations.crumbRoot(for: url)
        var list: [Crumb] = []
        var u = url.standardizedFileURL
        while u.path.count > root.path.count {
            list.insert(Crumb(title: FileManager.default.displayName(atPath: u.path), icon: nil, url: u), at: 0)
            u = u.deletingLastPathComponent()
        }
        list.insert(Crumb(title: rootTitle, icon: rootIcon, url: root), at: 0)
        if list.count > 6 {
            list = [list[0], Crumb(title: "…", icon: nil, url: list[list.count - 5].url)] + list.suffix(4)
        }
        return list
    }
}

struct CrumbButton: View {
    @EnvironmentObject var m: AppModel
    let title: String
    let icon: String?
    let last: Bool
    let action: () -> Void
    @State private var hover = false
    var body: some View {
        Button(action: action) {
            HStack(spacing: 5) {
                if let icon { Image(systemName: icon).font(.system(size: 11, weight: .semibold)) }
                Text(title).font(NFont.ui(13, last ? .bold : .medium)).lineLimit(1).truncationMode(.middle)
            }
            .foregroundStyle(last ? m.p.text : m.p.text.opacity(0.75))
            .padding(.horizontal, 7).frame(height: 28)
            .background(RoundedRectangle(cornerRadius: m.p.r(8)).fill(hover ? m.p.inset : .clear))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
    }
}

/// A quiet button that opens one of our own dropdown panels (no system menu).
struct DropButton: View {
    @EnvironmentObject var m: AppModel
    let id: String
    let title: String
    let value: String
    let icon: String?
    @State private var hover = false

    var body: some View {
        Button { m.toggleMenu(id) } label: {
            HStack(spacing: 6) {
                if !title.isEmpty {
                    Text(title).font(NFont.ui(12, .medium)).foregroundStyle(m.p.muted)
                    Text(value).font(NFont.ui(12.5, .semibold)).foregroundStyle(m.p.text)
                }
                if let icon { Image(systemName: icon).font(.system(size: 11, weight: .bold)).foregroundStyle(m.p.text) }
                if !title.isEmpty {
                    Image(systemName: "chevron.down").font(.system(size: 8, weight: .bold)).foregroundStyle(m.p.muted)
                }
            }
            .padding(.horizontal, title.isEmpty ? 0 : 11)
            .frame(minWidth: title.isEmpty ? 32 : nil)
            .frame(height: 32)
            .background(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous)
                .fill(m.openMenu == id ? m.p.accentSoft : (hover ? m.p.surfaceAlt : m.p.surface)))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous)
                .strokeBorder(m.openMenu == id ? m.p.accentBorder : (hover ? m.p.borderStrong : m.p.border),
                              lineWidth: m.openMenu == id ? 1.5 : 1.2))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .anchorPreference(key: MenuAnchorKey.self, value: .bounds) { [id: $0] }
    }
}

struct DropdownPanel: View {
    @EnvironmentObject var m: AppModel
    let id: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            ForEach(m.menuEntries(id)) { e in
                if e.divider {
                    Hairline().padding(.vertical, 5).padding(.horizontal, 6)
                } else if e.header {
                    SectionLabel(text: e.title).padding(.horizontal, 10).padding(.top, 6).padding(.bottom, 4)
                } else {
                    DropdownRow(entry: e)
                }
            }
        }
        .padding(8)
        .frame(minWidth: 220, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
        .shadow(color: .black.opacity(m.p.dark ? 0.45 : 0.12), radius: 18, y: 8)
    }
}

struct DropdownRow: View {
    @EnvironmentObject var m: AppModel
    let entry: MenuEntry
    @State private var hover = false
    var body: some View {
        Button {
            entry.action?()
            m.openMenu = nil
        } label: {
            HStack(spacing: 8) {
                Image(systemName: "checkmark").font(.system(size: 11, weight: .bold))
                    .foregroundStyle(m.p.text).opacity(entry.checked ? 1 : 0).frame(width: 14)
                Text(entry.title).font(NFont.ui(13, entry.checked ? .semibold : .regular)).foregroundStyle(m.p.text)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 8).frame(height: 30)
            .background(RoundedRectangle(cornerRadius: m.p.r(9)).fill(hover ? m.p.inset : .clear))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
    }
}

// MARK: - Status line

struct StatusLine: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 10) {
            if m.working > 0 { ProgressView().controlSize(.mini) }
            Text(m.status.isEmpty ? "Favorites are saved on this Mac" : m.status)
                .font(NFont.ui(12)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.middle)
            if let step = m.undoStep {
                Button(step.label) { m.undoLast() }
                    .buttonStyle(.plain)
                    .font(NFont.ui(12, .semibold)).foregroundStyle(m.p.text)
                    .underline()
            }
            Spacer()
            SummaryText().environmentObject(m.active)
        }
        .padding(.horizontal, 8)
        .frame(height: 20)
    }
}

/// The empty parts of the top of the window: drag to move the window,
/// double-click to Fill the screen (around the menu bar and Dock) and again to come back.
struct TitleBarArea: NSViewRepresentable {
    func makeNSView(context: Context) -> TitleBarView { TitleBarView() }
    func updateNSView(_ v: TitleBarView, context: Context) {}
}

final class TitleBarView: NSView {
    override var mouseDownCanMoveWindow: Bool { false }
    override func mouseDown(with event: NSEvent) {
        if event.clickCount == 2 {
            (window as? NourWindow)?.toggleFill()
        } else {
            window?.performDrag(with: event)
        }
    }
}

// MARK: - Tabs (top row)

/// Folder tabs, like the file tab in Nour Studio: white pill for the active one, + for a new tab.
struct TabStrip: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 6) {
            GeometryReader { g in
                let n = CGFloat(max(m.tabs.count, 1))
                // tabs get narrower when there are many (down to 104 pt), then scroll sideways
                let w = max(136, min(190, (g.size.width - 6 * (n - 1) - 2) / n))
                ScrollViewReader { proxy in
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            ForEach(m.tabs) { t in TabPill(tab: t, width: w).id(t.id) }
                        }
                        .padding(.vertical, 3)
                        .padding(.horizontal, 1)
                    }
                    .onChange(of: m.activeTab) { _, id in withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(id) } }
                }
            }
            .frame(height: 42)
            .frame(minWidth: 0, maxWidth: CGFloat(m.tabs.count) * 196 + 2)
            QuietButton(title: "", icon: "plus") { m.newTab() }
                .fixedSize()
                .help("New tab (⌘T) · right-click a folder ▸ Open in New Tab")
        }
    }
}

struct TabPill: View {
    @EnvironmentObject var m: AppModel
    let tab: BrowseTab
    var width: CGFloat = 190
    @State private var hover = false

    var body: some View {
        let active = m.workspace == .browse && m.activeTab == tab.id
        let closable = m.tabs.count > 1
        HStack(spacing: 6) {
            if width >= 156 {
                if let c = m.folderColor(tab.url) {
                    Image(systemName: "folder.fill").font(.system(size: 11.5, weight: .semibold)).foregroundStyle(c)
                } else {
                    Image(systemName: "folder").font(.system(size: 11.5, weight: .semibold)).foregroundStyle(m.p.muted)
                }
            }
            Text(tab.title).font(NFont.ui(13, active ? .semibold : .medium))
                .foregroundStyle(active ? m.p.text : m.p.text.opacity(0.75))
                .lineLimit(1).truncationMode(.middle)
            Spacer(minLength: 0)
            if closable {
                Button { m.closeTab(tab.id) } label: {
                    Image(systemName: "xmark").font(.system(size: 8.5, weight: .bold)).foregroundStyle(m.p.text)
                        .frame(width: 18, height: 18)
                        .background(Circle().fill(m.p.inset))
                }
                .buttonStyle(.plain)
                .opacity(active || hover ? 1 : 0)
                .help("Close tab (⌘W)")
            }
        }
        .padding(.leading, 12).padding(.trailing, closable ? 7 : 12)
        .frame(width: width, height: 36, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous)
            .fill(active ? m.p.surface : (hover ? m.p.surfaceAlt : m.p.inset.opacity(0.75))))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous)
            .strokeBorder(active ? m.p.accentBorder : m.p.border.opacity(0.7), lineWidth: active ? 1.5 : 1))
        .contentShape(Rectangle())
        .onTapGesture { m.selectTab(tab.id) }
        .onHover { hover = $0 }
        .help(Fmt.shortPath(tab.url))
        .folderDrop(tab.url, radius: 12)
        .contextMenu {
            Button("New Tab") { m.newTab() }
            Button("Duplicate Tab") { m.newTab(at: tab.url) }
            Divider()
            if m.isFavorite(tab.url) {
                Button("Remove from Favorites") { m.removeFavorites([tab.url]) }
            } else {
                Button("Add to Favorites") { m.addFavorites([tab.url]) }
            }
            Button("Reveal in Finder") { m.revealInFinder([tab.url]) }
            Button("Color…") { m.dialog = .folderColor([tab.url]) }
            Divider()
            Button("Close Tab") { m.closeTab(tab.id) }.disabled(m.tabs.count < 2)
            Button("Close Other Tabs") { m.closeOtherTabs(tab.id) }.disabled(m.tabs.count < 2)
        }
    }
}
