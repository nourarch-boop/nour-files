import SwiftUI
import AppKit
import UniformTypeIdentifiers

// MARK: - Thumbnails

struct ThumbView: View {
    let url: URL
    let size: CGFloat
    var height: CGFloat? = nil       // a shorter box (icon view): the picture fits inside it
    var framed = false
    var loadScale: CGFloat = 1        // the preview loads more detail (up to 4×), for the hover magnifier
    @State private var image: NSImage?

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
            } else {
                Image(nsImage: ThumbCache.shared.icon(url)).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
                    .padding(size * 0.06)
            }
        }
        .frame(width: size, height: height ?? size)
        .onAppear { load() }
        .onChange(of: url) { _, _ in image = nil; load() }
        .onChange(of: size) { _, _ in load() }
    }

    private func load() {
        let base = max(size, height ?? size)
        let want = loadScale > 1 ? min(base * loadScale, max(base, 2048)) : base   // at most 2048 pt (4096 px)
        if let c = ThumbCache.shared.cached(url, size: want) { image = c; return }
        let u = url
        ThumbCache.shared.thumbnail(url, size: want) { img in
            if u == url, let img { image = img }
        }
    }
}

// MARK: - Browse panel

struct BrowsePanel: View {
    @EnvironmentObject var m: AppModel
    @State private var dropping = false

    var body: some View {
        VStack(spacing: 0) {
            if m.isSearchActive { SearchHeader() } else { FolderHeader() }
            KindChips()
            Hairline()
            ZStack {
                if m.loadError != nil && !m.isSearchActive {
                    AccessMessage()
                } else if m.flat.isEmpty {
                    EmptyMessage()
                } else if m.settings.browseView == .list {
                    FileListView()
                } else {
                    IconGridView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            Hairline()
            SelectionStrip()
        }
        .nourPanel()
        .overlay(
            RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous)
                .strokeBorder(m.p.accentBorder, lineWidth: dropping ? 2 : 0)
        )
        .onDrop(of: [UTType.fileURL], isTargeted: $dropping) { providers in
            guard !m.isSearchActive else { return false }
            DropKit.urls(providers) { m.dropFiles($0, into: m.currentFolder) }
            return true
        }
    }
}

struct FolderHeader: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(FileManager.default.displayName(atPath: m.currentFolder.path))
                .font(NFont.headline(24)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
            if m.isFavorite(m.currentFolder) {
                Image(systemName: "star.fill").font(.system(size: 12)).foregroundStyle(m.p.muted)
            }
            Spacer()
            if m.isLoading { ProgressView().controlSize(.small) }
            Text(Fmt.shortPath(m.currentFolder.deletingLastPathComponent()))
                .font(NFont.ui(11.5)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.head)
                .frame(maxWidth: 320, alignment: .trailing)
        }
        .padding(.horizontal, 18).padding(.top, 14).padding(.bottom, 4)
    }
}

struct SearchHeader: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 10) {
                SectionLabel(text: "Search", eyebrow: true)
                Text("“\(m.searchText.trimmingCharacters(in: .whitespaces))”")
                    .font(NFont.headline(22)).foregroundStyle(m.p.text).lineLimit(1)
                Spacer()
                if m.searching { ProgressView().controlSize(.small) }
                Text(m.searching ? "Searching…" : "\(m.flat.count) found")
                    .font(NFont.ui(12)).foregroundStyle(m.p.muted)
            }
            HStack(spacing: 6) {
                Text("Look in").font(NFont.ui(12)).foregroundStyle(m.p.muted)
                ForEach(SearchScope.allCases, id: \.self) { s in
                    Chip(title: s == .folder || s == .subfolders ? scopeTitle(s) : s.title, icon: s.icon, on: m.searchScope == s) {
                        m.setScope(s)
                    }
                }
                Spacer()
            }
        }
        .padding(.horizontal, 18).padding(.top, 14).padding(.bottom, 4)
    }

    private func scopeTitle(_ s: SearchScope) -> String {
        let name = m.currentFolder.lastPathComponent
        let short = name.count > 18 ? String(name.prefix(16)) + "…" : name
        return s == .folder ? "\(short) only" : "\(short) + subfolders"
    }
}

struct KindChips: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        let total = m.kindCounts.values.reduce(0, +)
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 6) {
                Chip(title: "All", count: total, on: m.kindFilter == nil) { m.kindFilter = nil }
                ForEach(KindCategory.allCases, id: \.self) { k in
                    if let n = m.kindCounts[k], n > 0 {
                        Chip(title: k.title, count: n, icon: k.icon, on: m.kindFilter == k) {
                            m.kindFilter = m.kindFilter == k ? nil : k
                        }
                    }
                }
            }
            .padding(.horizontal, 18).padding(.vertical, 10)
        }
    }
}

