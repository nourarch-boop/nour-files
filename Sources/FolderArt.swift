import SwiftUI
import AppKit

// MARK: - Folder artwork (the same as Nobara / Windows: glyphs.py)
//
// A frosted, tinted front with file cards behind it. Bigger tiles show the newest pictures on the cards, how many
// items the folder holds and its size. Plain folders are "Documents blue"; folders named Videos, Images, Archives…
// get their own colour and sign; a colour chosen in Nour Files always wins.

struct FolderStats {
    var count = 0
    var size: Int64 = 0
    var complete = true
    var pictures: [NSImage] = []
}

/// Counts folders in the background, two at a time, half a second each at most.
final class FolderStatsCache {
    static let shared = FolderStatsCache()
    private let queue: OperationQueue = {
        let q = OperationQueue()
        q.maxConcurrentOperationCount = 2
        q.qualityOfService = .utility
        return q
    }()
    private var known: [String: (at: Date, stats: FolderStats?)] = [:]      // main thread only

    func cached(_ url: URL) -> FolderStats? { known[url.path]?.stats }

    func isFresh(_ url: URL) -> Bool {
        guard let k = known[url.path] else { return false }
        return Date().timeIntervalSince(k.at) < 60
    }

    func request(_ url: URL, done: @escaping (FolderStats?) -> Void) -> Operation {
        let op = BlockOperation()
        op.addExecutionBlock { [weak op] in
            guard let op, !op.isCancelled else { return }
            let (stats, files) = Self.read(url, cancelled: { op.isCancelled })
            guard !op.isCancelled else { return }
            DispatchQueue.main.async {
                if self.known.count > 4000 { self.known.removeAll() }
                self.known[url.path] = (Date(), stats)
                done(stats)
                guard stats != nil, !files.isEmpty else { return }
                var images: [Int: NSImage] = [:]
                for (i, f) in files.enumerated() {
                    ThumbCache.shared.thumbnail(f, size: 64) { img in
                        guard let img, var s = self.known[url.path]?.stats else { return }
                        images[i] = img
                        s.pictures = images.keys.sorted().compactMap { images[$0] }
                        self.known[url.path] = (Date(), s)
                        done(s)
                    }
                }
            }
        }
        queue.addOperation(op)
        return op
    }

    /// Never downloads anything: folders and files that are only in the cloud (OneDrive, iCloud) are left alone.
    private static func read(_ url: URL, cancelled: () -> Bool) -> (FolderStats?, [URL]) {
        let type = Int32(IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES), scope = Int32(IOPOL_SCOPE_THREAD)
        let before = getiopolicy_np(type, scope)
        setiopolicy_np(type, scope, Int32(IOPOL_MATERIALIZE_DATALESS_FILES_OFF))
        defer { setiopolicy_np(type, scope, before) }

        let keys: [URLResourceKey] = [.isRegularFileKey, .contentModificationDateKey, .contentTypeKey, .fileSizeKey]
        guard let top = try? FileManager.default.contentsOfDirectory(at: url, includingPropertiesForKeys: keys,
                                                                     options: [.skipsHiddenFiles]) else { return (nil, []) }
        var s = FolderStats()
        s.count = top.count
        var recent: [(URL, Date)] = []
        for u in top {
            guard let v = try? u.resourceValues(forKeys: Set(keys)), v.isRegularFile == true, let t = v.contentType,
                  t.conforms(to: .image) || t.conforms(to: .pdf), !isCloudOnly(u) else { continue }
            recent.append((u, v.contentModificationDate ?? .distantPast))
        }
        let start = Date()
        if let en = FileManager.default.enumerator(at: url, includingPropertiesForKeys: [.isRegularFileKey, .fileSizeKey],
                                                   options: [.skipsHiddenFiles], errorHandler: { _, _ in true }) {
            var n = 0
            while let u = en.nextObject() as? URL {
                n += 1
                if n % 64 == 0 && (cancelled() || Date().timeIntervalSince(start) > 0.5) { s.complete = false; break }
                if let v = try? u.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey]), v.isRegularFile == true {
                    s.size += Int64(v.fileSize ?? 0)
                }
            }
        }
        return (s, recent.sorted { $0.1 > $1.1 }.prefix(3).map(\.0))
    }

    private static func isCloudOnly(_ u: URL) -> Bool {
        var st = stat()
        guard lstat(u.path, &st) == 0 else { return true }
        return st.st_flags & UInt32(SF_DATALESS) != 0
    }
}

