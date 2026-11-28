import SwiftUI
import AppKit
import UniformTypeIdentifiers

struct FavoritesPanel: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .bottom) {
                VStack(alignment: .leading, spacing: 6) {
                    SectionLabel(text: "Nour Files  /  Favorites", eyebrow: true)
                    Text("Your favorite places").font(NFont.headline(30)).foregroundStyle(m.p.text)
                }
                Spacer()
            }
            .padding(.horizontal, 22).padding(.top, 20).padding(.bottom, 6)

            HStack(spacing: 6) {
                let folders = m.favorites.filter { m.isDirectory($0.url) }.count
                Chip(title: "All", count: m.favorites.count, on: m.favFilter == 0) { m.favFilter = 0 }
                Chip(title: "Folders", count: folders, icon: "folder", on: m.favFilter == 1) { m.favFilter = 1 }
                Chip(title: "Files", count: m.favorites.count - folders, icon: "doc", on: m.favFilter == 2) { m.favFilter = 2 }
                Spacer()
            }
            .padding(.horizontal, 22).padding(.vertical, 10)
            Hairline()

            ZStack {
                if m.favorites.isEmpty {
                    EmptyFavorites()
                } else if m.settings.favoritesView == .icons {
                    FavoritesGrid()
                } else {
                    FavoritesList()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            Hairline()
            FavoritesStrip()
        }
        .nourPanel()
    }
}

struct EmptyFavorites: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(spacing: 12) {
            Image(systemName: "star").font(.system(size: 28, weight: .light)).foregroundStyle(m.p.muted)
                .frame(width: 76, height: 76).background(Circle().fill(m.p.inset))
            Text("No favorites yet").font(NFont.headline(24)).foregroundStyle(m.p.text)
            Text("Open any folder in Browse and press ★ Add to Favorites (⌘D).\nYou can also drop folders on the Favorites list on the left.")
                .font(NFont.ui(12.5)).foregroundStyle(m.p.muted).multilineTextAlignment(.center)
            HStack(spacing: 8) {
                QuietButton(title: "Browse folders", icon: "folder") { m.setWorkspace(.browse) }
                QuietButton(title: "Add folder…", icon: "plus") { m.chooseFoldersToFavorite() }
            }
            .padding(.top, 4)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - Icons

struct FavoritesGrid: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        GeometryReader { geo in
            let spacing: CGFloat = 14
            let avail = geo.size.width - 36
            let cols = max(1, Int((avail + spacing) / (214 + spacing)))
            let tile = floor((avail - spacing * CGFloat(cols - 1)) / CGFloat(cols))
            ScrollViewReader { proxy in
                ScrollView {
                    SelectionArea(minHeight: geo.size.height, menu: .favorites) {
                        LazyVGrid(columns: Array(repeating: GridItem(.fixed(tile), spacing: spacing), count: cols),
                                  alignment: .leading, spacing: spacing) {
                            ForEach(m.favEntries) { e in
                                FavoriteTile(entry: e, width: tile).id(e.url)
                            }
                        }
                        .padding(18)
                    }
                }
                .onChange(of: m.scrollToken) { _, _ in if let t = m.scrollTarget { proxy.scrollTo(t, anchor: nil) } }
            }
            .onAppear { m.gridColumns = cols }
            .onChange(of: cols) { _, c in m.gridColumns = c }
        }
    }
}

struct FavoriteTile: View {
    @EnvironmentObject var m: AppModel
    let entry: FavEntry
    let width: CGFloat
    @State private var hover = false