// MARK: - List

struct ListColumns {
    static let kind: CGFloat = 150
    static let date: CGFloat = 148
    static let size: CGFloat = 78
    }

struct FileListView: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        VStack(spacing: 0) {
            ListHeader()
            GeometryReader { geo in
                ScrollViewReader { proxy in
                    ScrollView {
                        SelectionArea(minHeight: geo.size.height, menu: .folder) {
                            LazyVStack(spacing: 0, pinnedViews: [.sectionHeaders]) {
                                ForEach(m.groups) { g in
                                    Section {
                                        ForEach(Array(g.items.enumerated()), id: \.element.id) { i, item in
                                            FileRow(item: item, zebra: i % 2 == 1).id(item.url)
                                        }
                                    } header: {
                                        if !g.title.isEmpty { GroupHeader(title: g.title, count: g.items.count) }
                                    }
                                }
                            }
                            .padding(.horizontal, 8).padding(.bottom, 10)
                        }
                    }
                    .onChange(of: m.scrollToken) { _, _ in if let t = m.scrollTarget { proxy.scrollTo(t, anchor: nil) } }
                }
            }
        }
    }
}

struct ListHeader: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 10) {
            head("Name", .name).padding(.leading, 34)
            Spacer(minLength: 8)
            head("Kind", .kind).frame(width: ListColumns.kind, alignment: .leading)
            head("Date modified", .modified).frame(width: ListColumns.date, alignment: .leading)
            head("Size", .size).frame(width: ListColumns.size, alignment: .trailing)
        }
        .padding(.horizontal, 18)
        .frame(height: 30)
        .background(m.p.surface)
        .overlay(alignment: .bottom) { Hairline() }
    }

    private func head(_ title: String, _ key: SortKey) -> some View {
        Button { m.setSort(key) } label: {
            HStack(spacing: 4) {
                Text(title).font(NFont.ui(11.5, .bold))
                if m.settings.sortKey == key {
                    Image(systemName: m.settings.ascending ? "chevron.up" : "chevron.down").font(.system(size: 8, weight: .heavy))
                }
            }
            .foregroundStyle(m.settings.sortKey == key ? m.p.text : m.p.muted)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

struct GroupHeader: View {
    @EnvironmentObject var m: AppModel
    let title: String
    let count: Int
    var body: some View {
        HStack(spacing: 8) {
            SectionLabel(text: title)
            Text("\(count)").font(NFont.ui(11, .semibold)).foregroundStyle(m.p.muted.opacity(0.8))
            Spacer()
        }
        .padding(.horizontal, 10).padding(.top, 12).padding(.bottom, 6)
        .background(m.p.surface)
    }
}

struct FileRow: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    let zebra: Bool
    @State private var hover = false

    var body: some View {
        let selected = m.selection.contains(item.url)
        HStack(spacing: 10) {
            ItemIcon(url: item.url, size: m.isSearchActive ? 28 : 24)
            VStack(alignment: .leading, spacing: 1) {
                HStack(spacing: 5) {
                    Text(item.name).font(NFont.ui(13, selected ? .medium : .regular)).foregroundStyle(m.p.text)
                        .lineLimit(1).truncationMode(.middle)
                    if m.isFavorite(item.url) {
                        Image(systemName: "star.fill").font(.system(size: 9)).foregroundStyle(m.p.muted)
                    }
                }
                if m.isSearchActive {
                    Text(item.parentPath).font(NFont.ui(11)).foregroundStyle(m.p.muted)
                        .lineLimit(1).truncationMode(.head)
                }
            }
            .layoutPriority(1)
            Spacer(minLength: 8)
            Text(item.kind).font(NFont.ui(12)).foregroundStyle(m.p.muted).lineLimit(1)
                .frame(width: ListColumns.kind, alignment: .leading)
            Text(Fmt.date(item.modified)).font(NFont.ui(12).monospacedDigit()).foregroundStyle(m.p.text.opacity(0.8))
                .frame(width: ListColumns.date, alignment: .leading)
            Text(item.isFolder ? "—" : Fmt.size(item.size)).font(NFont.ui(12).monospacedDigit()).foregroundStyle(m.p.muted)
                .frame(width: ListColumns.size, alignment: .trailing)
        }
        .padding(.horizontal, 10)
        .frame(height: m.isSearchActive ? 46 : 38)
        .background(
            RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous)
                .fill(selected ? m.p.accentSoft : (hover ? m.p.inset.opacity(0.7) : (zebra ? m.p.surfaceAlt : .clear)))
        )
        .overlay(
            RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous)
                .strokeBorder(selected ? m.p.selectedBorder : .clear, lineWidth: 1.5)
        )
        .opacity(m.isCut(item.url) ? 0.42 : 1)
        .contentShape(Rectangle())
        .onHover { hover = $0 }
        .onTapGesture { m.click(item.url) }
        .onDrag { m.beginDrag(item.url) }
        .folderDrop(item.isFolder ? item.url : nil)
        .reportFrame(item.url)
        .contextMenu { ItemMenu(url: item.url) }
    }
}

