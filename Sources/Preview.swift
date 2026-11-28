import SwiftUI
import AppKit
import Quartz
import AVFoundation
import ImageIO
import PDFKit

struct InfoRow: Identifiable {
    let id = UUID()
    let label: String
    let value: String
}

// MARK: - Panel

struct PreviewPanel: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        Group {
            if let item = m.previewItem {
                SinglePreview(item: item).id(item.url)
            } else if m.selection.count > 1 {
                MultiPreview(urls: m.orderedSelection)
            } else if m.workspace == .favorites {
                Placeholder(title: "Select a favorite", text: "Its preview and details appear here.\nDouble-click to open it.")
            } else if m.isSearchActive {
                Placeholder(title: "Select a result", text: "Its preview and details appear here.")
            } else if let folder = FileItem(url: m.currentFolder) {
                SinglePreview(item: folder, isCurrentFolder: true).id("current-" + folder.url.path)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .nourPanel()
    }
}

struct Placeholder: View {
    @EnvironmentObject var m: AppModel
    let title: String
    let text: String
    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: "eye").font(.system(size: 22, weight: .light)).foregroundStyle(m.p.muted)
                .frame(width: 60, height: 60).background(Circle().fill(m.p.inset))
            Text(title).font(NFont.headline(20)).foregroundStyle(m.p.text)
            Text(text).font(NFont.ui(12)).foregroundStyle(m.p.muted).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct SinglePreview: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    var isCurrentFolder = false
    @State private var rows: [InfoRow] = []
    @State private var folderSize: String?
    @State private var sizer: SearchEngine.CancelFlag?
    @State private var aspect: CGFloat?          // width ÷ height of a picture

    private var isPDF: Bool { item.category == .pdf }
    private var expanded: Bool { m.previewExpanded && !isCurrentFolder }

    var body: some View {
        GeometryReader { geo in
            if expanded {
                HStack(alignment: .top, spacing: 18) {
                    VStack(spacing: 10) {
                        canvas(width: geo.size.width - 32 - 340 - 18, height: nil)
                        if isPDF { PDFPageBar() }
                    }
                    ScrollView { details }.frame(width: 340)
                }
                .padding(16)
            } else {
                let w = geo.size.width - 32
                ScrollView {
                    VStack(alignment: .leading, spacing: 0) {
                        canvas(width: w, height: canvasHeight(w, geo.size.height))
                        if isPDF { PDFPageBar().padding(.top, 8) }
                        details
                    }
                    .padding(16)
                }
            }
        }
        .onAppear(perform: loadInfo)
        .onDisappear { sizer?.on = true }
    }

    /// Sized first, then clipped, so nothing spills outside the rounded box.
    private func canvas(width: CGFloat, height: CGFloat?) -> some View {
        PreviewCanvas(item: item, width: width)
            .frame(width: height == nil ? nil : width, height: height)
            .frame(maxWidth: height == nil ? .infinity : nil, maxHeight: height == nil ? .infinity : nil)
            .clipShape(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
            .onTapGesture(count: 2) { if !isCurrentFolder && !isPDF { m.quickLook() } }
            .contextMenu { PreviewMenu(item: item, isCurrentFolder: isCurrentFolder) }
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 0) {
            SectionLabel(text: isCurrentFolder ? "This folder" : item.kind, eyebrow: true).padding(.top, 16)
            Text(item.name).font(NFont.headline(22)).foregroundStyle(m.p.text)
                .lineLimit(3).textSelection(.enabled).padding(.top, 6)
                .fixedSize(horizontal: false, vertical: true)

            FlowLayout(spacing: 6, lineSpacing: 6) {
                if !isCurrentFolder && Unzipper.canUnzip(item.url) {
                    CardButton(title: "Unzip here", icon: "archivebox") { m.unzip([item.url]) }
                        .help("Unzip into the folder “\(Unzipper.baseName(item.url))” in the same place")
                } else if !isCurrentFolder {
                    QuietButton(title: "Open", icon: "arrow.up.forward.app", inset: true, compact: true) { m.openItem(item.url) }
                    if !item.isFolder {
                        QuietButton(title: "Open With…", icon: "square.grid.2x2", inset: true, compact: true) { m.dialog = .openWith([item.url]) }
                            .help("Choose the app, and make it the one for this kind of file")
                    }
                    if !isPDF {   // PDFs have Enlarge in their page bar
                        QuietButton(title: m.previewExpanded ? "Smaller" : "Enlarge",
                                    icon: m.previewExpanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                                    inset: true, compact: true) { m.toggleExpanded() }
                            .help(m.previewExpanded ? "Back to the list (Esc)" : "Make the preview fill the window")
                    }
                    QuietButton(title: "Quick Look", icon: "eye", inset: true, compact: true) {
                        if !m.selection.contains(item.url) { m.selection = [item.url] }
                        m.quickLook()
                    }
                }
                if m.isFavorite(item.url) {
                    QuietButton(title: "In Favorites", icon: "star.fill", on: true, compact: true) { m.removeFavorites([item.url]) }
                        .help("Click to remove from Favorites")
                } else {
                    QuietButton(title: "Add to Favorites", icon: "star", inset: true, compact: true) { m.addFavorites([item.url]) }
                }
                QuietButton(title: "Reveal", icon: "macwindow", inset: true, compact: true) { m.revealInFinder([item.url]) }
            }
            .padding(.top, 12)

            SectionLabel(text: "Information").padding(.top, 20).padding(.bottom, 6)
            VStack(spacing: 0) {
                ForEach(Array(allRows.enumerated()), id: \.element.id) { i, r in
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Text(r.label).font(NFont.ui(12)).foregroundStyle(m.p.muted).frame(width: 92, alignment: .leading)
                        Text(r.value).font(NFont.ui(12.5)).foregroundStyle(m.p.text).textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .padding(.vertical, 7)
                    .overlay(alignment: .bottom) { if i < allRows.count - 1 { Hairline().opacity(0.7) } }
                }
            }
        }
    }

    private var allRows: [InfoRow] {
        var r = rows
        if item.isFolder, let i = r.firstIndex(where: { $0.label == "Items" }) {
            r.insert(InfoRow(label: "Size", value: folderSize ?? "Calculating…"), at: i + 1)
        }
        return r
    }

    private func canvasHeight(_ w: CGFloat, _ panelH: CGFloat) -> CGFloat {
        switch item.category {
        case .pdf: return min(max(w * 1.3, 300), panelH * 0.7)
        case .document: return min(max(w * 1.15, 260), panelH * 0.62)
        case .folder: return min(w * 0.72, panelH * 0.45)
        case .image:
            // the canvas takes the picture's own shape, so there are no grey bands around it
            if let a = aspect, a > 0 { return min(max((w - 24) / a + 24, 160), panelH * 0.62) }
            return min(max(w * 0.7, 200), panelH * 0.55)
        default: return min(max(w * 0.8, 220), panelH * 0.55)
        }
    }

    private func loadInfo() {
        let it = item
        DispatchQueue.global(qos: .userInitiated).async {
            if it.category == .image, let a = Metadata.aspect(it.url) {
                DispatchQueue.main.async { aspect = a }
            }
            let r = Metadata.rows(for: it)
            DispatchQueue.main.async { rows = r }
        }
        if it.category == .video || it.category == .audio {
            Metadata.media(it.url) { extra in rows += extra }
        }
        if it.isFolder {
            let flag = SearchEngine.CancelFlag()
            sizer = flag
            DispatchQueue.global(qos: .utility).async {
                let s = Metadata.folderSize(it.url, cancel: flag)
                DispatchQueue.main.async { if !flag.on { folderSize = s } }
            }
        }
    }
}