struct FolderArt: View {
    var name = ""
    var hex: String?
    var url: URL?             // set: count the items and show the newest pictures when there is room
    @State private var stats: FolderStats?
    @State private var job: Operation?

    static let kinds: [([String], String, String)] = [
        (["screenshots", "screenshot", "screen captures", "screen capture"], "#19804B", "camera"),
        (["videos", "video", "movies", "movie", "films"], "#157D95", "film"),
        (["images", "image", "pictures", "photos", "photographs"], "#B46413", "photo"),
        (["documents", "document", "docs"], "#245FB7", "doc.text"),
        (["pdf", "pdfs"], "#B93642", "doc.on.doc"),
        (["audio", "music", "sounds", "podcasts"], "#B32463", "music.note"),
        (["installers", "installer", "packages", "apps", "applications"], "#515D6D", "shippingbox"),
        (["other", "misc", "miscellaneous"], "#646873", "ellipsis"),
        (["archives", "archive", "backups", "backup"], "#5C48B9", "archivebox"),
        (["downloads", "download"], "#5C48B9", "arrow.down.to.line"),
    ]

    static func kind(_ name: String) -> (String, String) {
        let spaced = name.replacingOccurrences(of: "(?<=[a-z])(?=[A-Z])", with: " ", options: .regularExpression)
        let words = " " + spaced.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted)
            .filter { !$0.isEmpty }.joined(separator: " ") + " "
        for (aliases, color, icon) in kinds where aliases.contains(where: { words.contains(" \($0) ") }) { return (color, icon) }
        return ("#245FB7", "folder")
    }

    var body: some View {
        GeometryReader { g in
            let scale = min(g.size.width / 100, g.size.height / 94)
            let (kindHex, icon) = Self.kind(name)
            let stats = stats        // read here, so the folder is drawn again when its count arrives
            let base = Hex.ns(hex ?? kindHex) ?? .systemBlue
            Canvas { ctx, size in Self.draw(ctx, size, base: base, icon: icon, stats: stats) }
                .onAppear { if scale >= 0.58 { load() } }
                .onChange(of: scale >= 0.58) { _, big in if big { load() } }
        }
        .onDisappear { job?.cancel(); job = nil }
    }

    private func load() {
        guard let url else { return }
        stats = FolderStatsCache.shared.cached(url)
        guard !FolderStatsCache.shared.isFresh(url) else { return }
        job?.cancel()
        job = FolderStatsCache.shared.request(url) { stats = $0 }
    }

    /// Qt's QColor.lighter(factor): brighter, then paler once it can't get brighter.
    private static func glass(_ c: NSColor, _ factor: CGFloat, _ alpha: CGFloat) -> Color {
        let r = c.usingColorSpace(.sRGB) ?? c
        var h: CGFloat = 0, s: CGFloat = 0, v: CGFloat = 0, a: CGFloat = 0
        r.getHue(&h, saturation: &s, brightness: &v, alpha: &a)
        v *= factor
        if v > 1 { s = max(0, s - (v - 1)); v = 1 }
        return Color(hue: h, saturation: s, brightness: v, opacity: alpha)
    }

    private static func draw(_ context: GraphicsContext, _ size: CGSize, base: NSColor, icon: String, stats: FolderStats?) {
        let scale = min(size.width / 100, size.height / 94)
        guard scale > 0 else { return }
        var c = context
        c.translateBy(x: size.width / 2 - 50 * scale, y: size.height / 2 - 47 * scale)
        c.scaleBy(x: scale, y: scale)

        var back = Path()
        back.move(to: CGPoint(x: 1, y: 81))
        back.addLine(to: CGPoint(x: 1, y: 15))
        back.addQuadCurve(to: CGPoint(x: 14, y: 2), control: CGPoint(x: 1, y: 2))
        back.addLine(to: CGPoint(x: 34, y: 2))
        back.addCurve(to: CGPoint(x: 52, y: 13), control1: CGPoint(x: 42, y: 2), control2: CGPoint(x: 44, y: 13))
        back.addLine(to: CGPoint(x: 88, y: 13))
        back.addQuadCurve(to: CGPoint(x: 99, y: 24), control: CGPoint(x: 99, y: 13))
        back.addLine(to: CGPoint(x: 99, y: 82))
        back.addQuadCurve(to: CGPoint(x: 88, y: 93), control: CGPoint(x: 99, y: 93))
        back.addLine(to: CGPoint(x: 12, y: 93))
        back.addQuadCurve(to: CGPoint(x: 1, y: 81), control: CGPoint(x: 1, y: 93))
        back.closeSubpath()
        c.fill(back, with: .color(Color(nsColor: base)))

        if stats == nil || stats!.count > 0 {
            for (x, y, angle, shade) in [(19.0, 25.0, 2.0, 0xd8ddf0), (22, 23, 5, 0xedf0fa), (26, 20, 8, 0xffffff)] as [(Double, Double, Double, UInt32)] {
                var card = c
                card.translateBy(x: x, y: y)
                card.rotate(by: .degrees(angle))
                card.fill(Path(roundedRect: CGRect(x: 0, y: 0, width: 65, height: 54), cornerRadius: 3), with: .color(Color(hex: shade)))
            }
            if scale >= 0.58 {
                let pics: [NSImage?] = stats?.pictures.isEmpty == false ? stats!.pictures.map { $0 } : [nil]
                for (i, pic) in pics.prefix(3).enumerated() {
                    let r = CGRect(x: 30 + Double(i) * 15, y: 39 + Double(i) * 2, width: 28, height: 35)
                    let shape = Path(roundedRect: r, cornerRadius: 3)
                    c.fill(shape, with: .color(Color(hex: 0xf6f8fd)))
                    if let pic, pic.size.width > 0, pic.size.height > 0 {
                        var clip = c
                        clip.clip(to: shape)
                        let k = max(r.width / pic.size.width, r.height / pic.size.height)
                        let w = pic.size.width * k, h = pic.size.height * k
                        clip.draw(Image(nsImage: pic), in: CGRect(x: r.midX - w / 2, y: r.midY - h / 2, width: w, height: h))
                    } else {
                        for (dy, w) in [(5.0, 18.0), (12, 20), (19, 14)] {
                            c.fill(Path(roundedRect: CGRect(x: r.minX + 4, y: r.minY + dy, width: w, height: 3), cornerRadius: 1),
                                   with: .color(Color(hex: 0xc2cbe0)))
                        }
                    }
                }
            }
        }

        let face = Path(roundedRect: CGRect(x: 1, y: 37, width: 98, height: 56), cornerRadius: 11)
        c.fill(face, with: .linearGradient(Gradient(stops: [
            .init(color: glass(base, 1.45, 140 / 255), location: 0), .init(color: glass(base, 1.2, 176 / 255), location: 0.53),
            .init(color: glass(base, 1.08, 237 / 255), location: 1)]), startPoint: CGPoint(x: 12, y: 34), endPoint: CGPoint(x: 71, y: 93)))
        c.fill(face, with: .radialGradient(Gradient(colors: [.white.opacity(0.23), .white.opacity(0)]),
                                           center: CGPoint(x: 24, y: 47), startRadius: 0, endRadius: 58))
        c.stroke(face, with: .color(.white.opacity(0.69)), lineWidth: 0.75)

        if scale >= 0.52 {
            let sign = c.resolve(Text(Image(systemName: icon)).font(.system(size: 18, weight: .medium)).foregroundColor(Color(hex: 0xf5f3ff)))
            c.draw(sign, at: CGPoint(x: 50, y: 66))
        }
        if let s = stats, scale >= 0.9 {
            c.draw(Text(s.count == 1 ? "1 item" : "\(s.count) items").font(NFont.ui(8, .bold)).foregroundColor(.white),
                   at: CGPoint(x: 8, y: 42), anchor: .topLeading)
            c.draw(Text((s.complete ? "" : "≥ ") + Fmt.size(s.size)).font(NFont.ui(7.5, .semibold)).foregroundColor(.white),
                   at: CGPoint(x: 8, y: 80), anchor: .topLeading)
        }
    }
}