    var body: some View {
        let selected = m.selection.contains(entry.url)
        let info = m.folderInfo[entry.url.path]
        VStack(alignment: .leading, spacing: 10) {
            ZStack {
                RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous).fill(m.p.canvas)
                if let item = entry.item, item.isFolder {
                    FolderMosaic(url: entry.url, previews: info?.previews ?? [], height: 128)
                } else if entry.exists {
                    ThumbView(url: entry.url, size: 112).shadow(color: .black.opacity(0.12), radius: 3, y: 1)
                } else {
                    Image(systemName: "questionmark.folder").font(.system(size: 34, weight: .light)).foregroundStyle(m.p.muted)
                }
            }
            .frame(height: 128)
            .clipShape(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous))

            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 5) {
                    Image(systemName: "star.fill").font(.system(size: 9)).foregroundStyle(m.folderColor(entry.url) ?? m.p.muted)
                    Text(entry.fav.title).font(NFont.ui(13, .semibold)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                }
                Text(Fmt.shortPath(entry.url.deletingLastPathComponent()))
                    .font(NFont.ui(11)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.head)
                Text(detail(info)).font(NFont.ui(11).monospacedDigit()).foregroundStyle(m.p.muted).lineLimit(1)
            }
            .padding(.horizontal, 2)
        }
        .padding(10)
        .frame(width: width)
        .background(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous)
            .fill(selected ? m.p.accentSoft : (hover ? m.p.surfaceAlt : m.p.surface)))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(16), style: .continuous)
            .strokeBorder(selected ? m.p.selectedBorder : (hover ? m.p.borderStrong : m.p.border), lineWidth: selected ? 1.5 : 1))
        .opacity(entry.exists ? 1 : 0.6)
        .contentShape(Rectangle())
        .onHover { hover = $0 }
        .onTapGesture { m.click(entry.url) }
        .onDrag { m.favoriteDrag(entry.fav) }
        .favoriteDrop(entry.fav, isFolder: entry.item?.isFolder == true, radius: 16)
        .reportFrame(entry.url)
        .contextMenu { FavoriteMenu(url: entry.url) }
        .onAppear { if entry.item?.isFolder == true { m.requestInfo(entry.url) } }
    }

    private func detail(_ info: FolderInfo?) -> String {
        guard let item = entry.item else { return "Not found · moved or deleted" }
        if !item.isFolder { return "\(item.kind) · \(Fmt.size(item.size))" }
        guard let info else { return "…" }
        let n = info.count == 1 ? "1 item" : "\(info.count) items"
        return "\(n) · \(Fmt.day(item.modified))"
    }
}

/// Up to four recent pictures from inside a folder, or the folder icon.
struct FolderMosaic: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    let previews: [URL]
    let height: CGFloat?

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width, h = geo.size.height
            if previews.isEmpty {
                Group {
                    if let hex = m.folderColorHex(url) { FolderGlyph(hex: hex) }
                    else { Image(nsImage: ThumbCache.shared.icon(url)).resizable().aspectRatio(contentMode: .fit) }
                }
                .frame(width: h * 0.62, height: h * 0.62)
                .frame(width: w, height: h)
            } else if previews.count < 4 {
                MosaicCell(url: previews[0], size: max(w, h)).frame(width: w, height: h).clipped()
            } else {
                let gap: CGFloat = 2
                VStack(spacing: gap) {
                    HStack(spacing: gap) {
                        MosaicCell(url: previews[0], size: w / 2).frame(width: (w - gap) / 2, height: (h - gap) / 2).clipped()
                        MosaicCell(url: previews[1], size: w / 2).frame(width: (w - gap) / 2, height: (h - gap) / 2).clipped()
                    }
                    HStack(spacing: gap) {
                        MosaicCell(url: previews[2], size: w / 2).frame(width: (w - gap) / 2, height: (h - gap) / 2).clipped()
                        MosaicCell(url: previews[3], size: w / 2).frame(width: (w - gap) / 2, height: (h - gap) / 2).clipped()
                    }
                }
            }
        }
        .frame(height: height)
    }
}

struct MosaicCell: View {
    let url: URL
    let size: CGFloat
    @State private var image: NSImage?
    var body: some View {
        ZStack {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).aspectRatio(contentMode: .fill)
            } else {
                Color.clear
            }
        }
        .onAppear {
            if let c = ThumbCache.shared.cached(url, size: size) { image = c; return }
            ThumbCache.shared.thumbnail(url, size: size) { img in if let img { image = img } }
        }
    }
}

struct FavoriteMenu: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    var body: some View {
        let targets = m.selection.contains(url) ? m.orderedSelection : [url]
        Button("Open") { m.openItem(url) }
        if !m.isDirectory(url) { Button("Open With…") { m.dialog = .openWith([url]) } }
        if m.isDirectory(url) {
            Button("Open in New Tab") { m.newTab(at: url) }
            Button("Color…") { m.dialog = .folderColor(targets.filter(m.isDirectory)) }
        }
        Button("Show in Browse") { m.showInBrowse(url) }
        Button("Quick Look") { if !m.selection.contains(url) { m.selection = [url] }; m.quickLook() }
        if m.canSetWallpaper(url) { Button("Set as Desktop Wallpaper") { m.setWallpaper(url) } }
        Divider()
        Button("Move Earlier") { m.moveFavorite(url, by: -1) }
        Button("Move Later") { m.moveFavorite(url, by: 1) }
        Divider()
        Button("Copy Path") { m.copyPaths(targets) }
        Button("Reveal in Finder") { m.revealInFinder(targets) }
        Divider()
        Button("Remove from Favorites") { m.removeFavorites(targets) }
    }
}

