import SwiftUI
import AppKit

// MARK: - Set as Desktop Wallpaper

extension AppModel {
    static let wallpaperExts: Set<String> = ["jpg", "jpeg", "png", "heic", "heif", "tif", "tiff", "gif", "bmp", "webp", "jp2"]

    func canSetWallpaper(_ url: URL) -> Bool {
        !isDirectory(url) && Self.wallpaperExts.contains(url.pathExtension.lowercased())
    }

    /// Puts the photo on every screen, filling it. Nour Files first keeps its own copy (in its Wallpapers folder),
    /// so moving, renaming or deleting the original later never blanks the desktop.
    /// `apply: false` (tests) makes the copy and stops there, leaving the real desktop alone.
    func setWallpaper(_ url: URL, apply: Bool = true) {
        guard canSetWallpaper(url) else { status = "Desktop wallpaper needs a photo (JPEG, PNG, HEIC…)"; return }
        let folder = store.dir.appendingPathComponent("Wallpapers", isDirectory: true)
        let name = url.lastPathComponent
        status = "Setting “\(name)” as the desktop wallpaper…"
        working += 1
        DispatchQueue.global(qos: .userInitiated).async {
            let fm = FileManager.default
            let f = DateFormatter()
            f.dateFormat = "yyyy.MM.dd_HH.mm.ss"
            // a new file name each time: macOS only redraws the desktop when the picture's address changes
            let target = folder.appendingPathComponent("\(f.string(from: Date())) \(name)")
            var failure: String?
            do {
                try fm.createDirectory(at: folder, withIntermediateDirectories: true)
                if fm.fileExists(atPath: target.path) { try fm.removeItem(at: target) }
                try fm.copyItem(at: url, to: target)
            } catch {
                failure = (error as NSError).localizedDescription
            }
            DispatchQueue.main.async {
                self.working = max(0, self.working - 1)
                if let failure { self.status = "Could not set the wallpaper: \(failure)"; return }
                guard apply else {
                    self.status = "Wallpaper copy ready (test, desktop untouched): \(target.lastPathComponent)"
                    print("WALLPAPER-TEST \(target.path)")
                    return
                }
                let options: [NSWorkspace.DesktopImageOptionKey: Any] = [
                    .imageScaling: NSImageScaling.scaleProportionallyUpOrDown.rawValue,
                    .allowClipping: true,
                ]
                var done = 0
                var lastError: String?
                for screen in NSScreen.screens {
                    do {
                        try NSWorkspace.shared.setDesktopImageURL(target, for: screen, options: options)
                        done += 1
                    } catch {
                        lastError = (error as NSError).localizedDescription
                    }
                }
                guard done > 0 else {
                    self.status = "Could not set the wallpaper: \(lastError ?? "macOS said no")"
                    return
                }
                // older copies made by Nour Files are no longer shown anywhere
                for old in (try? fm.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [] where old != target {
                    try? fm.removeItem(at: old)
                }
                self.status = done == 1 ? "“\(name)” is now your desktop wallpaper"
                                        : "“\(name)” is now your desktop wallpaper on all \(done) screens"
            }
        }
    }
}

// MARK: - Right-click on the preview

/// The menu for the big picture in the preview panel (and its enlarged view).
struct PreviewMenu: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    let isCurrentFolder: Bool

    var body: some View {
        if item.isFolder {
            if !isCurrentFolder { Button("Open") { m.openItem(item.url) } }
            Button("Open in New Tab") { m.newTab(at: item.url) }
            Button("Color…") { m.dialog = .folderColor([item.url]) }
        } else {
            Button("Open") { m.openItem(item.url) }
            Button("Open With…") { m.dialog = .openWith([item.url]) }
        }
        if m.canSetWallpaper(item.url) {
            Divider()
            Button("Set as Desktop Wallpaper") { m.setWallpaper(item.url) }
        }
        OneDriveMenu(url: item.url)
        Divider()
        if !isCurrentFolder {
            Button("Quick Look") { if !m.selection.contains(item.url) { m.selection = [item.url] }; m.quickLook() }
            Button(m.previewExpanded ? "Smaller" : "Enlarge") { m.toggleExpanded() }
            Button("Copy") { if !m.selection.contains(item.url) { m.selection = [item.url] }; m.copySelectionToPasteboard() }
        }
        Button("Copy Path") { m.copyPaths([item.url]) }
        Divider()
        if m.isFavorite(item.url) {
            Button("Remove from Favorites") { m.removeFavorites([item.url]) }
        } else {
            Button("Add to Favorites") { m.addFavorites([item.url]) }
        }
        Button("Reveal in Finder") { m.revealInFinder([item.url]) }
        PropertiesMenuItem(urls: [item.url])
    }
}