/// The big picture: images drawn crisp on the canvas grey, PDFs page by page,
/// video and documents in a live Quick Look view.
struct PreviewCanvas: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    let width: CGFloat

    var body: some View {
        ZStack {
            m.p.canvas
            switch item.category {
            case .image:
                GeometryReader { g in
                    HoverZoomImage(url: item.url, box: g.size)
                }
            case .folder:
                FolderPreview(url: item.url)
            case .pdf:
                PDFPreview(url: item.url, model: m, background: m.p.nsCanvas)
            case _ where Unzipper.canUnzip(item.url):
                VStack(spacing: 14) {
                    Image(systemName: "archivebox").font(.system(size: 64, weight: .ultraLight)).foregroundStyle(m.p.muted)
                    Pill(text: item.ext == "gz" || item.ext == "bz2" || item.ext == "xz" ? "TAR" : item.ext)
                    Text("Unzips into the folder “\(AppModel.uniqueURL(in: item.url.deletingLastPathComponent(), name: Unzipper.baseName(item.url)).lastPathComponent)”")
                        .font(NFont.ui(12)).foregroundStyle(m.p.muted).multilineTextAlignment(.center)
                }
                .padding(20)
            default:
                QuickLookView(url: item.url)
            }
        }
    }
}

/// Page controls under a PDF: previous / next, "Page 3 of 12", Enlarge.
struct PDFPageBar: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 6) {
            QuietButton(title: "", icon: "chevron.up", inset: true, compact: true, enabled: m.pdfPage > 1) { m.pdfStep(-1) }
                .help("Previous page (Page Up)")
            Text(m.pdfPages > 0 ? "Page \(m.pdfPage) of \(m.pdfPages)" : "Opening…")
                .font(NFont.ui(12.5, .semibold).monospacedDigit()).foregroundStyle(m.p.text)
                .frame(minWidth: 104)
            QuietButton(title: "", icon: "chevron.down", inset: true, compact: true, enabled: m.pdfPage < m.pdfPages) { m.pdfStep(1) }
                .help("Next page (Page Down)")
            Spacer(minLength: 6)
            ViewThatFits(in: .horizontal) {
                Text("Page Up / Page Down").font(NFont.ui(11)).foregroundStyle(m.p.muted).lineLimit(1)
                Text("PgUp / PgDn").font(NFont.ui(11)).foregroundStyle(m.p.muted).lineLimit(1)
                Color.clear.frame(width: 0, height: 0)
            }
            QuietButton(title: m.previewExpanded ? "Smaller" : "Enlarge",
                        icon: m.previewExpanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                        inset: true, compact: true) { m.toggleExpanded() }
        }
    }
}