// MARK: - List

struct FavoritesList: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                Text("Name").padding(.leading, 40)
                Spacer()
                Text("Where").frame(width: 240, alignment: .leading)
                Text("Items").frame(width: 70, alignment: .trailing)
                Text("Modified").frame(width: 100, alignment: .leading).padding(.leading, 12)
                Text("Added").frame(width: 100, alignment: .leading)
            }
            .font(NFont.ui(11.5, .bold)).foregroundStyle(m.p.muted)
            .padding(.horizontal, 18).frame(height: 30)
            .overlay(alignment: .bottom) { Hairline() }
            GeometryReader { geo in
                ScrollViewReader { proxy in
                    ScrollView {
                        SelectionArea(minHeight: geo.size.height, menu: .favorites) {
                            LazyVStack(spacing: 0) {
                                ForEach(Array(m.favEntries.enumerated()), id: \.element.id) { i, e in
                                    FavoriteRow(entry: e, zebra: i % 2 == 1).id(e.url)
                                }
                            }
                            .padding(.horizontal, 8).padding(.vertical, 6)
                        }
                    }
                    .onChange(of: m.scrollToken) { _, _ in if let t = m.scrollTarget { proxy.scrollTo(t, anchor: nil) } }
                }
            }
        }
    }
}

struct FavoriteRow: View {
    @EnvironmentObject var m: AppModel
    let entry: FavEntry
    let zebra: Bool
    @State private var hover = false

    var body: some View {
        let selected = m.selection.contains(entry.url)
        let info = m.folderInfo[entry.url.path]
        HStack(spacing: 10) {
            ItemIcon(url: entry.url, size: 28)
            Text(entry.fav.title).font(NFont.ui(13, .medium)).foregroundStyle(m.p.text.opacity(entry.exists ? 1 : 0.5))
                .lineLimit(1).truncationMode(.middle)
            Spacer(minLength: 8)
            Text(Fmt.shortPath(entry.url.deletingLastPathComponent())).font(NFont.ui(12)).foregroundStyle(m.p.muted)
                .lineLimit(1).truncationMode(.head).frame(width: 240, alignment: .leading)
            Text(entry.item?.isFolder == true ? (info.map { "\($0.count)" } ?? "…") : Fmt.size(entry.item?.size))
                .font(NFont.ui(12).monospacedDigit()).foregroundStyle(m.p.muted).frame(width: 70, alignment: .trailing)
            Text(Fmt.day(entry.item?.modified)).font(NFont.ui(12).monospacedDigit()).foregroundStyle(m.p.text.opacity(0.8))
                .frame(width: 100, alignment: .leading).padding(.leading, 12)
            Text(Fmt.day(entry.fav.added)).font(NFont.ui(12).monospacedDigit()).foregroundStyle(m.p.muted)
                .frame(width: 100, alignment: .leading)
        }
        .padding(.horizontal, 10).frame(height: 44)
        .background(RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous)
            .fill(selected ? m.p.accentSoft : (hover ? m.p.inset.opacity(0.7) : (zebra ? m.p.surfaceAlt : .clear))))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous)
            .strokeBorder(selected ? m.p.selectedBorder : .clear, lineWidth: 1.5))
        .contentShape(Rectangle())
        .onHover { hover = $0 }
        .onTapGesture { m.click(entry.url) }
        .onDrag { m.favoriteDrag(entry.fav) }
        .favoriteDrop(entry.fav, isFolder: entry.item?.isFolder == true, radius: 9)
        .reportFrame(entry.url)
        .contextMenu { FavoriteMenu(url: entry.url) }
        .onAppear { if entry.item?.isFolder == true { m.requestInfo(entry.url) } }
    }
}

