import AppKit
import SwiftUI
import Quartz

/// The main window. It also drives the Quick Look panel (Space bar) and Edit > Copy / Paste of files.
final class NourWindow: NSWindow, QLPreviewPanelDataSource, QLPreviewPanelDelegate {
    weak var model: AppModel?
    private var qlURLs: [URL] = []

    /// "Fill": the window covers the screen around the menu bar and Dock (like the green button's
    /// Fill & Arrange ▸ Fill). Doing it again puts the window back where it was.
    private var frameBeforeFill: NSRect?

    func toggleFill() {
        if styleMask.contains(.fullScreen) { toggleFullScreen(nil); return }
        guard let screen = screen ?? NSScreen.main else { return }
        let target = screen.visibleFrame
        let filled = abs(frame.minX - target.minX) < 2 && abs(frame.minY - target.minY) < 2
            && abs(frame.width - target.width) < 2 && abs(frame.height - target.height) < 2
        if filled, let back = frameBeforeFill {
            setFrame(back, display: true, animate: true)
            frameBeforeFill = nil
        } else if !filled {
            frameBeforeFill = frame
            setFrame(target, display: true, animate: true)
        }
    }

    func applyTheme(_ p: Palette) {
        backgroundColor = p.nsBackground
        appearance = NSAppearance(named: p.dark ? .darkAqua : .aqua)
    }

    // Quick Look
    override func acceptsPreviewPanelControl(_ panel: QLPreviewPanel!) -> Bool { true }
    override func beginPreviewPanelControl(_ panel: QLPreviewPanel!) {
        panel.dataSource = self
        panel.delegate = self
    }
    override func endPreviewPanelControl(_ panel: QLPreviewPanel!) {
        panel.dataSource = nil
        panel.delegate = nil
    }
    func numberOfPreviewItems(in panel: QLPreviewPanel!) -> Int { qlURLs.count }
    func previewPanel(_ panel: QLPreviewPanel!, previewItemAt index: Int) -> QLPreviewItem! {
        qlURLs[index] as NSURL
    }
    func previewPanel(_ panel: QLPreviewPanel!, handle event: NSEvent!) -> Bool {
        guard event.type == .keyDown, let m = model?.active else { return false }
        switch event.keyCode {
        case 123: m.move(.left, extend: false); return true
        case 124: m.move(.right, extend: false); return true
        case 125: m.move(.down, extend: false); return true
        case 126: m.move(.up, extend: false); return true
        default: return false
        }
    }

    func toggleQuickLook(urls: [URL]) {
        qlURLs = urls
        if QLPreviewPanel.sharedPreviewPanelExists(), let p = QLPreviewPanel.shared(), p.isVisible {
            p.orderOut(nil)
        } else {
            QLPreviewPanel.shared()?.makeKeyAndOrderFront(nil)
            QLPreviewPanel.shared()?.reloadData()
        }
    }

    func refreshQuickLook(urls: [URL]) {
        qlURLs = urls
        if QLPreviewPanel.sharedPreviewPanelExists(), let p = QLPreviewPanel.shared(), p.isVisible {
            if urls.isEmpty { p.orderOut(nil) } else { p.reloadData() }
        }
    }

    // Edit menu, when no text field is being edited
    @objc func copy(_ sender: Any?) { model?.active.copySelectionToPasteboard() }
    @objc func cut(_ sender: Any?) { model?.active.cutSelection() }
    @objc func paste(_ sender: Any?) { model?.active.pasteFiles() }
    @objc override func selectAll(_ sender: Any?) { model?.active.selectAll() }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    var window: NourWindow!
    var model: AppModel!
    private var keyMonitor: Any?
    private var mouseMonitor: Any?
    private var handlers: [MenuHandler] = []

    func applicationDidFinishLaunching(_ notification: Notification) {
        let opts = LaunchOptions.parse(CommandLine.arguments)
        model = AppModel(options: opts)
        let size = opts.size ?? CGSize(width: 1480, height: 920)
        window = NourWindow(contentRect: NSRect(origin: .zero, size: size),
                            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                            backing: .buffered, defer: false)
        window.model = model
        model.window = window
        model.restoreSession()
        let keep = Timer(timeInterval: 3, repeats: true) { [weak self] _ in self?.model.keepSession() }
        keep.tolerance = 1
        RunLoop.main.add(keep, forMode: .common)
        window.title = "Nour Files"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isMovableByWindowBackground = false
        // An empty unified toolbar makes the title bar 52pt tall, so the window buttons
        // sit centred on the top row (workspace switch, search, card button).
        let tb = NSToolbar(identifier: "NourFilesToolbar")
        tb.showsBaselineSeparator = false
        window.toolbar = tb
        window.toolbarStyle = .unified
        window.titlebarSeparatorStyle = .none
        window.minSize = NSSize(width: 1040, height: 640)
        window.isReleasedWhenClosed = false
        window.applyTheme(model.p)
        let host = NSHostingView(rootView: RootView().environmentObject(model))
        window.contentView = host
        if opts.dataDir == nil && opts.size == nil {
            window.setFrameAutosaveName("NourFilesMain")
            if !window.setFrameUsingName("NourFilesMain") { window.center() }
        } else {
            window.center()
        }
        UserDefaults.standard.set(false, forKey: "NSFullScreenMenuItemEverywhere")   // we add our own menu item
        buildMenu()
        PropertiesMenu.install()
        NotificationCenter.default.addObserver(forName: NSWindow.didBecomeKeyNotification, object: window, queue: .main) { [weak self] _ in
            self?.model.cameHere = Date()
        }
        installKeyMonitor()
        NotificationCenter.default.addObserver(forName: NSWindow.didEnterFullScreenNotification, object: window, queue: .main) { [weak self] _ in
            self?.model.fullScreen = true
        }
        NotificationCenter.default.addObserver(forName: NSWindow.didExitFullScreenNotification, object: window, queue: .main) { [weak self] _ in
            self?.model.fullScreen = false
        }
        if opts.testWindow {
            // Test runs: only on the Mac's built-in screen, never the Dell, and never taking the keyboard.
            let builtIn = NSScreen.screens.first { s in
                let n = (s.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value ?? 0
                return CGDisplayIsBuiltin(n) != 0
            }
            if let area = builtIn?.visibleFrame {
                let w = min(window.frame.width, area.width), h = min(window.frame.height, area.height)
                window.setFrame(NSRect(x: area.minX, y: area.maxY - h, width: w, height: h), display: false)
            } else {
                // Lid closed: the test runs unseen, nothing shows on the other screen and clicks pass through.
                NSApp.setActivationPolicy(.accessory)
                window.alphaValue = 0
                window.ignoresMouseEvents = true
            }
            window.orderFrontRegardless()
        } else {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        }
        // Start with the file list in charge of the keyboard, not the search field.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.model.endEditing() }
        if opts.printWindow {
            print("WINDOW \(window.windowNumber)")
            fflush(stdout)
        }
        runTestSteps(opts)
        if opts.hitTest {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.reportHits() }
        }
    }

