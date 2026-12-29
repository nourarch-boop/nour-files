import SwiftUI
import AppKit

// MARK: - Eject a USB stick or another drive safely (right-click on it in the sidebar)
//
// The same safe way as Finder, never by force: everything is written first, then all parts of the drive go together.
// Nour Files leaves the drive on both sides before that, and goes back when the drive could not be ejected.

struct Toast: Equatable { let id = UUID(); let text: String; var bad = false }

extension AppModel {
    /// USB sticks, external disks, disk images and network drives; never the Mac's own disk.
    static func canEject(_ url: URL) -> Bool {
        guard url.path != "/", let v = try? url.resourceValues(forKeys: [.volumeIsEjectableKey, .volumeIsRemovableKey, .volumeIsInternalKey, .volumeIsLocalKey, .volumeIsRootFileSystemKey]),
              v.volumeIsRootFileSystem != true else { return false }
        return v.volumeIsEjectable == true || v.volumeIsRemovable == true || v.volumeIsInternal == false || v.volumeIsLocal == false
    }

    func eject(_ drive: Locations.Place) {
        let main = host ?? self
        guard main.ejecting == nil else { return }
        let root = drive.url.standardizedFileURL.path
        func on(_ u: URL) -> Bool { let p = u.standardizedFileURL.path; return p == root || p.hasPrefix(root + "/") }
        if main.copies.contains(where: { ($0.phase == .counting || $0.phase == .copying) && (on($0.dest) || $0.sources.contains(where: on)) }) {
            main.say("“\(drive.title)” is still copying. Eject it when the copy is finished.", bad: true)
            return
        }
        main.ejecting = drive.title
        main.status = "Ejecting “\(drive.title)”…"
        // let go of every file and folder on it
        var was: [(AppModel, URL)] = []
        for side in [main, main.pane].compactMap({ $0 }) {
            if side.selection.contains(where: on) { side.selection = [] }
            if side.pdfCache.map({ on($0.url) }) == true { side.pdfCache = nil }
            if on(side.currentFolder) {
                was.append((side, side.currentFolder))
                let page = side.workspace
                side.go(to: Locations.home, record: false)
                if page == .favorites { side.workspace = .favorites }
            }
        }
        main.previewExpanded = false

        func attempt(_ left: Int) {
            FileManager.default.unmountVolume(at: drive.url, options: [.allPartitionsAndEjectDisk, .withoutUI]) { error in
                DispatchQueue.main.async {
                    guard let error = error as NSError? else {
                        main.refreshDrives()
                        main.ejecting = nil
                        main.say("“\(drive.title)” is ejected. You can take it out now.")
                        return
                    }
                    if left > 0 {          // a preview or thumbnail may need a moment to let go
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { attempt(left - 1) }
                        return
                    }
                    main.ejecting = nil
                    for (side, folder) in was where side.currentFolder == Locations.home.standardizedFileURL { side.go(to: folder, record: false) }
                    let pid = error.userInfo[NSFileManagerUnmountDissentingProcessIdentifierErrorKey] as? Int
                    let app = pid.flatMap { NSRunningApplication(processIdentifier: pid_t($0))?.localizedName }
                    main.say("“\(drive.title)” is not ejected: " + (app.map { "\($0) still has something open on it." } ?? "a file on it is still open.") + " Close it, then eject again.", bad: true)
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { attempt(3) }
    }

    /// A clear message near the bottom of the window for a few seconds, also in the status line.
    func say(_ text: String, bad: Bool = false) {
        let main = host ?? self
        main.status = text
        let t = Toast(text: text, bad: bad)
        withAnimation(.easeOut(duration: 0.2)) { main.toast = t }
        if options.testWindow { print("SAY \(text)"); fflush(stdout) }
        DispatchQueue.main.asyncAfter(deadline: .now() + (bad ? 8 : 5)) {
            if main.toast == t { withAnimation(.easeIn(duration: 0.3)) { main.toast = nil } }
        }
    }
}

struct ToastLayer: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        if let t = m.toast {
            HStack(spacing: 9) {
                Image(systemName: t.bad ? "exclamationmark.triangle" : "checkmark.circle").font(.system(size: 13, weight: .semibold))
                Text(t.text).font(NFont.ui(13)).fixedSize(horizontal: false, vertical: true)
            }
            .foregroundStyle(.white)
            .padding(.horizontal, 18).padding(.vertical, 10)
            .background(Capsule().fill(Color(hex: 0x2A2A2A).opacity(0.95)))
            .overlay(Capsule().strokeBorder(.white.opacity(m.p.dark ? 0.14 : 0), lineWidth: 1))
            .frame(maxWidth: 640)
            .onTapGesture { m.toast = nil }
            .padding(.bottom, 100)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
            .transition(.opacity)
        }
    }
}
