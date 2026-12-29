import SwiftUI
import AppKit

/// The coordinate space shared by the selection box and the item frames.
let selectionSpace = "nour-files-selection"

/// Where each visible row / tile sits, so the selection box knows what it covers.
struct ItemFramesKey: PreferenceKey {
    static var defaultValue: [URL: CGRect] = [:]
    static func reduce(value: inout [URL: CGRect], nextValue: () -> [URL: CGRect]) {
        value.merge(nextValue()) { $1 }
    }
}

extension View {
    func reportFrame(_ url: URL) -> some View {
        background(GeometryReader { g in
            Color.clear.preference(key: ItemFramesKey.self, value: [url: g.frame(in: .named(selectionSpace))])
        })
    }
}

enum BackgroundMenuKind { case folder, favorites }

/// The white area behind a file list or grid:
/// click = clear the selection, drag = selection box, right-click = Paste / Move Here / New Folder…
struct SelectionArea<Content: View>: View {
    @EnvironmentObject var m: AppModel
    let minHeight: CGFloat
    let menu: BackgroundMenuKind
    @ViewBuilder var content: Content

    @State private var frames: [URL: CGRect] = [:]
    @State private var box: CGRect?
    @State private var base: Set<URL> = []

    var body: some View {
        content
            .frame(maxWidth: .infinity, minHeight: minHeight, alignment: .top)
            .background(catcher)
            .overlay(alignment: .topLeading) { boxView }
            .coordinateSpace(name: selectionSpace)
            .onPreferenceChange(ItemFramesKey.self) { frames = $0 }
    }

    private var catcher: some View {
        Color.clear
            .contentShape(Rectangle())
            .onTapGesture { m.clearSelection() }
            .gesture(
                DragGesture(minimumDistance: 4, coordinateSpace: .named(selectionSpace))
                    .onChanged { v in
                        if box == nil {
                            m.openMenu = nil
                            m.endEditing()
                            let f = NSEvent.modifierFlags
                            base = (f.contains(.command) || f.contains(.shift)) ? m.selection : []
                        }
                        let r = CGRect(x: min(v.startLocation.x, v.location.x), y: min(v.startLocation.y, v.location.y),
                                       width: abs(v.location.x - v.startLocation.x), height: abs(v.location.y - v.startLocation.y))
                        box = r
                        let hit = Set(frames.filter { $0.value.intersects(r) }.map(\.key))
                        let new = base.union(hit)
                        if new != m.selection { m.selection = new }
                        if let first = m.currentList.first(where: { hit.contains($0) }) {
                            if m.anchor == nil || !new.contains(m.anchor!) { m.anchor = first }
                            m.focusURL = m.currentList.last(where: { hit.contains($0) }) ?? first
                        }
                    }
                    .onEnded { _ in box = nil }
            )
            .contextMenu { BackgroundMenu(kind: menu) }
    }

    @ViewBuilder private var boxView: some View {
        if let r = box {
            RoundedRectangle(cornerRadius: 3, style: .continuous)
                .fill(m.p.accentSoft.opacity(0.45))
                .overlay(RoundedRectangle(cornerRadius: 3, style: .continuous).strokeBorder(m.p.accentBorder, lineWidth: 1))
                .frame(width: max(r.width, 1), height: max(r.height, 1))
                .offset(x: r.minX, y: r.minY)
                .allowsHitTesting(false)
        }
    }
}

/// Right-click on the empty white area.
struct BackgroundMenu: View {
    @EnvironmentObject var m: AppModel
    let kind: BackgroundMenuKind

    var body: some View {
        switch kind {
        case .folder:
            Button(m.cutPending ? "Paste — Move \(m.cutItems.count) Item\(m.cutItems.count == 1 ? "" : "s") Here" : "Paste") { m.pasteFiles() }
                .disabled(m.isSearchActive)
            Button("Move Here") { m.moveClipboardHere() }.disabled(m.isSearchActive)
            Divider()
            Button("New Folder…") { m.dialog = .newFolder }.disabled(m.isSearchActive)
            Button("Select All") { m.selectAll() }
            Divider()
            if m.isFavorite(m.currentFolder) {
                Button("Remove This Folder from Favorites") { m.removeFavorites([m.currentFolder]) }
            } else {
                Button("Add This Folder to Favorites") { m.addFavorites([m.currentFolder]) }
            }
            Button("Open in Finder") { m.revealInFinder([]) }
            Button("Copy Path") { m.copyPaths([]) }
            PropertiesMenuItem(urls: [m.currentFolder])
        case .favorites:
            Button("Add Folder…") { m.chooseFoldersToFavorite() }
            Button("Select All") { m.selectAll() }
        }
    }
}