/// A PDF shown page by page (PDFKit), scrollable, driven by Page Up / Page Down.
struct PDFPreview: NSViewRepresentable {
    let url: URL
    let model: AppModel
    let background: NSColor

    func makeCoordinator() -> Coordinator { Coordinator(model: model) }

    func makeNSView(context: Context) -> PDFView {
        let v = PDFView()
        v.autoScales = true
        v.displayMode = .singlePageContinuous
        v.displayDirection = .vertical
        v.displaysPageBreaks = true
        v.pageShadowsEnabled = true
        v.backgroundColor = background
        context.coordinator.attach(v, url: url)
        return v
    }

    func updateNSView(_ v: PDFView, context: Context) {
        if v.backgroundColor != background { v.backgroundColor = background }
        if context.coordinator.url != url { context.coordinator.attach(v, url: url) }
    }

    static func dismantleNSView(_ v: PDFView, coordinator: Coordinator) { coordinator.detach() }

    final class Coordinator: NSObject {
        let model: AppModel
        var url: URL?
        weak var view: PDFView?
        private var observer: NSObjectProtocol?

        init(model: AppModel) { self.model = model }

        func attach(_ v: PDFView, url: URL) {
            self.url = url
            view = v
            if observer == nil {
                observer = NotificationCenter.default.addObserver(forName: .PDFViewPageChanged, object: v, queue: .main) { [weak self] _ in
                    self?.update()
                }
            }
            // Same PDF as a moment ago (e.g. after Enlarge): reuse it and stay on the same page.
            if let cached = model.pdfCache, cached.url == url {
                let page = model.pdfLastIndex
                DispatchQueue.main.async {
                    guard self.url == url, let v = self.view else { return }
                    v.document = cached.doc
                    v.autoScales = true
                    if let p = cached.doc.page(at: min(page, max(0, cached.doc.pageCount - 1))) { v.go(to: p) }
                    self.update()
                }
                return
            }
            DispatchQueue.global(qos: .userInitiated).async {
                let doc = PDFDocument(url: url)
                DispatchQueue.main.async {
                    guard self.url == url, let v = self.view else { return }
                    if let doc { self.model.pdfCache = (url, doc); self.model.pdfLastIndex = 0 }
                    v.document = doc
                    v.autoScales = true
                    self.update()
                }
            }
        }