struct ItemMenu: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    var body: some View {
        let targets = m.selection.contains(url) ? m.orderedSelection : [url]
        if Unzipper.canUnzip(url) {
            Button("Unzip Here") { m.unzip(targets.contains(url) ? targets : [url]) }
        } else {
            Button("Open") { m.openItem(url) }
        }
        if !m.isDirectory(url) {
            Button("Open With…") { m.dialog = .openWith(targets.filter { !m.isDirectory($0) }) }
        }
        if m.isDirectory(url) {
            Button("Open in New Tab") { m.newTab(at: url) }
            Button("Color…") { m.dialog = .folderColor(targets.filter(m.isDirectory)) }
        }
        Button("Quick Look") { if !m.selection.contains(url) { m.selection = [url] }; m.quickLook() }
        if m.canSetWallpaper(url) {
            Button("Set as Desktop Wallpaper") { m.setWallpaper(url) }
        }
        if m.isSearchActive { Button("Show in Enclosing Folder") { m.showInBrowse(url) } }
        Divider()
        if targets.allSatisfy(m.isFavorite) {
            Button("Remove from Favorites") { m.removeFavorites(targets) }
        } else {
            Button("Add to Favorites") { m.addFavorites(targets) }
        }
        Divider()
        if targets.count > 1 {
            Button("Rename \(targets.count) Items in a Series…") { m.dialog = .renameSeries(targets) }
        } else {
            Button("Rename…") { m.dialog = .rename(url) }
        }
        Button("Cut") { if !m.selection.contains(url) { m.selection = [url] }; m.cutSelection() }
        Button("Copy") { if !m.selection.contains(url) { m.selection = [url] }; m.copySelectionToPasteboard() }
        if PDFMaker.canCombine(targets) {
            Button(targets.count == 1 ? "Make a PDF of This Photo…" : "Combine \(targets.count) Files into One PDF…") { m.dialog = .combinePDF(targets) }
        }
        Button(targets.count == 1 ? "Compress “\(url.lastPathComponent)” into a Zip" : "Compress \(targets.count) Items into a Zip") { m.compress(targets) }
        Divider()
        if m.isDirectory(url) {
            Button("Paste Into “\(url.lastPathComponent)”") { m.pasteFiles(into: url) }
            Button("Move Copied Items Into “\(url.lastPathComponent)”") { m.moveClipboardHere(into: url) }
        }
        Button("Copy Path") { m.copyPaths(targets) }
        Button("Reveal in Finder") { m.revealInFinder(targets) }
        Divider()
        Button("Move to Trash") { m.trash(targets) }
    }
}

// MARK: - Icons

struct IconGridView: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        GeometryReader { geo in
            let icon = CGFloat(m.settings.iconSize)
            let spacing: CGFloat = 10
            let avail = geo.size.width - 28
            let cols = max(1, Int((avail + spacing) / (icon + 30 + spacing)))
            let tile = floor((avail - spacing * CGFloat(cols - 1)) / CGFloat(cols))
            ScrollViewReader { proxy in
                ScrollView {
                    SelectionArea(minHeight: geo.size.height, menu: .folder) {
                        LazyVGrid(columns: Array(repeating: GridItem(.fixed(tile), spacing: spacing), count: cols),
                                  alignment: .leading, spacing: 12, pinnedViews: [.sectionHeaders]) {
                            ForEach(m.groups) { g in
                                Section {
                                    ForEach(g.items) { item in
                                        IconTile(item: item, icon: icon, tile: tile).id(item.url)
                                    }
                                } header: {
                                    if !g.title.isEmpty { GroupHeader(title: g.title, count: g.items.count) }
                                }
                            }
                        }
                        .padding(14)
                    }
                }
                .onChange(of: m.scrollToken) { _, _ in if let t = m.scrollTarget { proxy.scrollTo(t, anchor: nil) } }
            }
            .onAppear { m.gridColumns = cols }
            .onChange(of: cols) { _, c in m.gridColumns = c }
        }
    }
}

