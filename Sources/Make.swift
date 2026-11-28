import Foundation
import AppKit
import PDFKit
import ImageIO

struct MakeFailure: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

/// A private folder on the same disk as `folder`, so the result appears in one piece.
func privateWorkFolder(near folder: URL, tag: String) throws -> URL {
    let fm = FileManager.default
    if let t = try? fm.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: folder, create: true) { return t }
    let t = folder.appendingPathComponent(".Nour Files \(tag) \(UUID().uuidString)", isDirectory: true)
    try fm.createDirectory(at: t, withIntermediateDirectories: true)
    return t
}

/// One PDF from several PDFs and photos, in the order given.
/// PDF pages are copied as they are; each photo becomes one page shaped like the photo
/// (long side 420 mm, the A3 length) with the full picture inside.
enum PDFMaker {
    static func canCombine(_ urls: [URL]) -> Bool {
        guard !urls.isEmpty else { return false }
        let kinds = urls.map { FileItem(url: $0)?.category }
        guard kinds.allSatisfy({ $0 == .pdf || $0 == .image }) else { return false }
        return urls.count >= 2 || kinds.first == .image
    }

    static func combine(_ urls: [URL], to dest: URL) throws -> (pages: Int, skipped: [String]) {
        let out = PDFDocument()
        var skipped: [String] = []
        for u in urls {
            let name = u.lastPathComponent
            if FileItem(url: u)?.category == .pdf {
                guard let doc = PDFDocument(url: u) else { skipped.append(name); continue }
                if doc.isLocked { skipped.append("\(name) (password)"); continue }
                for i in 0..<doc.pageCount {
                    if let p = doc.page(at: i)?.copy() as? PDFPage { out.insert(p, at: out.pageCount) }
                }
            } else if let page = imagePage(u) {
                out.insert(page, at: out.pageCount)
            } else {
                skipped.append(name)
            }
        }
        guard out.pageCount > 0 else { throw MakeFailure(message: "none of the files could be read") }
        let work = try privateWorkFolder(near: dest.deletingLastPathComponent(), tag: "pdf")
        defer { try? FileManager.default.removeItem(at: work) }
        let tmp = work.appendingPathComponent("combined.pdf")
        guard out.write(to: tmp) else { throw MakeFailure(message: "the PDF could not be written") }
        try FileManager.default.moveItem(at: tmp, to: dest)
        return (out.pageCount, skipped)
    }

    private static func imagePage(_ url: URL) -> PDFPage? {
        guard let img = NSImage(contentsOf: url) else { return nil }
        var w = img.size.width, h = img.size.height
        if let src = CGImageSourceCreateWithURL(url as CFURL, nil),
           let p = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
           let pw = p[kCGImagePropertyPixelWidth] as? CGFloat, let ph = p[kCGImagePropertyPixelHeight] as? CGFloat {
            let o = p[kCGImagePropertyOrientation] as? Int ?? 1
            (w, h) = o >= 5 ? (ph, pw) : (pw, ph)
        }
        guard w > 0, h > 0 else { return nil }
        let long: CGFloat = 1190.55                      // 420 mm in points
        let s = long / max(w, h)
        let box = CGRect(x: 0, y: 0, width: (w * s).rounded(), height: (h * s).rounded())
        return PDFPage(image: img, options: [.mediaBox: NSValue(rect: box), .upscaleIfSmaller: true])
    }
}

