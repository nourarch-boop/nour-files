import Foundation
import AppKit
import QuickLookThumbnailing

enum Search {
    /// Every word typed must appear in the name (any order, ignoring case and accents).
    static func matcher(_ text: String) -> (String) -> Bool {
        let words = text.split(whereSeparator: { $0 == " " }).map(String.init).filter { !$0.isEmpty }
        return { name in
            words.allSatisfy { name.range(of: $0, options: [.caseInsensitive, .diacriticInsensitive]) != nil }
        }
    }
}

/// Walks folders on a background thread (names only) or asks Spotlight for the whole Mac.
final class SearchEngine {
    private var cancelled: CancelFlag?
    private var query: NSMetadataQuery?
    private var observers: [NSObjectProtocol] = []

    final class CancelFlag { var on = false }

    func cancel() {
        cancelled?.on = true
        cancelled = nil
        query?.stop()
        query = nil
        observers.forEach { NotificationCenter.default.removeObserver($0) }
        observers = []
    }

    func walk(roots: [URL], includeRoots: Bool, text: String, showHidden: Bool, limit: Int,
              batch: @escaping ([FileItem]) -> Void, done: @escaping (Bool) -> Void) {
        let flag = CancelFlag()
        cancelled = flag
        let match = Search.matcher(text)
        DispatchQueue.global(qos: .userInitiated).async {
            var pending: [FileItem] = []
            var count = 0
            var truncated = false
            var last = Date()
            func flush() {
                guard !pending.isEmpty else { return }
                let b = pending
                pending = []
                last = Date()
                DispatchQueue.main.async { if !flag.on { batch(b) } }
            }
            outer: for root in roots {
                if flag.on { return }
                if includeRoots, match(root.lastPathComponent), let it = FileItem(url: root) {
                    pending.append(it); count += 1
                }
                var isDir: ObjCBool = false
                guard FileManager.default.fileExists(atPath: root.path, isDirectory: &isDir), isDir.boolValue else { continue }
                let opts: FileManager.DirectoryEnumerationOptions = showHidden ? [.skipsPackageDescendants] : [.skipsHiddenFiles, .skipsPackageDescendants]
                guard let en = FileManager.default.enumerator(at: root, includingPropertiesForKeys: FileItem.keys, options: opts,
                                                              errorHandler: { _, _ in true }) else { continue }
                while let obj = en.nextObject() {
                    if flag.on { return }
                    guard let url = obj as? URL else { continue }
                    if match(url.lastPathComponent), let it = FileItem(url: url) {
                        pending.append(it)
                        count += 1
                        if count >= limit { truncated = true; break outer }
                    }
                    if !pending.isEmpty && (pending.count >= 150 || Date().timeIntervalSince(last) > 0.2) { flush() }
                }
            }
            flush()
            DispatchQueue.main.async { if !flag.on { done(truncated) } }
        }
    }

    func spotlight(text: String, limit: Int, batch: @escaping ([FileItem]) -> Void, done: @escaping (Bool) -> Void) {
        let words = text.split(separator: " ").map(String.init).filter { !$0.isEmpty }
        let preds = words.map { w -> NSPredicate in
            let clean = w.replacingOccurrences(of: "*", with: "").replacingOccurrences(of: "?", with: "")
            return NSPredicate(format: "%K LIKE[cd] %@", NSMetadataItemFSNameKey, "*\(clean)*")
        }
        let q = NSMetadataQuery()
        q.predicate = NSCompoundPredicate(andPredicateWithSubpredicates: preds)
        q.searchScopes = [NSMetadataQueryLocalComputerScope]
        query = q
        let flag = CancelFlag()
        cancelled = flag
        let obs = NotificationCenter.default.addObserver(forName: .NSMetadataQueryDidFinishGathering, object: q, queue: .main) { [weak self] _ in
            q.disableUpdates()
            let total = q.resultCount
            var paths: [String] = []
            for i in 0..<min(total, limit) {
                if let item = q.result(at: i) as? NSMetadataItem, let p = item.value(forAttribute: NSMetadataItemPathKey) as? String {
                    paths.append(p)
                }
            }
            q.stop()
            self?.query = nil
            DispatchQueue.global(qos: .userInitiated).async {
                var list: [FileItem] = []
                for p in paths {
                    if flag.on { return }
                    if let it = FileItem(url: URL(fileURLWithPath: p)) { list.append(it) }
                    if list.count >= 200 {
                        let b = list; list = []
                        DispatchQueue.main.async { if !flag.on { batch(b) } }
                    }
                }
                let b = list
                DispatchQueue.main.async {
                    if !flag.on { batch(b); done(total > limit) }
                }
            }
        }
        observers.append(obs)
        if !q.start() { done(false) }
    }
}

/// Thumbnails from Quick Look, cached in memory.
final class ThumbCache {
    static let shared = ThumbCache()
    private let cache = NSCache<NSString, NSImage>()
    private let icons = NSCache<NSString, NSImage>()

    init() {
        cache.countLimit = 1500
        cache.totalCostLimit = 600_000_000   // about 600 MB of pictures; big preview pictures count for more
        icons.countLimit = 3000
    }

    func icon(_ url: URL) -> NSImage {
        let k = url.path as NSString
        if let i = icons.object(forKey: k) { return i }
        let i = NSWorkspace.shared.icon(forFile: url.path)
        icons.setObject(i, forKey: k)
        return i
    }

    func cached(_ url: URL, size: CGFloat) -> NSImage? {
        cache.object(forKey: key(url, size))
    }

    private func key(_ url: URL, _ size: CGFloat) -> NSString {
        let bucket = size <= 32 ? 32 : size <= 64 ? 64 : size <= 128 ? 128 : size <= 256 ? 256 : size <= 512 ? 512
            : size <= 1024 ? 1024 : size <= 2048 ? 2048 : 4096
        return "\(url.path)|\(bucket)" as NSString
    }

    func thumbnail(_ url: URL, size: CGFloat, completion: @escaping (NSImage?) -> Void) {
        let k = key(url, size)
        if let c = cache.object(forKey: k) { completion(c); return }
        let scale = NSScreen.main?.backingScaleFactor ?? 2
        let req = QLThumbnailGenerator.Request(fileAt: url, size: CGSize(width: size, height: size), scale: scale,
                                               representationTypes: .all)
        QLThumbnailGenerator.shared.generateBestRepresentation(for: req) { rep, _ in
            let img = rep?.nsImage
            if let img, let cg = rep?.cgImage { self.cache.setObject(img, forKey: k, cost: cg.width * cg.height * 4) }
            else if let img { self.cache.setObject(img, forKey: k) }
            DispatchQueue.main.async { completion(img) }
        }
    }
}
