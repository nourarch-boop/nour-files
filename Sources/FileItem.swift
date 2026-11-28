import Foundation
import AppKit
import UniformTypeIdentifiers

enum KindCategory: String, CaseIterable, Codable {
    case folder, image, pdf, drawing, document, video, audio, archive, app, other

    var title: String {
        switch self {
        case .folder: return "Folders"
        case .image: return "Images"
        case .pdf: return "PDF"
        case .drawing: return "Drawings & 3D"
        case .document: return "Documents"
        case .video: return "Video"
        case .audio: return "Audio"
        case .archive: return "Archives"
        case .app: return "Apps"
        case .other: return "Other"
        }
    }

    var icon: String {
        switch self {
        case .folder: return "folder"
        case .image: return "photo"
        case .pdf: return "doc.richtext"
        case .drawing: return "square.3.layers.3d"
        case .document: return "doc.text"
        case .video: return "film"
        case .audio: return "waveform"
        case .archive: return "archivebox"
        case .app: return "app"
        case .other: return "doc"
        }
    }

    var order: Int { KindCategory.allCases.firstIndex(of: self) ?? 99 }

    static let drawingExts: Set<String> = ["dwg", "dxf", "dwf", "dwfx", "rvt", "rfa", "rte", "rft", "skp", "3dm", "ifc",
                                           "nwd", "nwc", "nwf", "max", "fbx", "obj", "3ds", "blend", "c4d", "dgn", "pln",
                                           "stl", "usdz", "usd", "gh", "ma", "mb", "lcf", "vrscene"]
    static let documentExts: Set<String> = ["doc", "docx", "pages", "txt", "rtf", "md", "xls", "xlsx", "xlsm", "numbers",
                                            "csv", "ppt", "pptx", "key", "odt", "ods", "odp", "html", "json", "xml"]
    static let archiveExts: Set<String> = ["zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "dmg", "iso"]

    static func of(type: UTType?, ext: String, isFolder: Bool) -> KindCategory {
        if isFolder { return .folder }
        if drawingExts.contains(ext) { return .drawing }
        if archiveExts.contains(ext) { return .archive }
        if documentExts.contains(ext) { return .document }
        guard let t = type else { return .other }
        if t.conforms(to: .applicationBundle) || t.conforms(to: .application) { return .app }
        if t.conforms(to: .pdf) { return .pdf }
        if t.conforms(to: .image) { return .image }
        if t.conforms(to: .movie) || t.conforms(to: .video) { return .video }
        if t.conforms(to: .audio) { return .audio }
        if t.conforms(to: .archive) { return .archive }
        if t.conforms(to: .text) || t.conforms(to: .presentation) || t.conforms(to: .spreadsheet) { return .document }
        return .other
    }
}

struct FileItem: Identifiable, Hashable {
    let url: URL
    var id: URL { url }
    let name: String
    let isFolder: Bool
    let isPackage: Bool
    let kind: String
    let category: KindCategory
    let size: Int64?
    let modified: Date?
    let created: Date?
    let added: Date?
    let ext: String

    static let keys: [URLResourceKey] = [
        .isDirectoryKey, .isPackageKey, .localizedTypeDescriptionKey, .fileSizeKey, .totalFileSizeKey,
        .contentModificationDateKey, .creationDateKey, .addedToDirectoryDateKey, .contentTypeKey,
        .isSymbolicLinkKey,
    ]
    static let keySet = Set(keys)

    init?(url: URL) {
        guard let v = try? url.resourceValues(forKeys: FileItem.keySet) else { return nil }
        self.url = url
        var dir = v.isDirectory ?? false
        if v.isSymbolicLink == true {
            let target = url.resolvingSymlinksInPath()
            dir = (try? target.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) ?? false
        }
        isPackage = v.isPackage ?? false
        isFolder = dir && !isPackage
        ext = url.pathExtension.lowercased()
        if isPackage && ext == "app" {
            name = url.deletingPathExtension().lastPathComponent
        } else {
            name = url.lastPathComponent
        }
        var k = v.localizedTypeDescription ?? (isFolder ? "Folder" : "Document")
        // macOS has no name for some formats (it just repeats the extension): give them a plain one
        if !ext.isEmpty && k.lowercased() == ext {
            let names = ["rar": "RAR archive", "7z": "7-Zip archive", "tgz": "Compressed archive", "dwg": "AutoCAD drawing",
                         "dxf": "DXF drawing", "rvt": "Revit project", "rfa": "Revit family", "skp": "SketchUp model",
                         "3dm": "Rhino model", "ifc": "IFC model", "max": "3ds Max scene", "blend": "Blender scene"]
            k = names[ext] ?? "\(ext.uppercased()) file"
        }
        kind = k
        category = KindCategory.of(type: v.contentType, ext: ext, isFolder: isFolder)
        if isFolder {
            size = nil
        } else {
            size = Int64(v.totalFileSize ?? v.fileSize ?? 0)
        }
        modified = v.contentModificationDate
        created = v.creationDate
        added = v.addedToDirectoryDate
    }