    /// Test aid: drive the same model calls that drags and keys use, then report.
    private func runTestSteps(_ o: LaunchOptions) {
        let m = model!
        if o.expand { DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { m.previewExpanded = true } }
        if o.pdfSteps > 0 {
            for i in 0..<o.pdfSteps {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.5 + Double(i) * 0.3) { m.pdfStep(1) }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 3.0 + Double(o.pdfSteps) * 0.3) {
                print("TEST pdf page \(m.pdfPage) of \(m.pdfPages)"); fflush(stdout)
            }
        }
        if o.splitTest { runSplitTest() }
        if o.featureTest { runFeatureTest() }
        if let name = o.ejectTest {        // a virtual drive made for the test
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                print("CAN", m.drives.map { "\($0.title)=\(AppModel.canEject($0.url))" }.sorted()); fflush(stdout)
                if let d = m.drives.first(where: { $0.title == name }) { m.eject(d) }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 9) { print("AT \(m.currentFolder.path)", "drives", m.drives.map(\.title)); fflush(stdout); NSApp.terminate(nil) }
        }
        if let step = o.sessionTest { runSessionTest(step) }
        if o.mediaTest {   // muted: play the selected clip with auto-play on; the next ones must follow by themselves
            MediaPlayer.muted = true
            MediaPlayer.autoplay = true
            for t in [2.0, 7.5, 12.5] {
                DispatchQueue.main.asyncAfter(deadline: .now() + t) {
                    let p = MediaPlayer.current
                    print(String(format: "TEST media at %.1f: %@ playing %@ time %.1f of %.1f", t, m.previewItem?.name ?? "-", "\(p?.playing ?? false)", p?.time ?? -1, p?.duration ?? -1)); fflush(stdout)
                }
            }
        }
        if o.fullPath { DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { m.fullPathShown = true } }
        if o.fill && !o.splitTest {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                self.window.toggleFill()
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) {
                    print("TEST fill: window \(self.window.frame) screen visible \(self.window.screen?.visibleFrame ?? .zero)")
                    self.window.toggleFill()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { print("TEST back: window \(self.window.frame)"); fflush(stdout) }
                }
            }
        }
        if !o.cut.isEmpty, let into = o.dropInto {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                let want = Set(o.cut.map { $0.resolvingSymlinksInPath().path })
                m.selection = Set(m.flat.filter { want.contains($0.url.resolvingSymlinksInPath().path) }.map(\.url))
                m.cutSelection()
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { print("TEST cut: \(m.status) | faded: \(m.selection.allSatisfy(m.isCut)) (\(m.selection.count))"); m.pasteFiles(into: into) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 4.5) { print("TEST paste after cut: \(m.status) | undo: \(m.undoStep?.label ?? "none")"); fflush(stdout) }
        }
        if !o.combine.isEmpty {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.combinePDF(o.combine, name: "Test Combined") }
            DispatchQueue.main.asyncAfter(deadline: .now() + 6.0) { print("TEST combine: \(m.status)"); fflush(stdout) }
        }
        if !o.compress.isEmpty {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.compress(o.compress) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 6.0) { print("TEST compress: \(m.status)"); fflush(stdout) }
        }
        if let src = o.pasteFrom {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.copyIn([src]) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 3.5) { print("TEST paste: \(m.status)"); fflush(stdout) }
        }
        if let src = o.moveFrom {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.dropFiles([src], into: m.currentFolder, copy: false, useDragging: false) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 3.5) { print("TEST move here: \(m.status)"); fflush(stdout) }
        }
        if !o.series.isEmpty {   // rename these in a series (tests); --undo-after puts the old names back
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                m.renameSeries(m.inListOrder(o.series), base: o.seriesName ?? m.suggestedSeriesName(o.series), start: o.seriesStart, pad: o.seriesPad)
                print("TEST series: \(m.status) | undo: \(m.undoStep?.label ?? "none")"); fflush(stdout)
            }
            if o.undoAfter {
                DispatchQueue.main.asyncAfter(deadline: .now() + 3.0) { m.undoLast(); print("TEST series undo: \(m.status)"); fflush(stdout) }
            }
        }
        if let t = o.typeTest {   // type these letters on the list (tests)
            for (i, ch) in t.enumerated() {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5 + Double(i) * 0.15) { m.typeFind(String(ch)) }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5 + Double(t.count) * 0.15 + 0.3) {
                print("TEST type \(t): selected \(m.selection.map(\.lastPathComponent)) | matches \(m.typeMatches.map(\.lastPathComponent))")
                fflush(stdout)
            }
            if o.typeStep > 0 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5 + Double(t.count) * 0.15 + 0.5) {
                    for _ in 0..<o.typeStep { m.typeFindStep(1) }
                    print("TEST type step \(o.typeStep): selected \(m.selection.map(\.lastPathComponent))"); fflush(stdout)
                }
            }
        }
        if o.lagProbe {   // how late the main thread answers while searches run (typing must stay smooth)
            var expected = Date().addingTimeInterval(0.02), worst = 0.0, ticks = 0, worstAt = Date()
            var slow: [String] = []
            let t = Timer(timeInterval: 0.02, repeats: true) { _ in
                let late = Date().timeIntervalSince(expected)
                if late > worst { worst = late; worstAt = Date() }
                if late > 0.06 { slow.append(String(format: "%.0fms@%.2f", late * 1000, Date().timeIntervalSince(m.launched))) }
                ticks += 1
                expected = Date().addingTimeInterval(0.02)
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { expected = Date().addingTimeInterval(0.02); RunLoop.main.add(t, forMode: .common); worst = 0; ticks = 0 }
            DispatchQueue.main.asyncAfter(deadline: .now() + 11.5) {
                t.invalidate()
                print(String(format: "TEST main thread: worst delay %.0f ms over %d ticks (at %.2f s)", worst * 1000, ticks, worstAt.timeIntervalSince(m.launched)))
                print("TEST slow frames: \(slow.joined(separator: " "))"); fflush(stdout)
            }
        }
        if !o.guideScript.isEmpty {
            // Sub folder guide test: one action every 1.5 s, the same calls the mouse and keys make.
            // row / row2 = click the 1st / 2nd suggestion (straight there), step = the first name on its path, up, back,
            // esc = press Escape, type:<words> = type in the search box, clear = the search box's ×, tab = new tab,
            // open:<name> = open that folder of the list yourself, keys:<word> = type it letter by letter,
            // click:x:y = a real mouse click at that point of the window.
            for (i, step) in o.guideScript.enumerated() {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.5 + Double(i) * 1.5) {
                    print("TEST guide step \(i + 1): \(step)"); fflush(stdout)
                    let rows = m.guide?.rows ?? []
                    switch step {
                    case "row": if let r = rows.first { m.guideGo(r) } else { print("TEST   nothing to click") }
                    case "row2": if rows.count > 1 { m.guideGo(rows[1]) } else { print("TEST   no second row") }
                    case "step": if let r = rows.first { m.guideStep(r, 0) } else { print("TEST   nothing to click") }
                    case "up": m.goUp()
                    case "back": m.goBack()
                    case "clear": m.clearSearch()
                    case "tab": m.newTab()
                    case "esc":
                        print("TEST   app active \(NSApp.isActive), window key \(self.window.isKeyWindow)")
                        if let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                    windowNumber: self.window.windowNumber, context: nil, characters: "\u{1b}",
                                                    charactersIgnoringModifiers: "\u{1b}", isARepeat: false, keyCode: 53) {
                            NSApp.postEvent(e, atStart: false)
                        }
                    default:
                        if step.hasPrefix("type:") { m.searchText = String(step.dropFirst(5)) }
                        if step.hasPrefix("keys:") {   // type letter by letter, 0.3 s apart (each one starts a new search)
                            for (n, _) in step.dropFirst(5).enumerated() {
                                DispatchQueue.main.asyncAfter(deadline: .now() + Double(n) * 0.3) {
                                    m.searchText = String(step.dropFirst(5).prefix(n + 1))
                                    if o.lagProbe { print(String(format: "TEST typed “%@” at %.2f", m.searchText, Date().timeIntervalSince(m.launched))) }
                                }
                            }
                        }
                        if step.hasPrefix("click:") {   // a real mouse click at x:y (points from the window's top left)
                            let n = step.dropFirst(6).split(separator: ":").compactMap { Double($0) }
                            if n.count == 2 {
                                let h = self.window.contentView?.bounds.height ?? 0
                                let at = NSPoint(x: n[0], y: h - n[1])
                                for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                                    if let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                                  windowNumber: self.window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) {
                                        self.window.sendEvent(e)
                                    }
                                }
                            }
                        }
                        if step.hasPrefix("open:") { m.go(to: m.currentFolder.appendingPathComponent(String(step.dropFirst(5)))) }   // double-click a folder
                    }
                }
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.5 + Double(i) * 1.5 + 1.1) {
                    m.printGuide("after step \(i + 1)")
                    print("TEST   folder \(m.currentFolder.lastPathComponent) | search “\(m.searchText)” | selected \(m.orderedSelection.map(\.lastPathComponent)) | status \(m.status)")
                    fflush(stdout)
                }
            }
        }
        if let w = o.wallpaperTest {   // makes the wallpaper copy only; the real desktop is left alone
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.setWallpaper(w, apply: false) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 4.0) { print("TEST wallpaper: \(m.status)"); fflush(stdout) }
        }
        if let z = o.unzip {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.unzip([z]) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 5.0) { print("TEST unzip: \(m.status)"); fflush(stdout) }
        }
        if let src = o.dropSource, let dest = o.dropInto, o.cut.isEmpty {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { m.dropFiles([src], into: dest) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 3.0) {
                print("TEST after drop: \(m.status) | undo: \(m.undoStep?.label ?? "none")"); fflush(stdout)
                if o.undoAfter { m.undoLast() }
            }
            if o.undoAfter {
                DispatchQueue.main.asyncAfter(deadline: .now() + 4.5) { print("TEST after undo: \(m.status)"); fflush(stdout) }
            }
        }
    }

    /// Test aid: Split View through the same calls the mouse and keys make. Needs --open <A> --into <B>.
    private func runSplitTest() {
        let m = model!, o = m.options
        guard let b = o.dropInto?.standardizedFileURL else { return }
        let a = m.currentFolder
        func ok(_ c: Bool, _ t: String) { print("\(c ? "PASS" : "FAIL")  \(t)"); fflush(stdout) }
        func at(_ s: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: f) }
        func click(_ x: CGFloat, _ y: CGFloat) {
            let h = window.contentView!.bounds.height
            for t in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                if let e = NSEvent.mouseEvent(with: t, location: NSPoint(x: x, y: h - y), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                              windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) { 
                    if window.ignoresMouseEvents {      // unseen window (lid closed): macOS drops posted clicks, so hand them over
                        if t == .leftMouseDown { clicked(e) }
                        window.sendEvent(e)
                    } else { NSApp.postEvent(e, atStart: false) }
                }
            }
        }
        // Favorites with Split View: real clicks on the Left / Right switch and on the first favorite in the sidebar
        func shot(_ name: String) {      // NF_SHOTS=<folder>: pictures drawn by the app itself, works with the window unseen
            guard let dir = ProcessInfo.processInfo.environment["NF_SHOTS"], let v = window.contentView,
                  let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return }
            v.cacheDisplay(in: v.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir + "/\(name).png"))
        }
        func backspace(repeated: Bool = false) {
            guard let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                           windowNumber: window.windowNumber, context: nil, characters: "\u{7f}", charactersIgnoringModifiers: "\u{7f}",
                                           isARepeat: repeated, keyCode: 51) else { return }
            if let left = keyDown(e) { window.sendEvent(left) }
        }
        func backspaceTest() {
            let r = m.pane!, sub = b, fav = a.deletingLastPathComponent()
            r.go(to: sub); let leftAt = m.currentFolder
            backspace(); ok(r.currentFolder.path == fav.path && m.currentFolder == leftAt, "Backspace goes back on the right, the left stays")
            m.useSide(right: false)
            m.go(to: a); m.go(to: b); let rightAt = r.currentFolder
            backspace(repeated: true); ok(m.currentFolder == b, "holding Backspace does not run through the folders")
            backspace(); ok(m.currentFolder == a && r.currentFolder == rightAt, "Backspace goes back on the left, the right stays")
            m.typeFind("n"); m.typeFind("o"); backspace()
            ok(m.typeText == "n" && m.currentFolder == a, "while a name is being typed it removes a letter"); m.typeFindClose()
            m.setWorkspace(.favorites); backspace(); ok(m.workspace == .browse && m.currentFolder == a, "on the Favorites page it returns to the folder")
            m.searchText = "note"; backspace(); ok(!m.isSearchActive && m.currentFolder == a, "from search results it returns to the folder")
        }
        func sidebarTest() {
            let r = m.pane!, top = m.frames.left.minY
            let fav = a.deletingLastPathComponent()
            m.removeFavorites(m.favorites.map(\.url)); m.addFavorites([fav])
            click(m.frames.right.midX, m.frames.right.midY + 120)
            at(0.6) {
                click(100, top + 84)
                at(0.8) {
                    ok(r.currentFolder.path == fav.path && m.currentFolder == a, "right side active: a favorite opens on the right, the left stays")
                    ok(m.active === r, "the right side stays active")
                    shot("right")
                    r.goBack(); ok(r.currentFolder == b, "Back on the right returns")
                    click(142, top + 28)
                    at(0.6) {
                        ok(m.active === m, "the switch chooses Left")
                        click(100, top + 84)
                        at(0.8) {
                            ok(m.currentFolder.path == fav.path && r.currentFolder == b, "left side active: it opens on the left, the right stays")
                            shot("left")
                            click(210, top + 28)
                            at(0.6) {
                                ok(m.active === r, "the switch chooses Right")
                                m.toggleSplit(); m.openOnRight(fav)
                                ok(m.sideBySide && m.active === r && r.currentFolder.path == fav.path, "Open on the Right Side starts Split View")
                                backspaceTest()
                                m.focusSearchToken += 1
                                at(0.5) {
                                    ok((self.window.firstResponder as? NSTextView)?.isEditable == true, "the search box has the keys")
                                    click(m.frames.right.midX, m.frames.right.midY + 120)
                                    at(0.5) {
                                        ok(!(self.window.firstResponder is NSTextView) && m.active === m.pane, "a click in the list takes them back")
                                        print("SPLIT-DONE"); fflush(stdout)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        at(1.5) { m.dialog = nil; m.toggleSplit(); m.pane!.go(to: b) }
        at(2.7) {
            let r = m.pane!
            ok(m.splitView && r.currentFolder == b && m.currentFolder == a, "two folders side by side")
            click(m.frames.right.midX, m.frames.right.midY + 120)
        }
        at(3.2) {
            let r = m.pane!
            ok(m.paneActive && m.active === r, "a click on the right side makes it the active one")
            if let f = r.flat.first(where: { !$0.isFolder }) { r.selectAndShow(f.url); ok(m.active.previewItem?.url == f.url, "the preview follows the right side") }
            click(m.frames.left.midX, m.frames.left.midY + 120)
        }
        at(3.8) {
            let r = m.pane!
            ok(m.active === m, "a click on the left side makes it active again")
            m.setSort(.size); ok(r.settings.sortKey == .size, "sorting is the same on both sides"); m.setSort(.name)
            let own = r.settings.iconSize; m.settings.iconSize = own + 20; ok(r.settings.iconSize == own, "each side keeps its own size"); m.settings.iconSize = own
            guard let f = m.flat.first(where: { !$0.isFolder }) else { return }
            m.selectAndShow(f.url); m.cutSelection()
            ok(r.isCut(f.url) && r.cutPending, "a cut on the left is known on the right")
            r.pasteFiles()
            at(1.2) {
                ok(r.flat.contains { $0.name == f.name } && !m.flat.contains { $0.name == f.name }, "cut left, paste right moves it, both lists refresh")
                ok(m.undoStep != nil, "Undo is offered"); m.undoLast()
                at(1.2) {
                    ok(m.flat.contains { $0.name == f.name } && !r.flat.contains { $0.name == f.name }, "Undo puts it back")
                    r.addFavorites([b]); ok(m.isFavorite(b) && m.favEntries.count == 1, "a favorite added on the right shows everywhere")
                    m.setFolderColor("#E11D48", for: [b]); ok(r.folderColorHex(b) == "#E11D48", "folder colours are shared")
                    let moved = b.deletingLastPathComponent().appendingPathComponent(b.lastPathComponent + " renamed")
                    m.rename(b, to: moved.lastPathComponent)
                    at(0.9) {
                        ok(r.currentFolder.path == moved.path, "renaming the right side's folder keeps it open")
                        m.rename(moved, to: b.lastPathComponent)
                        at(0.9) {
                            r.goUp(); ok(r.currentFolder.path == b.deletingLastPathComponent().path, "Up"); r.goBack(); ok(r.currentFolder.path == b.path, "Back")
                            m.removeFavorites([b]); ok(!r.isFavorite(b), "favorite removed on both")
                            if o.fill { m.toggleSplit(); ok(!m.splitView && m.active === m, "Split View closes") }
                            r.setFolderColor(nil, for: [b])
                            if !o.fill { sidebarTest(); return }
                            print("SPLIT-DONE"); fflush(stdout)
                        }
                    }
                }
            }
        }
    }

    /// Test aid: which view would receive a click at a few points of the top row.
    private func reportHits() {
        guard let frameView = window.contentView?.superview else { return }
        let h = window.frame.height, w = window.frame.width
        let points: [(String, CGFloat, CGFloat)] = [("switch Browse", 215, 26), ("switch top edge", 215, 10), ("empty top row", 700, 26),
                                                    ("search field", w - 450, 26), ("card button", w - 90, 26), ("toolbar bar", 300, 86)]
        for (name, x, y) in points {
            let v = frameView.hitTest(NSPoint(x: x, y: h - y))
            var chain: [String] = []
            var cur: NSView? = v
            while let c = cur, chain.count < 4 { chain.append(String(describing: type(of: c))); cur = c.superview }
            print("HIT \(name): \(chain.joined(separator: " < "))")
        }
        fflush(stdout)
    }

    func applicationWillTerminate(_ notification: Notification) {
        model.keepSession()
        model.store.save(model.settings)     // keep the last few changes (they are saved with a short delay)
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard model.stillCopying, !model.options.testWindow else { return .terminateNow }
        let a = NSAlert()
        a.messageText = "Files are still being copied"
        a.informativeText = "If you quit now, the copy stops and the item being copied is left incomplete."
        a.addButton(withTitle: "Keep Copying")
        a.addButton(withTitle: "Quit Anyway")
        return a.runModal() == .alertFirstButtonReturn ? .terminateCancel : .terminateNow
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    // MARK: Keyboard

    private func installKeyMonitor() {
        mouseMonitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] e in
            self?.clicked(e)
            return e
        }
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] e in self.map { $0.keyDown(e) } ?? e }
    }

    func clicked(_ e: NSEvent) {
        if e.window === window, let v = window.contentView {
            let at = CGPoint(x: e.locationInWindow.x, y: v.bounds.height - e.locationInWindow.y)
            self.model.mouseDown(at: at)
            // A click in the panels leaves the search or path box, so the keys (Backspace, arrows, letters) work on the list.
            if at.y > 52, self.window.firstResponder is NSTextView, self.model.active.dialog == nil, !self.isTextBox(v, e) {
                DispatchQueue.main.async { self.model.endEditing() }
            }
        }
    }

    private func isTextBox(_ root: NSView, _ e: NSEvent) -> Bool {
        var v = (root.superview ?? root).hitTest(e.locationInWindow)
        while let c = v { if c is NSTextField || c is NSTextView { return true }; v = c.superview }
        return false
    }

    /// Every key in the main window comes through here first; nil = handled.
    func keyDown(_ e: NSEvent) -> NSEvent? {
        guard let main = model, e.window === self.window else { return e }
        let m = main.active       // Split View: the keys work on the side you clicked last
        let flags = e.modifierFlags.intersection(.deviceIndependentFlagsMask)
        if m.dialog != nil {
            if e.keyCode == 53 { m.dialog = nil; return nil }
            return e
        }
        if main.openMenu != nil && e.keyCode == 53 { main.openMenu = nil; return nil }
        // Page Up / Page Down turn the pages of the PDF in the preview, wherever the focus is.
        if (e.keyCode == 121 || e.keyCode == 116) && m.pdfView != nil && !flags.contains(.command) {
            m.pdfStep(e.keyCode == 121 ? 1 : -1)
            return nil
        }
        let editing = (self.window.firstResponder as? NSTextView)?.isEditable == true     // typing in a text box
        if editing {
            if m.renaming != nil { return e }                        // a name in the list: the field has every key
            // Down arrow or Return in the search field moves into the results.
            if (e.keyCode == 125 || e.keyCode == 36) && m.isSearchActive && flags.isDisjoint(with: [.command, .option, .control]) {
                self.window.makeFirstResponder(self.window.contentView)
                if m.selection.isEmpty { m.move(.down, extend: false) }
                return nil
            }
            if e.keyCode == 53 && m.guide?.visible == true { m.guideClose(); return nil }      // Esc closes the sub folder guide first
            if e.keyCode == 53 && m.isSearchActive { m.clearSearch(); self.window.makeFirstResponder(self.window.contentView); return nil }
            return e
        }
        if flags.contains(.command) || flags.contains(.control) { return e }
        let shift = flags.contains(.shift)
        // Type to find: letters typed on the list pick matching files in this folder (TypeFind.swift).
        let typing = !m.typeText.isEmpty
        if typing {
            switch e.keyCode {
            case 51: m.typeFindBackspace(); return nil                 // delete
            case 53: m.typeFindClose(); return nil                     // esc
            case 125: m.typeFindStep(1); return nil                    // down
            case 126: m.typeFindStep(-1); return nil                   // up
            case 48: m.typeFindStep(shift ? -1 : 1); return nil        // tab
            case 36, 76: m.typeFindClose(); m.openSelection(); return nil
            case 123, 124, 115, 119: m.typeFindClose()                 // left / right / home / end: back to normal
            default: break
            }
        }
        if !flags.contains(.option), m.dialog == nil, let chars = e.characters, chars.count == 1,
           let scalar = chars.unicodeScalars.first, scalar.value >= 33 || (scalar.value == 32 && typing),
           scalar.value != 127, !(0xF700...0xF8FF).contains(scalar.value),
           !CharacterSet.controlCharacters.contains(scalar) {
            m.typeFind(chars)
            return nil
        }
        switch e.keyCode {
        case 51:                                                   // backspace: back, on the side you are in
            if !e.isARepeat { m.stepBack() }                       // holding it down goes back once
            return nil
        case 49: m.quickLook(); return nil                       // space
        case 126: m.move(.up, extend: shift); return nil
        case 125: m.move(.down, extend: shift); return nil
        case 123: m.move(.left, extend: shift); return nil
        case 124: m.move(.right, extend: shift); return nil
        case 115: m.move(.home, extend: shift); return nil
        case 119: m.move(.end, extend: shift); return nil
        case 36, 76: m.openSelection(); return nil               // return / enter
        case 53:                                                   // esc
            if m.guide?.visible == true { m.guideClose() }
            else if m.cutPending { m.cancelCut() }
            else if m.previewExpanded { m.previewExpanded = false }
            else if m.isSearchActive { m.clearSearch() } else { m.clearSelection() }
            return nil
        default: return e
        }
    }

    // MARK: Menus

    private func item(_ title: String, _ key: String = "", _ mods: NSEvent.ModifierFlags = [.command],
                      enabled: (() -> Bool)? = nil, checked: (() -> Bool)? = nil, _ action: @escaping () -> Void) -> NSMenuItem {
        let h = MenuHandler(action: action, enabled: enabled, checked: checked)
        handlers.append(h)
        let it = NSMenuItem(title: title, action: #selector(MenuHandler.run(_:)), keyEquivalent: key)
        it.keyEquivalentModifierMask = mods
        it.target = h
        return it
    }

    private func buildMenu() {
        let main = NSMenu()
        let h = model!                       // the window's own things: tabs, search box, theme
        var m: AppModel { h.active }         // Split View: the side you clicked last

        // App
        let appItem = NSMenuItem(); main.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(item("About Nour Files", "") { m.dialog = .about })
        appMenu.addItem(.separator())
        appMenu.addItem(NSMenuItem(title: "Hide Nour Files", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h"))
        let others = NSMenuItem(title: "Hide Others", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        others.keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(others)
        appMenu.addItem(.separator())
        appMenu.addItem(NSMenuItem(title: "Quit Nour Files", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        appItem.submenu = appMenu

        // File
        let fileMenu = NSMenu(title: "File")
        fileMenu.addItem(item("New Tab", "t") { m.newTab() })
        fileMenu.addItem(item("Open in New Tab", "", enabled: { m.orderedSelection.count == 1 && m.isDirectory(m.orderedSelection[0]) }) {
            if let u = m.orderedSelection.first { m.newTab(at: u) } })
        fileMenu.addItem(item("New Folder…", "n", [.command, .shift], enabled: { m.workspace == .browse }) { m.dialog = .newFolder })
        fileMenu.addItem(item("Open", "o", enabled: { !m.selection.isEmpty }) { m.openSelection() })
        fileMenu.addItem(item("Open With…", "o", [.command, .option], enabled: { m.orderedSelection.contains { !m.isDirectory($0) } }) {
            m.dialog = .openWith(m.orderedSelection.filter { !m.isDirectory($0) }) })
        fileMenu.addItem(item("Properties…", "i") { m.dialog = .properties(m.orderedSelection.isEmpty ? [m.currentFolder] : m.orderedSelection) })
        fileMenu.addItem(item("Quick Look", "y", enabled: { !m.selection.isEmpty }) { m.quickLook() })
        fileMenu.addItem(item("Unzip", "u", [.command, .option], enabled: { m.orderedSelection.contains(where: Unzipper.canUnzip) }) {
            m.unzip(m.orderedSelection) })
        fileMenu.addItem(item("Combine into One PDF…", "", enabled: { PDFMaker.canCombine(m.orderedSelection) }) {
            m.dialog = .combinePDF(m.orderedSelection) })
        fileMenu.addItem(item("Compress into a Zip", "", enabled: { !m.selection.isEmpty }) { m.compress(m.orderedSelection) })
        fileMenu.addItem(item("Folder Color…", "", enabled: { !m.selection.isEmpty && m.orderedSelection.allSatisfy(m.isDirectory) }) {
            m.dialog = .folderColor(m.orderedSelection) })
        fileMenu.addItem(.separator())
        fileMenu.addItem(item("Add to Favorites", "d") { m.workspace == .favorites ? m.chooseFoldersToFavorite() : m.addFavorites(m.cardTargets) })
        fileMenu.addItem(item("Add Folder to Favorites…", "d", [.command, .shift]) { m.chooseFoldersToFavorite() })
        fileMenu.addItem(item("Remove from Favorites", "", enabled: { m.orderedSelection.contains(where: m.isFavorite) }) {
            m.removeFavorites(m.orderedSelection) })
        fileMenu.addItem(.separator())
        fileMenu.addItem(item("Rename…", "", enabled: { !m.selection.isEmpty && m.workspace == .browse }) {
            let sel = m.orderedSelection
            if sel.count > 1 { m.dialog = .renameSeries(sel) } else if let u = sel.first { m.dialog = .rename(u) } })
        fileMenu.addItem(item("Move to Trash", "\u{8}", enabled: { !m.selection.isEmpty && m.workspace == .browse }) {
            m.trash(m.orderedSelection) })
        fileMenu.addItem(.separator())
        fileMenu.addItem(item("Reveal in Finder", "r", [.command, .shift]) { m.revealInFinder(m.orderedSelection) })
        fileMenu.addItem(item("Copy Path", "c", [.command, .option]) { m.copyPaths(m.orderedSelection) })
        fileMenu.addItem(.separator())
        fileMenu.addItem(item("Close Tab", "w") { [weak self] in
            if h.tabs.count > 1, m.workspace == .browse { h.closeTab(h.activeTab) } else { self?.window.performClose(nil) } })
        let fileItem = NSMenuItem(); fileItem.submenu = fileMenu; main.addItem(fileItem)

        // Edit
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(NSMenuItem(title: "Undo", action: Selector(("undo:")), keyEquivalent: "z"))
        editMenu.addItem(item("Undo Move or Trash", "z", [.command, .option], enabled: { h.undoStep != nil }) { h.undoLast() })
        editMenu.addItem(.separator())
        editMenu.addItem(NSMenuItem(title: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x"))
        editMenu.addItem(NSMenuItem(title: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c"))
        editMenu.addItem(NSMenuItem(title: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v"))
        editMenu.addItem(item("Move Copied Items Here", "v", [.command, .option], enabled: { m.workspace == .browse && !m.isSearchActive }) {
            m.moveClipboardHere() })
        editMenu.addItem(NSMenuItem(title: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a"))
        editMenu.addItem(.separator())
        editMenu.addItem(item("Find", "f") { h.focusSearchToken += 1 })
        let editItem = NSMenuItem(); editItem.submenu = editMenu; main.addItem(editItem)

        // View
        let viewMenu = NSMenu(title: "View")
        viewMenu.addItem(item("as List", "1", checked: { m.viewMode == .list }) { m.setView(.list) })
        viewMenu.addItem(item("as Icons", "2", checked: { m.viewMode == .icons }) { m.setView(.icons) })
        viewMenu.addItem(.separator())
        let sortMenu = NSMenu(title: "Sort By")
        for k in SortKey.allCases {
            sortMenu.addItem(item(k.title, "", checked: { m.settings.sortKey == k }) {
                m.settings.sortKey = k; m.settings.ascending = k.naturalAscending; m.recompute() })
        }
        sortMenu.addItem(.separator())
        sortMenu.addItem(item("Reverse Order", "", checked: { !m.settings.ascending }) { m.settings.ascending.toggle(); m.recompute() })
        sortMenu.addItem(item("Folders on Top", "", checked: { m.settings.foldersFirst }) { m.settings.foldersFirst.toggle(); m.recompute() })
        let sortItem = NSMenuItem(title: "Sort By", action: nil, keyEquivalent: ""); sortItem.submenu = sortMenu
        viewMenu.addItem(sortItem)
        let groupMenu = NSMenu(title: "Group By")
        for g in GroupMode.allCases {
            groupMenu.addItem(item(g.title, "", checked: { m.settings.groupMode == g }) { m.setGroup(g) })
        }
        let groupItem = NSMenuItem(title: "Group By", action: nil, keyEquivalent: ""); groupItem.submenu = groupMenu
        viewMenu.addItem(groupItem)
        viewMenu.addItem(.separator())
        viewMenu.addItem(item("Bigger Icons", "+") { m.iconBigger(16) })
        viewMenu.addItem(item("Smaller Icons", "-") { m.iconBigger(-16) })
        viewMenu.addItem(item("Show Hidden Files", ".", [.command, .shift], checked: { m.settings.showHidden }) {
            m.setShowHidden(!m.settings.showHidden) })
        viewMenu.addItem(.separator())
        let themeMenu = NSMenu(title: "Appearance")
        themeMenu.addItem(item("Nour Standard", "", checked: { m.settings.theme == .standard }) { h.setTheme(.standard) })
        themeMenu.addItem(item("Photoshop Style", "", checked: { m.settings.theme == .photoshop }) { h.setTheme(.photoshop) })
        let themeItem = NSMenuItem(title: "Appearance", action: nil, keyEquivalent: ""); themeItem.submenu = themeMenu
        viewMenu.addItem(themeItem)
        viewMenu.addItem(.separator())
        viewMenu.addItem(item("Split View", "s", [.command, .option], checked: { h.secondPanel == .split }) { h.pickSecond(.split) })
        viewMenu.addItem(item("Detail View", "s", [.command, .option, .shift], checked: { h.secondPanel == .detail }) { h.pickSecond(.detail) })
        viewMenu.addItem(item("Fill Screen", "f", [.control, .command]) { [weak self] in self?.window.toggleFill() })
        viewMenu.addItem(item("Full Screen", "", checked: { h.fullScreen }) { [weak self] in self?.window.toggleFullScreen(nil) })
        let viewItem = NSMenuItem(); viewItem.submenu = viewMenu; main.addItem(viewItem)

        // Go
        let goMenu = NSMenu(title: "Go")
        goMenu.addItem(item("Favorites", "1", [.command, .option]) { h.setWorkspace(.favorites) })
        goMenu.addItem(item("Browse", "2", [.command, .option]) { h.setWorkspace(.browse) })
        goMenu.addItem(.separator())
        goMenu.addItem(item("Back", "[", enabled: { !m.back.isEmpty }) { m.goBack() })
        goMenu.addItem(item("Forward", "]", enabled: { !m.forward.isEmpty }) { m.goForward() })
        goMenu.addItem(item("Enclosing Folder", String(Character(UnicodeScalar(NSUpArrowFunctionKey)!))) { m.goUp() })
        goMenu.addItem(item("Open Selection", String(Character(UnicodeScalar(NSDownArrowFunctionKey)!)), enabled: { !m.selection.isEmpty }) {
            m.openSelection() })
        goMenu.addItem(.separator())
        for place in Locations.places() {
            var key = "", mods: NSEvent.ModifierFlags = [.command, .shift]
            switch place.title {
            case "Home": key = "h"
            case "Desktop": key = "d"; mods = [.command, .option]
            case "Documents": key = "o"
            case "Downloads": key = "l"; mods = [.command, .option]
            default: break
            }
            goMenu.addItem(item(place.title, key, mods) { m.go(to: place.url) })
        }
        let goItem = NSMenuItem(); goItem.submenu = goMenu; main.addItem(goItem)

        // Window
        let winMenu = NSMenu(title: "Window")
        winMenu.addItem(NSMenuItem(title: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m"))
        winMenu.addItem(NSMenuItem(title: "Zoom", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: ""))
        winMenu.addItem(.separator())
        winMenu.addItem(item("Show Next Tab", "\t", [.control], enabled: { h.tabs.count > 1 }) { h.showNextTab(1) })
        winMenu.addItem(item("Show Previous Tab", "\t", [.control, .shift], enabled: { h.tabs.count > 1 }) { h.showNextTab(-1) })
        let winItem = NSMenuItem(); winItem.submenu = winMenu; main.addItem(winItem)
        NSApp.windowsMenu = winMenu

        // Help
        let helpMenu = NSMenu(title: "Help")
        helpMenu.addItem(item("Welcome to Nour Files…", "") { m.dialog = .welcome })
        helpMenu.addItem(item("Full Disk Access…", "") { m.openPrivacySettings() })
        let helpItem = NSMenuItem(); helpItem.submenu = helpMenu; main.addItem(helpItem)

        NSApp.mainMenu = main
    }
}

final class MenuHandler: NSObject, NSMenuItemValidation {
    let action: () -> Void
    let enabled: (() -> Bool)?
    let checked: (() -> Bool)?
    init(action: @escaping () -> Void, enabled: (() -> Bool)?, checked: (() -> Bool)?) {
        self.action = action
        self.enabled = enabled
        self.checked = checked
    }
    @objc func run(_ sender: Any?) { action() }
    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if let checked { item.state = checked() ? .on : .off }
        return enabled?() ?? true
    }
}

