import SwiftUI

// MARK: - The floating action dock
//
// One rounded panel floating over the bottom of the list: what is selected, every action for it, and one size
// slider for the files and folders above. It always stays on one row: full labels when there is room, short
// labels when narrower, icons only (names in the tooltips) when narrow.

struct DockItem: Identifiable {
    let id: String
    let title: String
    var short: String? = nil
    let icon: String
    var help: String? = nil
    var enabled = true
    let action: () -> Void
}

struct FloatingDock: View {
    @EnvironmentObject var m: AppModel
    let label: String
    let items: [DockItem]
    let size: Binding<Double>
    let range: ClosedRange<Double>
    let sizeHelp: String

    var body: some View {
        ViewThatFits(in: .horizontal) {
            row(.full)
            row(.short)
            row(.tight)
            row(.icons)
            row(.mini)
            row(.mini, slider: false)          // a narrow pane in Split View
            ScrollView(.horizontal, showsIndicators: false) { row(.mini, slider: false) }
        }
        .padding(.horizontal, 10)
        .frame(height: 46)
        .background(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
        .shadow(color: .black.opacity(m.p.dark ? 0.45 : 0.13), radius: 16, y: 6)
    }

    private enum Style { case full, short, tight, icons, mini }

    private func row(_ style: Style, slider: Bool = true) -> some View {
        let tight = style == .tight || style == .icons || style == .mini
        let mini = style == .mini
        return HStack(spacing: mini ? 2 : (tight ? 4 : 6)) {
            if tight {
                Text(label.components(separatedBy: " ").first ?? label)
                    .font(NFont.ui(11, .bold).monospacedDigit()).foregroundStyle(m.p.muted)
                    .padding(.horizontal, 7).frame(height: 22)
                    .background(Capsule().fill(m.p.inset))
                    .help(label.capitalized)
                    .padding(.trailing, 2)
            } else {
                Text(label.uppercased()).font(NFont.ui(10.5, .bold)).tracking(1.8).foregroundStyle(m.p.muted)
                    .lineLimit(1).fixedSize().padding(.trailing, 2)
            }
            ForEach(items) { it in
                DockButton(item: it, title: style == .full ? it.title : (style == .icons || mini ? "" : (it.short ?? it.title)),
                           tight: tight, mini: mini)
            }
            if slider {
                Rectangle().fill(m.p.border).frame(width: 1, height: 22).padding(.horizontal, tight ? 2 : 4)
                SizeSlider(value: size, range: range, width: mini ? 56 : (tight ? 72 : 96), pictures: !mini).help(sizeHelp)
            }
        }
        .fixedSize()
    }
}

/// One action in the dock: light grey, darker on hover, the name in the tooltip when only the icon shows.
struct DockButton: View {
    @EnvironmentObject var m: AppModel
    let item: DockItem
    let title: String
    let tight: Bool
    var mini = false
    @State private var hover = false

    var body: some View {
        Button(action: item.action) {
            HStack(spacing: tight ? 4 : 6) {
                Image(systemName: item.icon).font(.system(size: 11, weight: .semibold))
                if !title.isEmpty { Text(title).font(NFont.ui(tight ? 11.5 : 12, .semibold)).lineLimit(1) }
            }
            .foregroundStyle(m.p.text.opacity(item.enabled ? 1 : 0.35))
            .padding(.horizontal, title.isEmpty ? 0 : (tight ? 7 : 10))
            .frame(minWidth: title.isEmpty ? (mini ? 26 : 30) : nil)
            .frame(height: 30)
            .background(RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous)
                .fill(hover && item.enabled ? m.p.accentSoft : m.p.inset))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!item.enabled)
        .onHover { hover = $0 }
        .help(item.help ?? item.title)
        .fixedSize()
    }
}

/// Small picture — slider — big picture.
struct SizeSlider: View {
    @EnvironmentObject var m: AppModel
    let value: Binding<Double>
    let range: ClosedRange<Double>
    var width: CGFloat = 96
    var pictures = true

    var body: some View {
        HStack(spacing: 6) {
            if pictures { Image(systemName: "photo").font(.system(size: 9)).foregroundStyle(m.p.muted) }
            Slider(value: value, in: range).controlSize(.small).frame(width: width)
            if pictures { Image(systemName: "photo").font(.system(size: 14)).foregroundStyle(m.p.muted) }
        }
        .tint(m.p.accent)
    }
}

