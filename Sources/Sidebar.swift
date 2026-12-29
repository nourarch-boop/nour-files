import SwiftUI
import AppKit
import UniformTypeIdentifiers

struct SidebarPanel: View {
    @EnvironmentObject var m: AppModel
    @State private var dropping = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if m.secondPanel == .split { SidePicker() }
            ScrollViewReader { proxy in ScrollView {
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        SectionLabel(text: "Favorites")
                        Spacer()
                        Text("\(m.favorites.count)").font(NFont.ui(11, .semibold)).foregroundStyle(m.p.muted)
                    }
                    .padding(.horizontal, 8).padding(.bottom, 6)

                    if m.favorites.isEmpty {
                        Text("Press ★ Add to Favorites on any folder, or drop folders here.")
                            .font(NFont.ui(12)).foregroundStyle(m.p.muted)
                            .fixedSize(horizontal: false, vertical: true)
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(RoundedRectangle(cornerRadius: m.p.r(12)).strokeBorder(m.p.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
                    }
                    ForEach(m.favorites) { f in
                        SidebarRow(title: f.title, icon: FileManager.default.fileExists(atPath: f.path) ? (m.isDirectory(f.url) ? "folder" : "doc") : "exclamationmark.triangle",
                                   selected: m.workspace == .browse && !m.isSearchActive && m.currentFolder.path == f.path,
                                   faded: !FileManager.default.fileExists(atPath: f.path), tint: m.folderColor(f.url)) {
                            m.showInBrowse(f.url)
                        }
                        .onDrag { m.favoriteDrag(f) }
                        .favoriteDrop(f, isFolder: m.isDirectory(f.url), radius: 10)
                        .contextMenu {
                            Button("Open") { m.openItem(f.url) }
                            if m.isDirectory(f.url) {
                                Button("Open in New Tab") { m.newTab(at: f.url) }
                                Button("Open on the Right Side") { m.openOnRight(f.url) }
                                Button("Color…") { m.dialog = .folderColor([f.url]) }
                            }
                            Button("Reveal in Finder") { m.revealInFinder([f.url]) }
                            Divider()
                            Button("Move Up") { m.moveFavorite(f.url, by: -1) }
                            Button("Move Down") { m.moveFavorite(f.url, by: 1) }
                            Divider()
                            Button("Remove from Favorites") { m.removeFavorites([f.url]) }
                            PropertiesMenuItem(urls: [f.url])
                        }
                    }

                    SectionLabel(text: "Locations").padding(.horizontal, 8).padding(.top, 18).padding(.bottom, 6)
                    ForEach(Locations.places()) { place in
                        SidebarRow(title: place.title, icon: place.icon,
                                   selected: m.workspace == .browse && !m.isSearchActive && m.currentFolder.path == place.url.path,
                                   tint: m.folderColor(place.url)) {
                            m.go(to: place.url)
                        }
                        .folderDrop(place.url, radius: 10)
                        .contextMenu {
                            Button("Open in New Tab") { m.newTab(at: place.url) }
                            Button("Open on the Right Side") { m.openOnRight(place.url) }
                            Button("Color…") { m.dialog = .folderColor([place.url]) }
                            PropertiesMenuItem(urls: [place.url])
                        }
                    }
                    TrashRow()
                    if !m.drives.isEmpty {
                        SectionLabel(text: "Drives").padding(.horizontal, 8).padding(.top, 18).padding(.bottom, 6)
                        ForEach(m.drives) { v in
                            SidebarRow(title: v.title, icon: v.icon, selected: m.workspace == .browse && m.currentFolder.path == v.url.path) {
                                m.go(to: v.url)
                            }
                            .folderDrop(v.url, radius: 10)
                            .contextMenu {
                                Button("Open in New Tab") { m.newTab(at: v.url) }
                                Button("Open on the Right Side") { m.openOnRight(v.url) }
                                if AppModel.canEject(v.url) {
                                    Divider()
                                    Button("Eject “\(v.title)”") { m.eject(v) }
                                }
                                PropertiesMenuItem(urls: [v.url])
                            }
                            .id("drive:" + v.id)
                        }
                    }
                }
                .padding(12)
            }
            .onChange(of: m.newDrive) { _, id in      // a drive was just connected: bring it into view
                guard let id else { return }
                DispatchQueue.main.async { withAnimation(.easeOut(duration: 0.25)) { proxy.scrollTo("drive:" + id, anchor: .bottom) } }
                m.newDrive = nil
            } }
            DiskStorageBar()
            Hairline()
            VStack(spacing: 6) {
                QuietButton(title: "Add folder…", icon: "plus", inset: true) { m.chooseFoldersToFavorite() }
                    .frame(maxWidth: .infinity)
                Text("Saved on this Mac").font(NFont.ui(11)).foregroundStyle(m.p.muted)
            }
            .padding(12)
        }
        .nourPanel()
        .overlay(
            RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous)
                .strokeBorder(m.p.accentBorder, lineWidth: dropping ? 2 : 0)
        )
        .onDrop(of: [UTType.fileURL], isTargeted: $dropping) { providers in
            DropKit.urls(providers) { urls in
                m.dragging = []
                if !urls.isEmpty { m.addFavorites(urls) }
            }
            return true
        }
    }
}

struct SidebarRow: View {
    @EnvironmentObject var m: AppModel
    let title: String
    let icon: String
    let selected: Bool
    var faded = false
    var tint: Color? = nil
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 9) {
                if let tint {
                    Image(systemName: icon + ".fill").font(.system(size: 13, weight: .regular)).foregroundStyle(tint).frame(width: 18)
                } else {
                    Image(systemName: icon).font(.system(size: 13, weight: .regular)).foregroundStyle(m.p.muted).frame(width: 18)
                }
                Text(title).font(NFont.ui(13, selected ? .semibold : .regular)).foregroundStyle(m.p.text.opacity(faded ? 0.45 : 1))
                    .lineLimit(1).truncationMode(.middle)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 8).frame(height: 30)
            .background(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
                .fill(selected ? m.p.accentSoft : (hover ? m.p.surfaceAlt : .clear)))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
                .strokeBorder(selected ? m.p.accentBorder.opacity(0.6) : .clear, lineWidth: 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .help(title)
    }
}
