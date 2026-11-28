import Foundation

/// Unzips with tools built into macOS (no third-party app):
/// `ditto` for .zip, `tar` (libarchive) for .tar / .tgz / .7z / .rar and friends.
///
/// "Report.zip" becomes the folder "Report" next to it. If everything in the zip sits inside
/// one folder, that folder's contents go straight into "Report" (no "Report/Report").
/// An existing "Report" is never touched: the new one is "Report 2". The zip itself is kept.
enum Unzipper {
    struct Failure: LocalizedError {
        let message: String
        var errorDescription: String? { message }
    }

    static let suffixes = [".tar.gz", ".tar.bz2", ".tar.xz", ".zip", ".tgz", ".tbz2", ".tbz", ".txz", ".tar", ".7z", ".rar"]

    static func canUnzip(_ url: URL) -> Bool {
        let name = url.lastPathComponent.lowercased()
        return suffixes.contains { name.hasSuffix($0) && name.count > $0.count }
    }

    /// The folder name a zip unzips to: its own name without the extension.
    static func baseName(_ url: URL) -> String {
        var name = url.lastPathComponent
        for suf in suffixes where name.lowercased().hasSuffix(suf) {
            name = String(name.dropLast(suf.count))
            break
        }
        name = name.trimmingCharacters(in: .whitespacesAndNewlines)
        return name.isEmpty ? "Unzipped" : name
    }

    static func extract(_ archive: URL) throws -> URL {
        let fm = FileManager.default
        let parent = archive.deletingLastPathComponent()
        let base = baseName(archive)

        // Unpack somewhere private on the same disk first, so a half-finished unzip never shows up
        // (or starts syncing to OneDrive) in the real folder.
        let tmp: URL
        if let t = try? fm.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: parent, create: true) {
            tmp = t
        } else {
            tmp = parent.appendingPathComponent(".Nour Files unzip \(UUID().uuidString)", isDirectory: true)
            try fm.createDirectory(at: tmp, withIntermediateDirectories: true)
        }
        defer { try? fm.removeItem(at: tmp) }
        let work = tmp.appendingPathComponent("unzipped", isDirectory: true)
        try fm.createDirectory(at: work, withIntermediateDirectories: true)

        let isZip = archive.pathExtension.lowercased() == "zip"
        let (code, err) = isZip
            ? run("/usr/bin/ditto", ["-x", "-k", archive.path, work.path])
            : run("/usr/bin/tar", ["-x", "-f", archive.path, "-C", work.path])
        guard code == 0 else { throw Failure(message: friendly(err, isZip: isZip)) }

        // Mac zips carry a "__MACOSX" folder and .DS_Store files that are not real content.
        for junk in ["__MACOSX", ".DS_Store"] { try? fm.removeItem(at: work.appendingPathComponent(junk)) }
        let top = try fm.contentsOfDirectory(at: work, includingPropertiesForKeys: [.isDirectoryKey, .isPackageKey], options: [])
            .filter { !$0.lastPathComponent.hasPrefix("._") }

        var source = work
        if top.count == 1, let only = top.first,
           let v = try? only.resourceValues(forKeys: [.isDirectoryKey, .isPackageKey]),
           v.isDirectory == true, v.isPackage != true {
            source = only
        }
        let dest = AppModel.uniqueURL(in: parent, name: base)
        try fm.moveItem(at: source, to: dest)
        return dest
    }

    /// What is inside, for the preview: number of files and folders, the top-level names,
    /// and (for .zip) the size once unzipped.
    struct Contents {
        var files = 0
        var folders = 0
        var top: [String] = []
        var unzippedBytes: Int64?
        var protected = false
    }

    static func contents(_ archive: URL) -> Contents? {
        let (code, out) = runOut("/usr/bin/tar", ["-t", "-f", archive.path])
        guard code == 0 else {
            var c = Contents()
            if out.lowercased().contains("encrypt") || out.lowercased().contains("passphrase") { c.protected = true; return c }
            return nil
        }
        var c = Contents()
        var dirs = Set<String>()
        var tops: [String] = []
        var seenTop = Set<String>()
        for raw in out.split(separator: "\n") {
            let line = String(raw)
            if line.hasPrefix("__MACOSX") || line.hasSuffix(".DS_Store") || line.contains("/._") || line.hasPrefix("._") { continue }
            let parts = line.split(separator: "/").map(String.init)
            guard let first = parts.first else { continue }
            if seenTop.insert(first).inserted { tops.append(parts.count > 1 || line.hasSuffix("/") ? first + "/" : first) }
            if line.hasSuffix("/") { dirs.insert(String(line.dropLast())) } else { c.files += 1 }
            // folders implied by file paths
            if parts.count > 1 { for i in 1..<parts.count { dirs.insert(parts[0..<i].joined(separator: "/")) } }
        }
        c.folders = dirs.count
        c.top = tops
        if archive.pathExtension.lowercased() == "zip" {
            let (zc, zout) = runOut("/usr/bin/zipinfo", ["-t", archive.path])
            if zc == 0, let r = zout.range(of: #"([0-9]+) bytes uncompressed"#, options: .regularExpression) {
                let digits = zout[r].split(separator: " ").first.map(String.init) ?? ""
                c.unzippedBytes = Int64(digits)
            }
        }
        return c
    }

    private static func friendly(_ err: String, isZip: Bool) -> String {
        let e = err.lowercased()
        if e.contains("password") || e.contains("encrypt") || e.contains("passphrase") {
            return "it is protected with a password"
        }
        if e.contains("no space") { return "the disk is full" }
        let first = err.split(separator: "\n").first.map(String.init)?.trimmingCharacters(in: .whitespaces) ?? ""
        return first.isEmpty ? "the file could not be read as an archive" : first
    }

    private static func run(_ tool: String, _ args: [String]) -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: tool)
        p.arguments = args
        let errPipe = Pipe()
        p.standardError = errPipe
        p.standardOutput = FileHandle.nullDevice
        do { try p.run() } catch { return (-1, error.localizedDescription) }
        let data = errPipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (p.terminationStatus, String(data: data, encoding: .utf8) ?? "")
    }

    /// Runs a tool and returns its output (or its error text when it fails).
    private static func runOut(_ tool: String, _ args: [String]) -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: tool)
        p.arguments = args
        let outPipe = Pipe(), errPipe = Pipe()
        p.standardOutput = outPipe
        p.standardError = errPipe
        do { try p.run() } catch { return (-1, error.localizedDescription) }
        // read both pipes without blocking each other
        var errData = Data()
        let errThread = Thread { errData = errPipe.fileHandleForReading.readDataToEndOfFile() }
        errThread.start()
        let outData = outPipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        while !errThread.isFinished { usleep(1000) }
        let code = p.terminationStatus
        let text = String(data: code == 0 ? outData : errData, encoding: .utf8) ?? ""
        return (code, text)
    }
}