        /// The viewer that is actually on screen drives Page Up / Page Down and the page counter.
        func update(retries: Int = 6) {
            guard let v = view, let doc = v.document else { return }
            guard v.window != nil else {
                if retries > 0 { DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.update(retries: retries - 1) } }
                return
            }
            model.pdfView = v
            let idx = v.currentPage.map { doc.index(for: $0) } ?? 0
            model.pdfLastIndex = idx
            if model.pdfPage != idx + 1 { model.pdfPage = idx + 1 }
            if model.pdfPages != doc.pageCount { model.pdfPages = doc.pageCount }
        }

        func detach() {
            if let o = observer { NotificationCenter.default.removeObserver(o) }
            observer = nil
            if model.pdfView === view { model.pdfView = nil }
        }
    }
}

struct FolderPreview: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    var body: some View {
        let info = m.folderInfo[url.path]
        Group {
            if let info, !info.previews.isEmpty {
                FolderMosaic(url: url, previews: info.previews, height: nil)
            } else if let hex = m.folderColorHex(url) {
                FolderGlyph(hex: hex).frame(width: 130, height: 110)
            } else {
                Image(nsImage: ThumbCache.shared.icon(url)).resizable().aspectRatio(contentMode: .fit)
                    .frame(width: 120, height: 120)
            }
        }
        .onAppear { m.requestInfo(url) }
    }
}

struct QuickLookView: NSViewRepresentable {
    let url: URL
    func makeNSView(context: Context) -> QLPreviewView {
        let v = QLPreviewView(frame: .zero, style: .normal)!
        v.autostarts = false
        v.shouldCloseWithWindow = false
        v.previewItem = url as NSURL
        return v
    }
    func updateNSView(_ v: QLPreviewView, context: Context) {
        if (v.previewItem as? NSURL) as URL? != url { v.previewItem = url as NSURL }
    }
    static func dismantleNSView(_ v: QLPreviewView, coordinator: ()) {
        v.close()
    }
}

