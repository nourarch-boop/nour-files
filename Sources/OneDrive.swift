import SwiftUI
import AppKit
import ApplicationServices

// MARK: - OneDrive actions (Share, Copy Link, View Online…) for files and folders inside OneDrive
//
// macOS lets only Finder run OneDrive's own actions (they belong to OneDrive's File Provider extension).
// So Nour Files asks Finder to do it: it shows the item in Finder, opens Finder's right-click menu on it and
// presses OneDrive's item there; OneDrive's real window (Share, Version History…) then appears.
// This uses macOS Accessibility, which the person allows once in System Settings ▸ Privacy & Security.

enum OneDriveAction: String, CaseIterable, Identifiable {
    case share = "Share"
    case copyLink = "Copy Link"
    case viewOnline = "View Online"
    case versions = "Version History"
    case keep = "Always Keep on This Device"
    case free = "Free Up Space"

    var id: String { rawValue }
    var menuTitle: String { self == .share ? "Share…" : rawValue }
}

extension AppModel {
    /// Inside a OneDrive folder (~/Library/CloudStorage/OneDrive…)?
    func isInOneDrive(_ url: URL) -> Bool {
        let root = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/CloudStorage").path + "/"
        let p = url.standardizedFileURL.resolvingSymlinksInPath().path
        return p.hasPrefix(root) && p.dropFirst(root.count).hasPrefix("OneDrive")
    }

    func oneDrive(_ action: OneDriveAction, _ url: URL) {
        let prompt = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        guard AXIsProcessTrustedWithOptions(prompt) else {
            status = "OneDrive \(action.rawValue): allow Nour Files once in System Settings ▸ Privacy & Security ▸ Accessibility, then try again"
            if let settings = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility") {
                NSWorkspace.shared.open(settings)
            }
            return
        }
        status = "OneDrive: \(action.rawValue) for “\(url.lastPathComponent)”…"
        let before = OneDriveBridge.finderWindows()
        NSWorkspace.shared.activateFileViewerSelecting([url])
        let name = url.lastPathComponent
        OneDriveBridge.press(action, name: name, before: before, pressed: { [weak self] ok in
            DispatchQueue.main.async {
                guard let self else { return }
                if !ok {
                    self.status = "OneDrive didn't offer \(action.rawValue) here · the file is selected in Finder: right-click it ▸ \(action.rawValue)"
                } else if action.opensWindow {
                    self.status = "OneDrive: \(action.rawValue) — “\(name)” · the Finder window closes when you're done"
                } else {
                    self.status = "OneDrive: \(action.rawValue) — “\(name)”"
                }
            }
        }, finished: { [weak self] closed in
            DispatchQueue.main.async {
                guard let self else { return }
                if closed { self.status = "OneDrive: \(action.rawValue) done for “\(name)” · Finder window closed" }
                // back to Nour Files, unless you went on to another app meanwhile (the browser for View Online…)
                if NSWorkspace.shared.frontmostApplication?.bundleIdentifier == "com.apple.finder" {
                    NSApp.activate(ignoringOtherApps: true)
                }
            }
        })
    }
}

extension OneDriveAction {
    /// Share and Version History open OneDrive's own window: Finder closes after that window.
    var opensWindow: Bool { self == .share || self == .versions }
}

/// Talks to Finder through Accessibility: finds the selected item, opens its menu, presses the OneDrive item,
/// and afterwards closes the Finder window it opened (never a Finder window that was already open).
enum OneDriveBridge {
    static func finderWindows() -> [AXUIElement] {
        guard let finder = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.finder").first else { return [] }
        let app = AXUIElementCreateApplication(finder.processIdentifier)
        return value(app, kAXWindowsAttribute) ?? []
    }