    var parentPath: String { Fmt.shortPath(url.deletingLastPathComponent()) }
}

enum Fmt {
    static let dateF: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_GB")
        f.dateFormat = "yyyy-MM-dd  HH:mm"
        return f
    }()
    static let dayF: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_GB")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()
    static let monthF: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_GB")
        f.dateFormat = "MMMM yyyy"
        return f
    }()

    static func date(_ d: Date?) -> String { d.map { dateF.string(from: $0) } ?? "—" }
    static func day(_ d: Date?) -> String { d.map { dayF.string(from: $0) } ?? "—" }

    static func size(_ s: Int64?) -> String {
        guard let s else { return "—" }
        return ByteCountFormatter.string(fromByteCount: s, countStyle: .file)
    }

    static let home = FileManager.default.homeDirectoryForCurrentUser.path

    /// Path with the home folder as ~ and the OneDrive root as "OneDrive".
    static func shortPath(_ url: URL) -> String {
        var p = url.path
        if let od = Locations.oneDrive?.path, p.hasPrefix(od) {
            p = "OneDrive" + p.dropFirst(od.count)
        } else if p.hasPrefix(home) {
            p = "~" + p.dropFirst(home.count)
        }
        return p
    }

    static func duration(_ seconds: Double) -> String {
        guard seconds.isFinite, seconds > 0 else { return "—" }
        let s = Int(seconds.rounded())
        if s >= 3600 { return String(format: "%d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60) }
        return String(format: "%d:%02d", s / 60, s % 60)
    }
}

/// Places shown under LOCATIONS in the sidebar.
enum Locations {
    struct Place: Identifiable {
        let title: String
        let icon: String
        let url: URL
        var id: String { url.path }
    }

    static let home = FileManager.default.homeDirectoryForCurrentUser

    static var oneDrive: URL? = {
        let cs = home.appendingPathComponent("Library/CloudStorage")
        let names = (try? FileManager.default.contentsOfDirectory(atPath: cs.path)) ?? []
        if let n = names.sorted().first(where: { $0.hasPrefix("OneDrive") }) { return cs.appendingPathComponent(n) }
        return nil
    }()

    static var iCloud: URL? = {
        let u = home.appendingPathComponent("Library/Mobile Documents/com~apple~CloudDocs")
        return FileManager.default.fileExists(atPath: u.path) ? u : nil
    }()

    static func places() -> [Place] {
        var list: [Place] = [
            Place(title: "Home", icon: "house", url: home),
            Place(title: "Desktop", icon: "menubar.dock.rectangle", url: home.appendingPathComponent("Desktop")),
            Place(title: "Documents", icon: "doc", url: home.appendingPathComponent("Documents")),
            Place(title: "Downloads", icon: "arrow.down.circle", url: home.appendingPathComponent("Downloads")),
        ]
        if let od = oneDrive {
            let title = od.lastPathComponent.replacingOccurrences(of: "OneDrive-", with: "OneDrive · ")
            list.append(Place(title: title, icon: "cloud", url: od))
        }
        if let ic = iCloud { list.append(Place(title: "iCloud Drive", icon: "icloud", url: ic)) }
        list.append(Place(title: "Pictures", icon: "photo.on.rectangle", url: home.appendingPathComponent("Pictures")))
        list.append(Place(title: "Applications", icon: "square.grid.2x2", url: URL(fileURLWithPath: "/Applications")))
        return list
    }

    static func volumes() -> [Place] {
        let urls = FileManager.default.mountedVolumeURLs(includingResourceValuesForKeys: [.volumeNameKey, .volumeIsInternalKey],
                                                         options: [.skipHiddenVolumes]) ?? []
        return urls.compactMap { u in
            guard u.path != "/" else { return nil }
            let name = (try? u.resourceValues(forKeys: [.volumeNameKey]).volumeName) ?? u.lastPathComponent
            return Place(title: name, icon: "externaldrive", url: u)
        }
    }

    /// Breadcrumb roots: the path is shown from the nearest of these.
    static func crumbRoot(for url: URL) -> (URL, String, String) {
        let p = url.standardizedFileURL.path
        if let od = oneDrive, p.hasPrefix(od.path) { return (od, "OneDrive", "cloud") }
        if let ic = iCloud, p.hasPrefix(ic.path) { return (ic, "iCloud Drive", "icloud") }
        if p.hasPrefix(home.path) { return (home, "Home", "house") }
        if p.hasPrefix("/Volumes/") {
            let comps = url.pathComponents
            if comps.count >= 3 {
                let v = URL(fileURLWithPath: "/Volumes/" + comps[2])
                return (v, comps[2], "externaldrive")
            }
        }
        return (URL(fileURLWithPath: "/"), "Mac", "desktopcomputer")
    }
}