struct IconTile: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    let icon: CGFloat
    let tile: CGFloat
    @State private var hover = false

    var body: some View {
        let selected = m.selection.contains(item.url)
        VStack(spacing: 6) {
            // pictures use the tile's full width; the box is a little wider than tall, like most renders
            ItemIcon(url: item.url, size: tile - 16, height: icon * 0.82)
                .shadow(color: .black.opacity(item.category == .image || item.category == .pdf ? 0.12 : 0), radius: 3, y: 1)
            VStack(spacing: 2) {
                HStack(alignment: .top, spacing: 4) {
                    if m.isFavorite(item.url) { Image(systemName: "star.fill").font(.system(size: 8)).foregroundStyle(m.p.muted).padding(.top, 3) }
                    // allow line breaks after _ . - so long file names show in full on two lines
                    Text(item.name.replacingOccurrences(of: "_", with: "_\u{200B}").replacingOccurrences(of: ".", with: ".\u{200B}")
                            .replacingOccurrences(of: "-", with: "-\u{200B}"))
                        .font(NFont.ui(12, selected ? .semibold : .medium)).foregroundStyle(m.p.text)
                        .lineLimit(2).multilineTextAlignment(.center).truncationMode(.middle)
                }
                Text(item.isFolder ? Fmt.day(item.modified) : Fmt.size(item.size))
                    .font(NFont.ui(10.5).monospacedDigit()).foregroundStyle(m.p.muted).lineLimit(1)
            }
            .frame(height: 50, alignment: .top)
            .help(item.name)
        }
        .padding(.top, 8).padding(.horizontal, 6).padding(.bottom, 4)
        .frame(width: tile)
        .background(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous)
            .fill(selected ? m.p.accentSoft : (hover ? m.p.surfaceAlt : .clear)))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous)
            .strokeBorder(selected ? m.p.selectedBorder : .clear, lineWidth: 1.5))
        .opacity(m.isCut(item.url) ? 0.42 : 1)
        .contentShape(Rectangle())
        .onHover { hover = $0 }
        .onTapGesture { m.click(item.url) }
        .onDrag { m.beginDrag(item.url) }
        .folderDrop(item.isFolder ? item.url : nil, radius: 14)
        .reportFrame(item.url)
        .contextMenu { ItemMenu(url: item.url) }
    }
}

// MARK: - Bottom strip (fixed, never floating by the object)