/// A zip that opens cleanly everywhere: no hidden Mac "._" files, and file names (Arabic too)
/// marked as UTF-8 so Windows shows them correctly.
enum Zipper {
    static func compress(_ items: [URL], to dest: URL) throws {
        let fm = FileManager.default
        let work = try privateWorkFolder(near: dest.deletingLastPathComponent(), tag: "zip")
        defer { try? fm.removeItem(at: work) }
        let out = work.appendingPathComponent("out.zip")
        var args = ["-c", "-k", "--norsrc", "--noextattr", "--noacl"]
        if items.count == 1 {
            args += ["--keepParent", items[0].path, out.path]
        } else {
            // several items: gather them (instant clones on the same disk) so they sit side by side in the zip
            let stage = work.appendingPathComponent("stage", isDirectory: true)
            try fm.createDirectory(at: stage, withIntermediateDirectories: true)
            for it in items {
                try fm.copyItem(at: it, to: AppModel.uniqueURL(in: stage, name: it.lastPathComponent))
            }
            args += [stage.path, out.path]
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
        p.arguments = args
        let err = Pipe()
        p.standardError = err
        p.standardOutput = FileHandle.nullDevice
        try p.run()
        let msg = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        p.waitUntilExit()
        guard p.terminationStatus == 0 else {
            throw MakeFailure(message: msg.split(separator: "\n").first.map(String.init) ?? "the zip could not be made")
        }
        try markNamesUTF8(out)
        try fm.moveItem(at: out, to: dest)
    }

    /// Sets the "names are UTF-8" flag (bit 11) on every entry, in the central directory
    /// and in each local header. Handles big (zip64) archives.
    static func markNamesUTF8(_ url: URL) throws {
        let fh = try FileHandle(forUpdating: url)
        defer { try? fh.close() }
        let size = try fh.seekToEnd()
        let tailLen = min(size, 70_000)
        try fh.seek(toOffset: size - tailLen)
        guard let tail = try fh.read(upToCount: Int(tailLen)), tail.count >= 22 else { return }
        let t = [UInt8](tail)
        func u16(_ b: [UInt8], _ i: Int) -> UInt64 { UInt64(b[i]) | UInt64(b[i + 1]) << 8 }
        func u32(_ b: [UInt8], _ i: Int) -> UInt64 { u16(b, i) | u16(b, i + 2) << 16 }
        func u64(_ b: [UInt8], _ i: Int) -> UInt64 { u32(b, i) | u32(b, i + 4) << 32 }
        var eocd = -1
        var i = t.count - 22
        while i >= 0 { if t[i] == 0x50 && t[i + 1] == 0x4b && t[i + 2] == 0x05 && t[i + 3] == 0x06 { eocd = i; break }; i -= 1 }
        guard eocd >= 0 else { return }
        var cdSize = u32(t, eocd + 12), cdOffset = u32(t, eocd + 16)
        if (cdOffset == 0xFFFF_FFFF || cdSize == 0xFFFF_FFFF), eocd >= 20,
           t[eocd - 20] == 0x50, t[eocd - 19] == 0x4b, t[eocd - 18] == 0x06, t[eocd - 17] == 0x07 {
            let z64 = u64(t, eocd - 20 + 8)
            try fh.seek(toOffset: z64)
            if let rec = try fh.read(upToCount: 56), rec.count == 56 {
                let r = [UInt8](rec)
                cdSize = u64(r, 40)
                cdOffset = u64(r, 48)
            }
        }
        guard cdSize > 0, cdSize < 512_000_000 else { return }
        try fh.seek(toOffset: cdOffset)
        guard let cdData = try fh.read(upToCount: Int(cdSize)) else { return }
        var cd = [UInt8](cdData)
        var p = 0
        var locals: [UInt64] = []
        while p + 46 <= cd.count, cd[p] == 0x50, cd[p + 1] == 0x4b, cd[p + 2] == 0x01, cd[p + 3] == 0x02 {
            cd[p + 9] |= 0x08                                   // bit 11 of the flags at +8
            let nameLen = Int(u16(cd, p + 28)), extraLen = Int(u16(cd, p + 30)), commentLen = Int(u16(cd, p + 32))
            var local = u32(cd, p + 42)
            if local == 0xFFFF_FFFF {
                // zip64 extra field (id 1): [uncompressed][compressed][local offset] as needed
                var e = p + 46 + nameLen
                let end = e + extraLen
                while e + 4 <= end {
                    let id = u16(cd, e), len = Int(u16(cd, e + 2))
                    if id == 1 {
                        var f = e + 4
                        if u32(cd, p + 24) == 0xFFFF_FFFF { f += 8 }
                        if u32(cd, p + 20) == 0xFFFF_FFFF { f += 8 }
                        if f + 8 <= e + 4 + len { local = u64(cd, f) }
                        break
                    }
                    e += 4 + len
                }
            }
            locals.append(local)
            p += 46 + nameLen + extraLen + commentLen
        }
        try fh.seek(toOffset: cdOffset)
        try fh.write(contentsOf: Data(cd))
        for off in locals {
            try fh.seek(toOffset: off)
            guard let head = try fh.read(upToCount: 8), head.count == 8 else { continue }
            var h = [UInt8](head)
            guard h[0] == 0x50, h[1] == 0x4b, h[2] == 0x03, h[3] == 0x04 else { continue }
            h[7] |= 0x08
            try fh.seek(toOffset: off + 7)
            try fh.write(contentsOf: Data([h[7]]))
        }
    }
}
