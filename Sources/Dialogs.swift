import SwiftUI
import AppKit
import UniformTypeIdentifiers

/// Every popup is a Nour dialog: solid surface, 20px corners, soft shadow, dragged by its header,
/// eyebrow in spaced capitals, Georgia headline, close button top-right,
/// quiet buttons bottom-left and the one card button bottom-right.
struct DialogHost: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        if let d = m.dialog {
            ZStack {
                Color.black.opacity(m.p.dark ? 0.35 : 0.14).ignoresSafeArea()
                    .contentShape(Rectangle())
                    .onTapGesture { }
                if case .properties(let u) = d { PropertiesCard(urls: u).id(u) } else { DialogCard(kind: d).id(dialogID(d)) }
            }
            .transition(.opacity)
        }
    }

    private func dialogID(_ d: DialogKind) -> String {
        switch d {
        case .openWith: return "openwith"
        case .folderColor: return "color"
        case .combinePDF: return "combine"
        case .newFolder: return "new"
        case .rename(let u): return "rename" + u.path
        case .renameSeries: return "series"
        case .properties: return "properties"
        case .welcome: return "welcome"
        case .about: return "about"
        }
    }
}

struct DialogCard: View {
    @EnvironmentObject var m: AppModel
    let kind: DialogKind
    @State private var text = ""
    @State private var colorHex = "#2563EB"
    @State private var owApps: [URL] = []
    @State private var owDefault: URL?
    @State private var owApp: URL?
    @State private var owAlways = false
    @State private var seriesStart = "1"
    @State private var seriesPad = false
    @State private var offset: CGSize = .zero
    @State private var dragStart: CGSize?
    @FocusState private var fieldFocused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header: eyebrow + close, drag to move
            HStack(alignment: .top) {
                SectionLabel(text: eyebrow, eyebrow: true)
                Spacer()
                Button { m.dialog = nil } label: {
                    Image(systemName: "xmark").font(.system(size: 11, weight: .bold)).foregroundStyle(m.p.text)
                        .frame(width: 32, height: 32)
                        .background(RoundedRectangle(cornerRadius: m.p.r(10)).fill(m.p.inset))
                }
                .buttonStyle(.plain)
            }
            .contentShape(Rectangle())
            .gesture(DragGesture()
                .onChanged { v in
                    if dragStart == nil { dragStart = offset }
                    offset = CGSize(width: (dragStart?.width ?? 0) + v.translation.width, height: (dragStart?.height ?? 0) + v.translation.height)
                }
                .onEnded { _ in dragStart = nil })

            Text(headline).font(NFont.headline(30)).foregroundStyle(m.p.text).padding(.top, 4)
                .fixedSize(horizontal: false, vertical: true)

            content.padding(.top, 14)

