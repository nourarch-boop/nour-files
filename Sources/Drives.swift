import AppKit

// MARK: - Drives appear and go by themselves
//
// macOS tells the app when a USB stick, disk or network drive is connected, renamed or removed. The sidebar list then
// follows at once, the new drive is scrolled into view, and a side that was showing a removed drive goes Home.

extension AppModel {
    func watchDrives() {
        let nc = NSWorkspace.shared.notificationCenter
        for name in [NSWorkspace.didMountNotification, NSWorkspace.didUnmountNotification, NSWorkspace.didRenameVolumeNotification] {
            nc.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.refreshDrives()
                // some sticks get their name a moment later
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self?.refreshDrives() }
            }
        }
    }

    func refreshDrives() {
        let now = Locations.volumes(), before = drives
        guard now.map(\.url) != before.map(\.url) || now.map(\.title) != before.map(\.title) else { return }
        let added = now.filter { n in !before.contains { $0.url == n.url } }
        let gone = before.filter { b in !now.contains { $0.url == b.url } }
        for side in [self, pane].compactMap({ $0 }) {
            side.drives = now
            if let d = added.last { side.newDrive = d.id }
            if gone.contains(where: { side.currentFolder.path == $0.url.path || side.currentFolder.path.hasPrefix($0.url.path + "/") }) {
                side.leaveRemovedDrive()
            }
        }
        recomputeFavorites()      // favorites on that drive come back, or show as missing
        if let d = added.last { status = "“\(d.title)” connected · it is under Drives in the sidebar" }
        else if let d = gone.last { status = "“\(d.title)” was removed" }
        if options.testWindow { print("DRIVES \(now.map(\.title)) at \(active.currentFolder.path)"); fflush(stdout) }
    }

    private func leaveRemovedDrive() {
        // a renamed drive or a page you were not on: do not leave the Favorites page
        let page = workspace
        go(to: Locations.home, record: false)
        if page == .favorites { workspace = .favorites }
    }
}