/// Browse: the selection's actions (or this folder's, when nothing is selected) + the size of the items.
struct BrowseDock: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        let sel = m.orderedSelection
        let list = m.viewMode == .list
        FloatingDock(label: sel.isEmpty ? "This folder" : "\(sel.count) selected",
                     items: sel.isEmpty ? folderItems : selectionItems(sel),
                     size: list ? $m.settings.listSize : $m.settings.iconSize,
                     range: list ? 20...72 : 64...256,
                     sizeHelp: list ? "Size of the rows" : "Size of the files and folders")
    }

    private var folderItems: [DockItem] {
        [
            DockItem(id: "new", title: "New Folder…", short: "New", icon: "folder.badge.plus", enabled: !m.isSearchActive) { m.dialog = .newFolder },
            DockItem(id: "paste", title: m.cutPending ? "Paste here (move \(m.cutItems.count))" : "Paste here", short: "Paste",
                     icon: "doc.on.clipboard", enabled: !m.isSearchActive) { m.pasteFiles() },
            DockItem(id: "finder", title: "Open in Finder", short: "Finder", icon: "macwindow") { m.revealInFinder([]) },
            DockItem(id: "path", title: "Copy Path", short: "Path", icon: "link") { m.copyPaths([]) },
        ]
    }

    private func selectionItems(_ sel: [URL]) -> [DockItem] {
        var out: [DockItem] = []
        if !sel.allSatisfy(Unzipper.canUnzip) {
            out.append(DockItem(id: "open", title: "Open", icon: "arrow.up.forward.app") { m.openSelection() })
        }
        out.append(DockItem(id: "ql", title: "Quick Look", short: "Look", icon: "eye") { m.quickLook() })
        if sel.allSatisfy(m.isFavorite) {
            out.append(DockItem(id: "fav", title: "Remove from Favorites", short: "Unfavorite", icon: "star.slash") { m.removeFavorites(sel) })
        } else {
            out.append(DockItem(id: "fav", title: "Add to Favorites", short: "Favorite", icon: "star") { m.addFavorites(sel) })
        }
        if sel.allSatisfy(m.isDirectory) {
            out.append(DockItem(id: "color", title: "Color…", icon: "paintpalette", help: "Give the selected folders a color") { m.dialog = .folderColor(sel) })
        }
        if PDFMaker.canCombine(sel) {
            out.append(DockItem(id: "pdf", title: "One PDF…", short: "PDF", icon: "doc.richtext",
                                help: "Combine the selected PDFs and photos into one PDF") { m.dialog = .combinePDF(sel) })
        }
        out.append(DockItem(id: "zip", title: "Zip", icon: "archivebox", help: "Compress the selection into one zip in this folder") { m.compress(sel) })
        if sel.contains(where: Unzipper.canUnzip) {
            out.append(DockItem(id: "unzip", title: "Unzip", icon: "archivebox.fill",
                                help: "Unzip into a folder with the same name, in the same place") { m.unzip(sel) })
        }
        if sel.count == 1 {
            out.append(DockItem(id: "rename", title: "Rename…", short: "Rename", icon: "pencil") { m.dialog = .rename(sel[0]) })
        } else {
            out.append(DockItem(id: "rename", title: "Rename in Series…", short: "Series", icon: "pencil",
                                help: "One name for all, numbered 1, 2, 3… in the order of the list") { m.dialog = .renameSeries(sel) })
        }
        out.append(DockItem(id: "cut", title: "Cut", icon: "scissors", help: "Cut (⌘X): Paste in another folder moves them there") { m.cutSelection() })
        out.append(DockItem(id: "copy", title: "Copy", icon: "doc.on.doc") { m.copySelectionToPasteboard() })
        if m.isSearchActive && sel.count == 1 {
            out.append(DockItem(id: "show", title: "Show in folder", short: "Folder", icon: "folder") { m.showInBrowse(sel[0]) })
        }
        out.append(DockItem(id: "reveal", title: "Reveal in Finder", short: "Reveal", icon: "macwindow") { m.revealInFinder(sel) })
        out.append(DockItem(id: "trash", title: "Move to Trash", short: "Trash", icon: "trash") { m.trash(sel) })
        return out
    }
}

/// Favorites: the same floating dock, with the size of the cards.
struct FavoritesDock: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        let sel = m.orderedSelection
        let list = m.settings.favoritesView != .icons
        FloatingDock(label: sel.isEmpty ? "Favorites" : "\(sel.count) selected",
                     items: sel.isEmpty ? emptyItems : selectionItems(sel),
                     size: list ? $m.settings.listSize : $m.settings.favCardSize,
                     range: list ? 20...72 : 160...360,
                     sizeHelp: list ? "Size of the rows" : "Size of the cards")
    }

    private var emptyItems: [DockItem] {
        [
            DockItem(id: "add", title: "Add folder…", short: "Add", icon: "plus") { m.chooseFoldersToFavorite() },
            DockItem(id: "browse", title: "Browse folders", short: "Browse", icon: "folder") { m.setWorkspace(.browse) },
        ]
    }

    private func selectionItems(_ sel: [URL]) -> [DockItem] {
        var out: [DockItem] = [
            DockItem(id: "open", title: "Open", icon: "arrow.up.forward.app") { m.openSelection() },
            DockItem(id: "browse", title: "Show in Browse", short: "Browse", icon: "folder") { m.showInBrowse(sel[0]) },
            DockItem(id: "ql", title: "Quick Look", short: "Look", icon: "eye") { m.quickLook() },
        ]
        if sel.count == 1 {
            out.append(DockItem(id: "left", title: "Move earlier", short: "Earlier", icon: "arrow.left") { m.moveFavorite(sel[0], by: -1) })
            out.append(DockItem(id: "right", title: "Move later", short: "Later", icon: "arrow.right") { m.moveFavorite(sel[0], by: 1) })
        }
        out.append(DockItem(id: "reveal", title: "Reveal in Finder", short: "Reveal", icon: "macwindow") { m.revealInFinder(sel) })
        out.append(DockItem(id: "remove", title: "Remove from Favorites", short: "Remove", icon: "star.slash") { m.removeFavorites(sel) })
        return out
    }
}