            HStack(spacing: 8) {
                ForEach(Array(quietButtons.enumerated()), id: \.offset) { _, b in
                    QuietButton(title: b.0, icon: nil, inset: true, action: b.1)
                }
                Spacer()
                CardButton(title: cardTitle, icon: cardIcon) { performMain() }
            }
            .padding(.top, 22)
        }
        .padding(26)
        .frame(width: width)
        .background(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
        .shadow(color: .black.opacity(m.p.dark ? 0.5 : 0.16), radius: 30, y: 14)
        .offset(offset)
        .onAppear {
            switch kind {
            case .openWith(let u):
                if let f = u.first {
                    let r = m.appsToOpen(f)
                    owApps = r.apps
                    owDefault = r.defaultApp
                    owApp = r.defaultApp ?? r.apps.first
                }
            case .folderColor(let u): colorHex = u.first.flatMap { m.folderColorHex($0) } ?? m.settings.recentColors.first ?? "#2563EB"
            case .combinePDF: text = "\(AppModel.todayStamp) Combined"
            case .newFolder: text = "New Folder"
            case .rename(let u): text = u.lastPathComponent
            case .renameSeries(let u): text = m.suggestedSeriesName(m.inListOrder(u))
            default: break
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { fieldFocused = true }
        }
    }

    private var width: CGFloat {
        switch kind {
        case .welcome: return 600
        case .folderColor: return 640
        case .openWith: return 540
        default: return 500
        }
    }

    private var eyebrow: String {
        switch kind {
        case .openWith: return "Nour Files  /  Open with"
        case .folderColor: return "Nour Files  /  Folder color"
        case .combinePDF: return "Nour Files  /  One PDF"
        case .newFolder: return "Nour Files  /  New folder"
        case .rename: return "Nour Files  /  Rename"
        case .renameSeries: return "Nour Files  /  Rename in a series"
        case .properties: return ""      // PropertiesCard
        case .welcome: return "Nour Files  /  Welcome"
        case .about: return "Nour Files  /  About"
        }
    }

    private var headline: String {
        switch kind {
        case .properties: return ""
        case .openWith(let u): return u.count == 1 ? "Open “\(u[0].lastPathComponent)” with…" : "Open \(u.count) files with…"
        case .folderColor(let u): return u.count == 1 ? "A color for “\(u[0].lastPathComponent)”." : "A color for \(u.count) folders."
        case .combinePDF(let u): return "One PDF from \(u.count) file\(u.count == 1 ? "" : "s")."
        case .newFolder: return "A new folder."
        case .rename: return "A better name."
        case .renameSeries(let u):
            let start = Int(seriesStart) ?? 1
            return "One name, numbered \(start) to \(start + u.count - 1)."
        case .welcome: return "All your folders, one calm place."
        case .about: return "Nour Files V1.0"
        }
    }

    @ViewBuilder private var content: some View {
        switch kind {
        case .properties: EmptyView()
        case .openWith(let urls):
            let ext = urls.first?.pathExtension.lowercased() ?? ""
            VStack(alignment: .leading, spacing: 10) {
                if owApps.isEmpty {
                    Text("No app on this Mac says it can open this kind of file. Use Choose another app… to pick one.")
                        .font(NFont.ui(12.5)).foregroundStyle(m.p.muted).fixedSize(horizontal: false, vertical: true)
                } else {
                    ScrollView {
                        VStack(spacing: 3) {
                            ForEach(owApps, id: \.self) { app in
                                AppChoiceRow(app: app, selected: owApp == app, isDefault: app == owDefault) {
                                    owApp = app
                                    if (NSApp.currentEvent?.clickCount ?? 1) >= 2 { performMain() }
                                }
                            }
                        }
                    }
                    .frame(height: min(CGFloat(owApps.count) * 43, 300))
                }
                if !ext.isEmpty, let app = owApp {
                    Toggle(isOn: $owAlways) {
                        Text("Always open .\(ext) files with \(AppModel.appName(app))").font(NFont.ui(13)).foregroundStyle(m.p.text)
                    }
                    .toggleStyle(.checkbox)
                    .padding(.top, 4)
                    Text(owAlways ? "From now on, here and in Finder." : "Only this time.")
                        .font(NFont.ui(11.5)).foregroundStyle(m.p.muted)
                }
            }
        case .folderColor(let urls):
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 14) {
                    FolderGlyph(hex: colorHex).frame(width: 74, height: 60)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(urls.count == 1 ? urls[0].lastPathComponent : "\(urls.count) folders")
                            .font(NFont.ui(14, .semibold)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                        Text("\(colorHex) · shown in Nour Files; nothing is written into the folder")
                            .font(NFont.ui(11.5)).foregroundStyle(m.p.muted).lineLimit(2)
                    }
                }
                .padding(12)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: m.p.r(14)).fill(m.p.inset))
                ColorStudio(hex: $colorHex)
            }
        case .combinePDF(let urls):
            let list = m.inListOrder(urls)
            VStack(alignment: .leading, spacing: 8) {
                Text("Pages follow this order (the order of the list). Each photo becomes a full page.")
                    .font(NFont.ui(12.5)).foregroundStyle(m.p.muted).fixedSize(horizontal: false, vertical: true)
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(Array(list.prefix(8).enumerated()), id: \.offset) { i, u in
                        HStack(spacing: 8) {
                            Text("\(i + 1)").font(NFont.ui(11, .bold).monospacedDigit()).foregroundStyle(m.p.muted).frame(width: 18, alignment: .trailing)
                            Text(u.lastPathComponent).font(NFont.ui(12.5)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                        }
                    }
                    if list.count > 8 {
                        Text("… and \(list.count - 8) more").font(NFont.ui(12)).foregroundStyle(m.p.muted).padding(.leading, 26)
                    }
                }
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: m.p.r(11)).fill(m.p.inset))
                SectionLabel(text: "File name").padding(.top, 6)
                field
                Text("Saved in “\(m.outputFolder(for: list).lastPathComponent)”.").font(NFont.ui(11.5)).foregroundStyle(m.p.muted)
            }
        case .newFolder:
            VStack(alignment: .leading, spacing: 8) {
                Text("It will be saved in “\(m.currentFolder.lastPathComponent)”.").font(NFont.ui(12.5)).foregroundStyle(m.p.muted)
                field
            }
        case .rename(let u):
            VStack(alignment: .leading, spacing: 8) {
                Text("Renaming “\(u.lastPathComponent)” in \(u.deletingLastPathComponent().lastPathComponent).")
                    .font(NFont.ui(12.5)).foregroundStyle(m.p.muted)
                field
                if m.isFavorite(u) {
                    Text("Favorites follow the new name.").font(NFont.ui(11.5)).foregroundStyle(m.p.muted)
                }
            }
        case .renameSeries(let urls):
            seriesContent(m.inListOrder(urls))
        case .welcome:
            VStack(alignment: .leading, spacing: 10) {
                bullet("star", "Favorites", "Star any folder and it stays one click away, listed as cards or a list.")
                bullet("eye", "Preview", "Select a file to see it large, with its size, dates, pixels or pages.")
                bullet("arrow.up.arrow.down", "Sort and search", "By kind, date and size; search a folder, your favorites or the whole Mac.")
                Hairline().padding(.vertical, 6)
                SectionLabel(text: "Access to your folders")
                Text("macOS keeps Desktop, Documents, Downloads and OneDrive private until you allow it. Press Allow my folders and choose Allow each time macOS asks. Nour Files only reads them, and saves only when you create, rename, paste or move to the Trash.")
                    .font(NFont.ui(12.5)).foregroundStyle(m.p.text.opacity(0.85))
                    .fixedSize(horizontal: false, vertical: true)
            }
        case .about:
            VStack(alignment: .leading, spacing: 6) {
                Pill(text: "By Richmind")
                Text("Folders, favorites and previews in the Nour Standard look.").font(NFont.ui(12.5)).foregroundStyle(m.p.muted)
                Text("Favorites and settings are kept in ~/Library/Application Support/Nour Files.").font(NFont.ui(12)).foregroundStyle(m.p.muted)
            }
        }
    }

    private var field: some View {
        TextField("", text: $text)
            .textFieldStyle(.plain)
            .font(NFont.ui(14))
            .foregroundStyle(m.p.text)
            .focused($fieldFocused)
            .onSubmit { performMain() }
            .padding(.horizontal, 12).frame(height: 40)
            .background(RoundedRectangle(cornerRadius: m.p.r(11), style: .continuous).fill(m.p.surface))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(11), style: .continuous)
                .strokeBorder(fieldFocused ? m.p.accentBorder : m.p.border, lineWidth: fieldFocused ? 1.5 : 1.2))
    }

    /// Rename in a series: name, start number, leading zeros, and a preview of old → new names.
    private func seriesContent(_ list: [URL]) -> some View {
        let start = Int(seriesStart) ?? 1
        let last = start + list.count - 1
        let plan = m.seriesPlan(list, base: text, start: start, pad: seriesPad)
        let clash = m.seriesClash(plan)
        let rows: [(String, String)?] = {
            let pairs = plan.map { Optional(($0.from.lastPathComponent, $0.to.lastPathComponent)) }
            return pairs.count <= 6 ? pairs : Array(pairs.prefix(4)) + [nil] + [pairs.last!]
        }()
        let digits = String(last).count
        let sample = (1...2).map { String(repeating: "0", count: max(0, digits - 1)) + String($0) }.joined(separator: ", ")
        return VStack(alignment: .leading, spacing: 8) {
            Text("\(list.count) items, numbered in the order of the list. Each keeps its own type (.jpg, .pdf…).")
                .font(NFont.ui(12.5)).foregroundStyle(m.p.muted).fixedSize(horizontal: false, vertical: true)
            SectionLabel(text: "Name").padding(.top, 4)
            field
            HStack(spacing: 16) {
                HStack(spacing: 8) {
                    Text("Start at").font(NFont.ui(13)).foregroundStyle(m.p.text)
                    TextField("", text: $seriesStart)
                        .textFieldStyle(.plain).font(NFont.ui(13.5).monospacedDigit()).foregroundStyle(m.p.text)
                        .multilineTextAlignment(.center)
                        .onSubmit { performMain() }
                        .frame(width: 56, height: 32)
                        .background(RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous).fill(m.p.surface))
                        .overlay(RoundedRectangle(cornerRadius: m.p.r(9), style: .continuous).strokeBorder(m.p.border, lineWidth: 1.2))
                }
                if last >= 10 {
                    Toggle(isOn: $seriesPad) {
                        Text("Leading zeros (\(sample) … \(last))").font(NFont.ui(13)).foregroundStyle(m.p.text)
                    }
                    .toggleStyle(.checkbox)
                }
                Spacer(minLength: 0)
            }
            .padding(.top, 2)
            SectionLabel(text: "Preview").padding(.top, 6)
            VStack(alignment: .leading, spacing: 4) {
                if plan.isEmpty {
                    Text("Type a name above.").font(NFont.ui(12.5)).foregroundStyle(m.p.muted)
                }
                ForEach(Array(rows.enumerated()), id: \.offset) { _, row in
                    if let row {
                        HStack(spacing: 8) {
                            Text(row.0).font(NFont.ui(12)).foregroundStyle(m.p.muted)
                                .lineLimit(1).truncationMode(.middle).frame(maxWidth: .infinity, alignment: .leading)
                            Image(systemName: "arrow.right").font(.system(size: 10, weight: .semibold)).foregroundStyle(m.p.muted)
                            Text(row.1).font(NFont.ui(12.5, .semibold)).foregroundStyle(m.p.text)
                                .lineLimit(1).truncationMode(.middle).frame(maxWidth: .infinity, alignment: .leading)
                        }
                    } else {
                        Text("…").font(NFont.ui(12)).foregroundStyle(m.p.muted).padding(.leading, 2)
                    }
                }
            }
            .padding(10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: m.p.r(11)).fill(m.p.inset))
            if let clash {
                Label("“\(clash)” is already used by another file here · choose another name or start number",
                      systemImage: "exclamationmark.triangle")
                    .font(NFont.ui(12)).foregroundStyle(m.p.text)
            } else {
                Text("Undo rename in the status line puts every old name back.").font(NFont.ui(11.5)).foregroundStyle(m.p.muted)
            }
        }
    }

    private func bullet(_ icon: String, _ title: String, _ text: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: icon).font(.system(size: 13, weight: .semibold)).foregroundStyle(m.p.text)
                .frame(width: 32, height: 32).background(Circle().fill(m.p.inset))
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(NFont.ui(13, .semibold)).foregroundStyle(m.p.text)
                Text(text).font(NFont.ui(12.5)).foregroundStyle(m.p.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var quietButtons: [(String, () -> Void)] {
        switch kind {
        case .openWith:
            return [("Cancel", { m.dialog = nil }), ("Choose another app…", { chooseApp() })]
        case .folderColor(let urls):
            return [("Cancel", { m.dialog = nil }),
                    ("No color", { m.setFolderColor(nil, for: urls); m.dialog = nil })]
        case .welcome:
            return [("Later", { m.settings.welcomeShown = true; m.dialog = nil }),
                    ("Full Disk Access…", { m.openPrivacySettings() })]
        case .about:
            return []
        default:
            return [("Cancel", { m.dialog = nil })]
        }
    }

    private var cardTitle: String {
        switch kind {
        case .properties: return ""
        case .openWith: return "Open"
        case .folderColor: return "Apply color"
        case .combinePDF: return "Create PDF"
        case .newFolder: return "Create folder"
        case .rename: return "Rename"
        case .renameSeries(let u): return "Rename \(u.count)"
        case .welcome: return "Allow my folders"
        case .about: return "Close"
        }
    }

    private var cardIcon: String {
        switch kind {
        case .properties: return ""
        case .openWith: return "arrow.up.forward.app"
        case .folderColor: return "paintpalette"
        case .combinePDF: return "doc.richtext"
        case .newFolder: return "plus"
        case .rename, .renameSeries: return "pencil"
        case .welcome: return "lock.open"
        case .about: return "checkmark"
        }
    }

    /// Any app on the Mac (macOS's own file picker, opened in /Applications).
    private func chooseApp() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        panel.allowedContentTypes = [.application]
        panel.directoryURL = URL(fileURLWithPath: "/Applications")
        panel.prompt = "Choose"
        panel.message = "Choose the app to open this file with"
        guard let w = m.window else { return }
        panel.beginSheetModal(for: w) { resp in
            guard resp == .OK, let app = panel.url else { return }
            if !owApps.contains(app) { owApps.insert(app, at: 0) }
            owApp = app
        }
    }

    private func performMain() {
        switch kind {
        case .properties: break
        case .openWith(let urls):
            guard let app = owApp else { return }
            m.dialog = nil
            m.openWith(urls, app: app, always: owAlways)
        case .folderColor(let urls):
            m.dialog = nil
            m.setFolderColor(colorHex, for: urls)
        case .combinePDF(let urls):
            m.dialog = nil
            m.combinePDF(urls, name: text)
        case .newFolder:
            m.dialog = nil
            m.createFolder(named: text)
        case .rename(let u):
            m.dialog = nil
            m.rename(u, to: text)
        case .renameSeries(let urls):
            let list = m.inListOrder(urls)
            let start = Int(seriesStart) ?? 1
            guard !m.seriesPlan(list, base: text, start: start, pad: seriesPad).isEmpty else { return }
            if m.seriesClash(m.seriesPlan(list, base: text, start: start, pad: seriesPad)) != nil { return }
            m.dialog = nil
            m.renameSeries(list, base: text, start: start, pad: seriesPad)
        case .welcome:
            m.requestAccess()
        case .about:
            m.dialog = nil
        }
    }
}

/// One app in the Open With list: icon, name, "Default" pill.
struct AppChoiceRow: View {
    @EnvironmentObject var m: AppModel
    let app: URL
    let selected: Bool
    let isDefault: Bool
    let pick: () -> Void
    @State private var hover = false
    var body: some View {
        HStack(spacing: 10) {
            Image(nsImage: NSWorkspace.shared.icon(forFile: app.path)).resizable().frame(width: 28, height: 28)
            Text(AppModel.appName(app)).font(NFont.ui(13, selected ? .semibold : .regular)).foregroundStyle(m.p.text).lineLimit(1)
            Spacer()
            if isDefault { Pill(text: "Default") }
        }
        .padding(.horizontal, 10).frame(height: 40)
        .background(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
            .fill(selected ? m.p.accentSoft : (hover ? m.p.surfaceAlt : .clear)))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(10), style: .continuous)
            .strokeBorder(selected ? m.p.selectedBorder : .clear, lineWidth: 1.5))
        .contentShape(Rectangle())
        .onTapGesture(perform: pick)
        .onHover { hover = $0 }
        .help(app.path)
    }
}