struct MultiPreview: View {
    @EnvironmentObject var m: AppModel
    let urls: [URL]
    var body: some View {
        let items = urls.compactMap { m.item(for: $0) ?? FileItem(url: $0) }
        let total = items.compactMap(\.size).reduce(0, +)
        let kinds = Dictionary(grouping: items, by: \.category).map { "\($0.value.count) \($0.key.title.lowercased())" }.sorted()
        VStack(alignment: .leading, spacing: 0) {
            ZStack {
                m.p.canvas
                ForEach(Array(urls.prefix(3).enumerated().reversed()), id: \.offset) { i, u in
                    ThumbView(url: u, size: 150)
                        .shadow(color: .black.opacity(0.15), radius: 4, y: 2)
                        .rotationEffect(.degrees(Double(i) * -6 + 6))
                        .offset(x: CGFloat(i) * -14 + 14, y: CGFloat(i) * 4)
                }
            }
            .frame(height: 250)
            .clipShape(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(14), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
            SectionLabel(text: "Selection", eyebrow: true).padding(.top, 16)
            Text("\(urls.count) items").font(NFont.headline(22)).foregroundStyle(m.p.text).padding(.top, 6)
            SectionLabel(text: "Information").padding(.top, 20).padding(.bottom, 6)
            row("Contains", kinds.joined(separator: ", "))
            row("Total size", total > 0 ? Fmt.size(total) : "—")
            FlowLayout(spacing: 6) {
                QuietButton(title: "Quick Look", icon: "eye", inset: true, compact: true) { m.quickLook() }
                QuietButton(title: "Add to Favorites", icon: "star", inset: true, compact: true) { m.addFavorites(urls) }
            }
            .padding(.top, 14)
            Spacer()
        }
        .padding(16)
    }

    private func row(_ l: String, _ v: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(l).font(NFont.ui(12)).foregroundStyle(m.p.muted).frame(width: 92, alignment: .leading)
            Text(v).font(NFont.ui(12.5)).foregroundStyle(m.p.text).frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.vertical, 7)
    }
}

// MARK: - File details

enum Metadata {
    static func rows(for item: FileItem) -> [InfoRow] {
        var r: [InfoRow] = []
        r.append(InfoRow(label: "Kind", value: item.kind))
        if item.isFolder {
            let info = FolderInfo.read(item.url)
            var s = info.count == 1 ? "1 item" : "\(info.count) items"
            if info.count > 0 { s += " (\(info.folders) folder\(info.folders == 1 ? "" : "s"), \(info.files) file\(info.files == 1 ? "" : "s"))" }
            r.append(InfoRow(label: "Items", value: s))
        } else {
            let bytes = item.size ?? 0
            let exact = NumberFormatter.localizedString(from: NSNumber(value: bytes), number: .decimal)
            r.append(InfoRow(label: "Size", value: "\(Fmt.size(item.size))  (\(exact) bytes)"))
        }
        switch item.category {
        case .image: r += image(item.url)
        case .pdf: r += pdf(item.url)
        default: break
        }
        if Unzipper.canUnzip(item.url) { r += archive(item.url) }
        r.append(InfoRow(label: "Created", value: Fmt.date(item.created)))
        r.append(InfoRow(label: "Modified", value: Fmt.date(item.modified)))
        if let a = item.added { r.append(InfoRow(label: "Added", value: Fmt.date(a))) }
        if let v = try? item.url.resourceValues(forKeys: [.tagNamesKey]), let tags = v.tagNames, !tags.isEmpty {
            r.append(InfoRow(label: "Tags", value: tags.joined(separator: ", ")))
        }
        if let v = try? item.url.resourceValues(forKeys: [.ubiquitousItemDownloadingStatusKey]), let st = v.ubiquitousItemDownloadingStatus {
            let s: String
            switch st {
            case .current, .downloaded: s = "On this Mac"
            case .notDownloaded: s = "In the cloud only"
            default: s = "—"
            }
            r.append(InfoRow(label: "Cloud", value: s))
        }
        r.append(InfoRow(label: "Where", value: Fmt.shortPath(item.url.deletingLastPathComponent())))
        return r
    }

    /// Width ÷ height of a picture, taking camera rotation into account.
    static func aspect(_ url: URL) -> CGFloat? {
        guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
              let w = props[kCGImagePropertyPixelWidth] as? Int, let h = props[kCGImagePropertyPixelHeight] as? Int, w > 0, h > 0
        else { return nil }
        let o = props[kCGImagePropertyOrientation] as? Int ?? 1
        return o >= 5 ? CGFloat(h) / CGFloat(w) : CGFloat(w) / CGFloat(h)
    }