struct FavoritesStrip: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        let sel = m.orderedSelection
        FlowLayout(spacing: 6, lineSpacing: 6) {
            if sel.isEmpty {
                Text("FAVORITES").font(NFont.ui(10.5, .bold)).tracking(1.8).foregroundStyle(m.p.muted)
                    .frame(height: 28).padding(.trailing, 4)
                QuietButton(title: "Add folder…", icon: "plus", inset: true, compact: true) { m.chooseFoldersToFavorite() }
                QuietButton(title: "Browse folders", icon: "folder", inset: true, compact: true) { m.setWorkspace(.browse) }
                Text("Double-click to open · drag to reorder").font(NFont.ui(11.5)).foregroundStyle(m.p.muted).frame(height: 28).padding(.leading, 6)
            } else {
                Text(sel.count == 1 ? "1 SELECTED" : "\(sel.count) SELECTED").font(NFont.ui(10.5, .bold)).tracking(1.8)
                    .foregroundStyle(m.p.muted).frame(height: 28).padding(.trailing, 4)
                QuietButton(title: "Open", icon: "arrow.up.forward.app", inset: true, compact: true) { m.openSelection() }
                QuietButton(title: "Show in Browse", icon: "folder", inset: true, compact: true) { m.showInBrowse(sel[0]) }
                QuietButton(title: "Quick Look", icon: "eye", inset: true, compact: true) { m.quickLook() }
                if sel.count == 1 {
                    QuietButton(title: "", icon: "arrow.left", inset: true, compact: true) { m.moveFavorite(sel[0], by: -1) }.help("Move earlier")
                    QuietButton(title: "", icon: "arrow.right", inset: true, compact: true) { m.moveFavorite(sel[0], by: 1) }.help("Move later")
                }
                QuietButton(title: "Reveal in Finder", icon: "macwindow", inset: true, compact: true) { m.revealInFinder(sel) }
                QuietButton(title: "Remove from Favorites", icon: "star.slash", inset: true, compact: true) { m.removeFavorites(sel) }
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Reordering favorites by dragging

/// On a favorite (card, list row or sidebar row): a dragged favorite reorders the list live;
/// real files dropped on a favorite folder are moved into it (⌥ copies).
struct FavoriteDropTarget: ViewModifier {
    @EnvironmentObject var m: AppModel
    let fav: Favorite
    let isFolder: Bool
    var radius: CGFloat = 12
    @State private var fileHover = false

    func body(content: Content) -> some View {
        content
            .overlay(
                RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous)
                    .fill(m.p.accentSoft.opacity(fileHover ? 0.55 : 0))
                    .overlay(RoundedRectangle(cornerRadius: m.p.r(radius), style: .continuous)
                        .strokeBorder(m.p.accentBorder, lineWidth: fileHover ? 2 : 0))
                    .allowsHitTesting(false)
            )
            .onDrop(of: [favoriteDragType, UTType.fileURL],
                    delegate: FavoriteDropDelegate(m: m, fav: fav, isFolder: isFolder, fileHover: $fileHover))
    }
}

struct FavoriteDropDelegate: DropDelegate {
    let m: AppModel
    let fav: Favorite
    let isFolder: Bool
    @Binding var fileHover: Bool

    private func isReorder(_ info: DropInfo) -> Bool { info.hasItemsConforming(to: [favoriteDragType]) }

    func validateDrop(info: DropInfo) -> Bool {
        isReorder(info) || (isFolder && info.hasItemsConforming(to: [UTType.fileURL]))
    }

    func dropEntered(info: DropInfo) {
        if isReorder(info) {
            if let id = m.draggingFavorite, id != fav.id {
                withAnimation(.easeInOut(duration: 0.18)) { m.reorderFavorite(id, onto: fav.id) }
            }
        } else if isFolder {
            fileHover = true
            m.status = "Release to move into “\(fav.title)” · hold ⌥ Option to copy"
        }
    }

    func dropExited(info: DropInfo) { fileHover = false }

    func dropUpdated(info: DropInfo) -> DropProposal? {
        DropProposal(operation: isReorder(info) ? .move : (NSEvent.modifierFlags.contains(.option) ? .copy : .move))
    }

    func performDrop(info: DropInfo) -> Bool {
        fileHover = false
        if isReorder(info) { m.finishFavoriteDrag(); return true }
        guard isFolder else { return false }
        DropKit.urls(info.itemProviders(for: [UTType.fileURL])) { m.dropFiles($0, into: fav.url) }
        return true
    }
}

extension View {
    func favoriteDrop(_ fav: Favorite, isFolder: Bool, radius: CGFloat = 12) -> some View {
        modifier(FavoriteDropTarget(fav: fav, isFolder: isFolder, radius: radius))
    }
}