struct SelectionStrip: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        let sel = m.orderedSelection
        FlowLayout(spacing: 6, lineSpacing: 6) {
            if sel.isEmpty {
                Text("THIS FOLDER").font(NFont.ui(10.5, .bold)).tracking(1.8).foregroundStyle(m.p.muted)
                    .frame(height: 28).padding(.trailing, 4)
                QuietButton(title: "New Folder…", icon: "folder.badge.plus", inset: true, compact: true, enabled: !m.isSearchActive) { m.dialog = .newFolder }
                QuietButton(title: m.cutPending ? "Paste here (move \(m.cutItems.count))" : "Paste here", icon: "doc.on.clipboard",
                            inset: true, compact: true, enabled: !m.isSearchActive) { m.pasteFiles() }
                QuietButton(title: "Open in Finder", icon: "macwindow", inset: true, compact: true) { m.revealInFinder([]) }
                QuietButton(title: "Copy Path", icon: "link", inset: true, compact: true) { m.copyPaths([]) }
            } else {
                Text(sel.count == 1 ? "1 SELECTED" : "\(sel.count) SELECTED").font(NFont.ui(10.5, .bold)).tracking(1.8)
                    .foregroundStyle(m.p.muted).frame(height: 28).padding(.trailing, 4)
                if !sel.allSatisfy(Unzipper.canUnzip) {
                    QuietButton(title: "Open", icon: "arrow.up.forward.app", inset: true, compact: true) { m.openSelection() }
                }
                QuietButton(title: "Quick Look", icon: "eye", inset: true, compact: true) { m.quickLook() }
                if sel.allSatisfy(m.isFavorite) {
                    QuietButton(title: "Remove from Favorites", icon: "star.slash", inset: true, compact: true) { m.removeFavorites(sel) }
                } else {
                    QuietButton(title: "Add to Favorites", icon: "star", inset: true, compact: true) { m.addFavorites(sel) }
                }
                if sel.allSatisfy(m.isDirectory) {
                    QuietButton(title: "Color…", icon: "paintpalette", inset: true, compact: true) { m.dialog = .folderColor(sel) }
                        .help("Give the selected folders a color")
                }
                if PDFMaker.canCombine(sel) {
                    QuietButton(title: "One PDF…", icon: "doc.richtext", inset: true, compact: true) { m.dialog = .combinePDF(sel) }
                        .help("Combine the selected PDFs and photos into one PDF")
                }
                QuietButton(title: "Zip", icon: "archivebox", inset: true, compact: true) { m.compress(sel) }
                    .help("Compress the selection into one zip in this folder")
                if sel.contains(where: Unzipper.canUnzip) {
                    QuietButton(title: "Unzip", icon: "archivebox", inset: true, compact: true) { m.unzip(sel) }
                        .help("Unzip into a folder with the same name, in the same place")
                }
                if sel.count == 1 {
                    QuietButton(title: "Rename…", icon: "pencil", inset: true, compact: true) { m.dialog = .rename(sel[0]) }
                } else {
                    QuietButton(title: "Rename in Series…", icon: "pencil", inset: true, compact: true) { m.dialog = .renameSeries(sel) }
                        .help("One name for all, numbered 1, 2, 3… in the order of the list")
                }
                QuietButton(title: "Cut", icon: "scissors", inset: true, compact: true) { m.cutSelection() }
                    .help("Cut (⌘X): Paste in another folder moves them there")
                QuietButton(title: "Copy", icon: "doc.on.doc", inset: true, compact: true) { m.copySelectionToPasteboard() }
                if m.isSearchActive && sel.count == 1 {
                    QuietButton(title: "Show in folder", icon: "folder", inset: true, compact: true) { m.showInBrowse(sel[0]) }
                }
                QuietButton(title: "Reveal in Finder", icon: "macwindow", inset: true, compact: true) { m.revealInFinder(sel) }
                QuietButton(title: "Move to Trash", icon: "trash", inset: true, compact: true) { m.trash(sel) }
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Empty and access messages

struct EmptyMessage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: m.isSearchActive ? "magnifyingglass" : "tray")
                .font(.system(size: 26, weight: .light)).foregroundStyle(m.p.muted)
                .frame(width: 64, height: 64).background(Circle().fill(m.p.inset))
            if m.isSearchActive {
                Text(m.searching ? "Searching…" : "Nothing found").font(NFont.headline(20)).foregroundStyle(m.p.text)
                if !m.searching && m.searchScope != .mac {
                    QuietButton(title: "Search the whole Mac", icon: "desktopcomputer") { m.setScope(.mac) }
                }
            } else if m.kindFilter != nil {
                Text("No \(m.kindFilter!.title.lowercased()) here").font(NFont.headline(20)).foregroundStyle(m.p.text)
                QuietButton(title: "Show everything", icon: nil) { m.kindFilter = nil }
            } else if m.isLoading {
                Text("Opening…").font(NFont.headline(20)).foregroundStyle(m.p.text)
            } else {
                Text("This folder is empty").font(NFont.headline(20)).foregroundStyle(m.p.text)
                Text("Drop files here, or right-click to paste files you copied.").font(NFont.ui(12)).foregroundStyle(m.p.muted)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(Rectangle())
        .contextMenu { BackgroundMenu(kind: .folder) }
    }
}

struct AccessMessage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(spacing: 12) {
            Image(systemName: "lock").font(.system(size: 24, weight: .light)).foregroundStyle(m.p.muted)
                .frame(width: 64, height: 64).background(Circle().fill(m.p.inset))
            Text("Nour Files can’t open this folder yet").font(NFont.headline(22)).foregroundStyle(m.p.text)
            Text(m.loadError == "permission"
                 ? "macOS keeps this folder private until you allow it. Choose Allow when macOS asks, or turn on Full Disk Access for Nour Files."
                 : (m.loadError ?? ""))
                .font(NFont.ui(12.5)).foregroundStyle(m.p.muted).multilineTextAlignment(.center).frame(maxWidth: 420)
            HStack(spacing: 8) {
                QuietButton(title: "Try again", icon: "arrow.clockwise") { m.load() }
                QuietButton(title: "Full Disk Access…", icon: "lock.open") { m.openPrivacySettings() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