    static func image(_ url: URL) -> [InfoRow] {
        guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any] else { return [] }
        var r: [InfoRow] = []
        if let w = props[kCGImagePropertyPixelWidth] as? Int, let h = props[kCGImagePropertyPixelHeight] as? Int {
            let mp = Double(w * h) / 1_000_000
            r.append(InfoRow(label: "Dimensions", value: "\(w) × \(h) px  ·  \(String(format: "%.1f", mp)) MP"))
        }
        if let dpi = props[kCGImagePropertyDPIWidth] as? Double {
            r.append(InfoRow(label: "Resolution", value: "\(Int(dpi.rounded())) dpi"))
        }
        var colour: [String] = []
        if let cm = props[kCGImagePropertyColorModel] as? String { colour.append(cm) }
        if let pn = props[kCGImagePropertyProfileName] as? String { colour.append(pn) }
        if !colour.isEmpty { r.append(InfoRow(label: "Colour", value: colour.joined(separator: " · "))) }
        if let exif = props[kCGImagePropertyExifDictionary] as? [CFString: Any], let taken = exif[kCGImagePropertyExifDateTimeOriginal] as? String {
            r.append(InfoRow(label: "Taken", value: taken.replacingOccurrences(of: ":", with: "-", options: [], range: taken.range(of: "^\\d{4}:\\d{2}:\\d{2}", options: .regularExpression))))
        }
        if let tiff = props[kCGImagePropertyTIFFDictionary] as? [CFString: Any] {
            let make = tiff[kCGImagePropertyTIFFMake] as? String ?? ""
            let model = tiff[kCGImagePropertyTIFFModel] as? String ?? ""
            let cam = [make, model].filter { !$0.isEmpty }.joined(separator: " ")
            if !cam.isEmpty { r.append(InfoRow(label: "Camera", value: cam)) }
            if let sw = tiff[kCGImagePropertyTIFFSoftware] as? String, !sw.isEmpty { r.append(InfoRow(label: "Made with", value: sw)) }
        }
        return r
    }

    static func archive(_ url: URL) -> [InfoRow] {
        var r: [InfoRow] = []
        if let c = Unzipper.contents(url) {
            if c.protected {
                r.append(InfoRow(label: "Contains", value: "Protected with a password"))
            } else {
                let f = c.files == 1 ? "1 file" : "\(c.files) files"
                r.append(InfoRow(label: "Contains", value: c.folders > 0 ? "\(f) in \(c.folders) folder\(c.folders == 1 ? "" : "s")" : f))
                if let b = c.unzippedBytes { r.append(InfoRow(label: "Unzipped", value: Fmt.size(b))) }
                if !c.top.isEmpty {
                    var list = c.top.prefix(6).joined(separator: "\n")
                    if c.top.count > 6 { list += "\n… and \(c.top.count - 6) more" }
                    r.append(InfoRow(label: "Inside", value: list))
                }
            }
        }
        let target = AppModel.uniqueURL(in: url.deletingLastPathComponent(), name: Unzipper.baseName(url))
        r.append(InfoRow(label: "Unzips to", value: "Folder “\(target.lastPathComponent)”, same place"))
        return r
    }

    static func pdf(_ url: URL) -> [InfoRow] {
        guard let doc = CGPDFDocument(url as CFURL) else { return [] }
        var r: [InfoRow] = [InfoRow(label: "Pages", value: "\(doc.numberOfPages)")]
        if let page = doc.page(at: 1) {
            let box = page.getBoxRect(.mediaBox)
            var w = box.width * 25.4 / 72, h = box.height * 25.4 / 72
            if page.rotationAngle % 180 != 0 { swap(&w, &h) }
            var s = "\(Int(w.rounded())) × \(Int(h.rounded())) mm"
            if let paper = paperName(w, h) { s += "  ·  \(paper)" }
            r.append(InfoRow(label: "Page size", value: s))
        }
        if let info = doc.info {
            var str: CGPDFStringRef?
            if CGPDFDictionaryGetString(info, "Creator", &str), let s = str, let c = CGPDFStringCopyTextString(s) as String?, !c.isEmpty {
                r.append(InfoRow(label: "Made with", value: c))
            }
        }
        return r
    }

    static func paperName(_ w: CGFloat, _ h: CGFloat) -> String? {
        let sizes: [(String, CGFloat, CGFloat)] = [("A0", 841, 1189), ("A1", 594, 841), ("A2", 420, 594), ("A3", 297, 420),
                                                  ("A4", 210, 297), ("A5", 148, 210), ("Letter", 216, 279), ("Tabloid", 279, 432)]
        let short = min(w, h), long = max(w, h)
        for (n, a, b) in sizes where abs(short - a) < 4 && abs(long - b) < 4 {
            return "\(n) \(w > h ? "landscape" : "portrait")"
        }
        return nil
    }

    static func media(_ url: URL, completion: @escaping ([InfoRow]) -> Void) {
        let asset = AVURLAsset(url: url)
        Task {
            var r: [InfoRow] = []
            if let d = try? await asset.load(.duration) {
                r.append(InfoRow(label: "Duration", value: Fmt.duration(d.seconds)))
            }
            if let track = try? await asset.loadTracks(withMediaType: .video).first,
               let size = try? await track.load(.naturalSize) {
                let t = (try? await track.load(.preferredTransform)) ?? .identity
                let s = size.applying(t)
                r.append(InfoRow(label: "Dimensions", value: "\(Int(abs(s.width))) × \(Int(abs(s.height))) px"))
                if let fps = try? await track.load(.nominalFrameRate), fps > 0 {
                    r.append(InfoRow(label: "Frame rate", value: String(format: "%.0f fps", fps)))
                }
            }
            let rows = r
            await MainActor.run { completion(rows) }
        }
    }

    static func folderSize(_ url: URL, cancel: SearchEngine.CancelFlag) -> String {
        guard let en = FileManager.default.enumerator(at: url, includingPropertiesForKeys: [.totalFileSizeKey, .fileSizeKey, .isDirectoryKey],
                                                      options: [], errorHandler: { _, _ in true }) else { return "—" }
        var total: Int64 = 0
        var files = 0
        let start = Date()
        while let obj = en.nextObject() {
            if cancel.on { return "—" }
            guard let u = obj as? URL, let v = try? u.resourceValues(forKeys: [.totalFileSizeKey, .fileSizeKey, .isDirectoryKey]) else { continue }
            if v.isDirectory == true { continue }
            total += Int64(v.totalFileSize ?? v.fileSize ?? 0)
            files += 1
            if files > 200_000 || Date().timeIntervalSince(start) > 20 {
                return "More than \(Fmt.size(total))"
            }
        }
        return "\(Fmt.size(total))  ·  \(files) file\(files == 1 ? "" : "s") in all"
    }
}


/// The photo in the preview. While the mouse is over it, it shows 4× larger, following the mouse:
/// the spot under the pointer stays under the pointer, inside the same rounded box.
struct HoverZoomImage: View {
    let url: URL
    let box: CGSize
    static let zoom: CGFloat = 4
    @State private var point: CGPoint?

    var body: some View {
        ThumbView(url: url, size: max(box.width - 24, 10), height: max(box.height - 24, 10), loadScale: Self.zoom)
            .shadow(color: .black.opacity(point == nil ? 0.14 : 0), radius: 4, y: 2)
            .frame(width: box.width, height: box.height)
            .scaleEffect(point == nil ? 1 : Self.zoom, anchor: anchor)
            .animation(.easeOut(duration: 0.16), value: point == nil)
            .contentShape(Rectangle())
            .onContinuousHover { phase in
                switch phase {
                case .active(let p): point = p
                case .ended: point = nil
                }
            }
            .onChange(of: url) { _, _ in point = nil }
    }

    private var anchor: UnitPoint {
        guard let p = point, box.width > 0, box.height > 0 else { return .center }
        return UnitPoint(x: min(max(p.x / box.width, 0), 1), y: min(max(p.y / box.height, 0), 1))
    }
}