    static func press(_ action: OneDriveAction, name: String, before: [AXUIElement], attempt: Int = 0,
                      pressed: @escaping (Bool) -> Void, finished: @escaping (Bool) -> Void) {
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + (attempt == 0 ? 0.6 : 0.3)) {
            guard let finder = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.finder").first else {
                pressed(false); return
            }
            let app = AXUIElementCreateApplication(finder.processIdentifier)
            AXUIElementSetMessagingTimeout(app, 2)
            guard let window: AXUIElement = value(app, kAXFocusedWindowAttribute),
                  let item = selectedItem(in: window, name: name) else {
                if attempt < 10 {
                    press(action, name: name, before: before, attempt: attempt + 1, pressed: pressed, finished: finished)
                } else { pressed(false) }
                return
            }
            let ours = !before.contains { CFEqual($0, window) }   // a window Finder opened just for this
            AXUIElementPerformAction(item, kAXShowMenuAction as CFString)
            var menuItem: AXUIElement?
            for _ in 0..<12 {
                usleep(150_000)
                if let found = findMenuItem(app, title: action.rawValue) { menuItem = found; break }
            }
            guard let menuItem else {
                if let menu = findMenu(app) { AXUIElementPerformAction(menu, kAXCancelAction as CFString) }
                pressed(false)
                return
            }
            AXUIElementPerformAction(menuItem, kAXPressAction as CFString)
            pressed(true)
            let ready = waitUntilDone(action, finderWindow: window, finderPID: finder.processIdentifier)
            var closed = false
            if ours && ready, let close: AXUIElement = value(window, kAXCloseButtonAttribute) {
                closed = AXUIElementPerformAction(close, kAXPressAction as CFString) == .success
            }
            finished(closed)
        }
    }

    /// Share / Version History: wait for OneDrive's window, then until it is closed (you shared, or cancelled).
    /// The other actions have no window: a moment is enough. Returns false when OneDrive's window never appeared,
    /// so the Finder window is left alone.
    private static func waitUntilDone(_ action: OneDriveAction, finderWindow: AXUIElement, finderPID: pid_t) -> Bool {
        guard action.opensWindow else {
            usleep(1_500_000)
            return true
        }
        let me = ProcessInfo.processInfo.processIdentifier
        var oneDriveWindow: AXUIElement?
        for _ in 0..<40 {                                    // up to 10 s for the window to appear
            usleep(250_000)
            if let sheets: [AXUIElement] = value(finderWindow, "AXSheets"), let sheet = sheets.first {
                oneDriveWindow = sheet; break
            }
            if let front = NSWorkspace.shared.frontmostApplication, front.processIdentifier != finderPID,
               front.processIdentifier != me {
                let other = AXUIElementCreateApplication(front.processIdentifier)
                if let w: AXUIElement = value(other, kAXFocusedWindowAttribute) { oneDriveWindow = w; break }
            }
        }
        guard let oneDriveWindow else { return false }
        for _ in 0..<2400 {                                  // up to 20 min while you share
            usleep(500_000)
            var role: CFTypeRef?
            if AXUIElementCopyAttributeValue(oneDriveWindow, kAXRoleAttribute as CFString, &role) == .invalidUIElement { break }
        }
        return true
    }

    private static func value<T>(_ el: AXUIElement, _ attr: String) -> T? {
        var v: CFTypeRef?
        guard AXUIElementCopyAttributeValue(el, attr as CFString, &v) == .success else { return nil }
        return v as? T
    }

    private static func children(_ el: AXUIElement) -> [AXUIElement] {
        value(el, kAXChildrenAttribute) ?? []
    }

    /// The selected row / icon in the Finder window (list, icon and column views), preferably the one named `name`.
    private static func selectedItem(in window: AXUIElement, name: String) -> AXUIElement? {
        var queue = [window]
        var seen = 0
        var fallback: AXUIElement?
        let roles: Set<String> = [kAXRowRole, kAXCellRole, kAXImageRole, kAXGroupRole, "AXOutlineRow"]
        while !queue.isEmpty && seen < 4000 {
            let el = queue.removeFirst()
            seen += 1
            if let selected: Bool = value(el, kAXSelectedAttribute), selected,
               let role: String = value(el, kAXRoleAttribute), roles.contains(role) {
                if text(of: el).contains(name) { return el }
                if fallback == nil { fallback = el }
            }
            queue.append(contentsOf: children(el))
        }
        return fallback
    }

    private static func text(of el: AXUIElement, depth: Int = 0) -> String {
        var parts: [String] = []
        for key in [kAXTitleAttribute, kAXValueAttribute, kAXDescriptionAttribute] {
            if let s: String = value(el, key) { parts.append(s) }
        }
        if depth < 3 { for c in children(el) { parts.append(text(of: c, depth: depth + 1)) } }
        return parts.joined(separator: " ")
    }

    private static func findMenu(_ app: AXUIElement) -> AXUIElement? {
        var queue = children(app)
        var seen = 0
        while !queue.isEmpty && seen < 200 {
            let el = queue.removeFirst()
            seen += 1
            if let role: String = value(el, kAXRoleAttribute), role == kAXMenuRole { return el }
            if let role: String = value(el, kAXRoleAttribute), role == kAXWindowRole { continue }
            queue.append(contentsOf: children(el))
        }
        return nil
    }

    private static func findMenuItem(_ app: AXUIElement, title: String) -> AXUIElement? {
        guard let menu = findMenu(app) else { return nil }
        for item in children(menu) {
            if let t: String = value(item, kAXTitleAttribute), t == title || t == title + "…" { return item }
        }
        return nil
    }
}

/// OneDrive's items straight in the right-click menu, like Finder (only for items inside OneDrive).
struct OneDriveMenu: View {
    @EnvironmentObject var m: AppModel
    let url: URL

    var body: some View {
        if m.isInOneDrive(url) {
            Divider()
            ForEach(OneDriveAction.allCases) { a in
                Button { m.oneDrive(a, url) } label: { Label(a.menuTitle, systemImage: a.icon) }
                if a == .versions { Divider() }
            }
            Divider()
        }
    }
}

extension OneDriveAction {
    var icon: String {
        switch self {
        case .share: return "person.crop.circle.badge.plus"
        case .copyLink: return "link"
        case .viewOnline: return "globe"
        case .versions: return "clock.arrow.circlepath"
        case .keep: return "icloud.and.arrow.down"
        case .free: return "icloud"
        }
    }
}
