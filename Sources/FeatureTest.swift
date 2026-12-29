import AppKit

/// Test aid (--feature-test): Properties, the copy window and the slow second click, with real events, on scratch folders only.
extension AppDelegate {
    func runFeatureTest() {
        let m = model!
        guard let b = m.options.dropInto?.standardizedFileURL else { return }
        let a = m.currentFolder, fm = FileManager.default
        func ok(_ c: Bool, _ t: String) { print("\(c ? "PASS" : "FAIL")  \(t)"); fflush(stdout) }
        func at(_ s: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: f) }
        func shot(_ name: String) {
            guard let dir = ProcessInfo.processInfo.environment["NF_SHOTS"], let v = window.contentView,
                  let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return }
            v.cacheDisplay(in: v.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: dir + "/\(name).png"))
        }
        func event(_ t: NSEvent.EventType, _ p: CGPoint, _ clicks: Int = 1) -> NSEvent? {
            NSEvent.mouseEvent(with: t, location: NSPoint(x: p.x, y: window.contentView!.bounds.height - p.y), modifierFlags: [],
                               timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil,
                               eventNumber: 0, clickCount: clicks, pressure: 1)
        }
        func click(_ p: CGPoint, _ clicks: Int = 1) {
            for t in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                guard let e = event(t, p, clicks) else { continue }
                if window.ignoresMouseEvents { if t == .leftMouseDown { clicked(e) }; window.sendEvent(e) } else { NSApp.postEvent(e, atStart: false) }
            }
        }
        func key(_ code: UInt16, _ chars: String) {
            guard let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                           windowNumber: window.windowNumber, context: nil, characters: chars, charactersIgnoringModifiers: chars,
                                           isARepeat: false, keyCode: code) else { return }
            if let left = keyDown(e) { window.sendEvent(left) }
        }
        var field: NSTextView? { window.firstResponder as? NSTextView }
        let wait = NSEvent.doubleClickInterval + 0.35

        /// Clicks down the list until a file is selected, and gives the place of its name.
        func findRow(_ x: CGFloat, _ y: CGFloat, _ then: @escaping (CGPoint) -> Void) {
            guard y < 700 else { ok(false, "a file in the list can be clicked"); print("FEATURE-DONE"); fflush(stdout); return }
            click(CGPoint(x: x, y: y))
            at(0.12) {
                if m.selection.count == 1, let u = m.selection.first, !m.isDirectory(u) { then(CGPoint(x: x, y: y + (m.viewMode == .icons ? CGFloat(m.settings.iconSize) * 0.82 + 14 : 0))) } else { findRow(x, y + 6, then) }
            }
        }

        func properties() {
            m.dialog = .properties([a])
            at(1.6) {
                shot("prop-folder")
                m.dialog = .properties(m.flat.map(\.url))
                at(1.6) {
                    shot("prop-many")
                    let pic = m.flat.first { $0.category == .image || $0.category == .pdf } ?? m.flat[0]
                    m.dialog = .properties([pic.url])
                    at(1.6) {
                        shot("prop-file")
                        key(53, "\u{1b}"); ok(m.dialog == nil, "Esc closes Properties")
                        // both ways of counting must agree, and nothing may be counted twice
                        let all = m.flat.map(\.url)
                        DispatchQueue.global().async {
                            var one = PropScan(), many = PropScan()
                            let flag = SearchEngine.CancelFlag()
                            PropScanner.run([a], cancel: flag) { one = $0 }
                            PropScanner.run(all, cancel: flag) { many = $0 }
                            DispatchQueue.main.async {
                                ok(one.done && one.size == many.size && one.files == many.files && one.files > 0, "folder and its items add up to the same: \(one.files) files, \(one.size) bytes")
                                menu()
                            }
                        }
                    }
                }
            }
        }
        func menu() {
            let window = window!
            let test = NSMenu()
            test.addItem(withTitle: "Move to Trash", action: nil, keyEquivalent: "")
            test.addItem(withTitle: PropertiesMenu.title(3), action: nil, keyEquivalent: "")
            NotificationCenter.default.post(name: NSMenu.didBeginTrackingNotification, object: test)
            let c = test.items[1].attributedTitle?.attribute(.foregroundColor, at: 0, effectiveRange: nil) as? NSColor
            ok(c == PropertiesMenu.red && test.items[0].attributedTitle == nil, "Properties is red in the menu, the others are not")
            guard !window.ignoresMouseEvents else { copying(); return }       // no built-in screen: no menu pops up on the other one
            m.dialog = nil
            findRow(330, 256) { p in
                var open: NSMenu?
                let watch = NotificationCenter.default.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: nil) { if open == nil { open = $0.object as? NSMenu } }
                let t = Timer(timeInterval: 0.6, repeats: false) { _ in
                    let i = open?.items.last
                    ok(i?.title == "Properties…" && (i?.attributedTitle?.attribute(.foregroundColor, at: 0, effectiveRange: nil) as? NSColor) == PropertiesMenu.red,
                       "the real right-click menu ends with a red Properties… (\(open?.items.count ?? 0) lines, last “\(i?.title ?? "-")”)")
                    if let dir = ProcessInfo.processInfo.environment["NF_SHOTS"] { try? "\(NSApp.windows.map { "\($0.windowNumber) \($0.className)" }.joined(separator: "\n"))".write(toFile: dir + "/windows.txt", atomically: true, encoding: .utf8) }
                    let end = Timer(timeInterval: 1.6, repeats: false) { _ in open?.cancelTracking() }
                    RunLoop.main.add(end, forMode: .common)
                }
                RunLoop.main.add(t, forMode: .common)
                if let e = event(.rightMouseDown, p) { window.sendEvent(e) }
                at(0.6) { NotificationCenter.default.removeObserver(watch); copying() }
            }
        }
        func copying() {
            let big = m.flat.first { $0.name == "Big" }!.url
            m.pasteboard.clearContents(); m.pasteboard.writeObjects([big as NSURL])
            m.pasteFiles(into: b)
            var seen: [Int] = [], shown = false
            let t = Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
                if let j = m.copies.first { seen.append(j.percent); if !shown, j.percent > 35 { shown = true; shot("copy") } }
            }
            func finished() {
                if !m.copies.isEmpty { at(0.1, finished); return }
                t.invalidate()
                ok(Set(seen).count > 4 && seen == seen.sorted() && seen.last == 100, "the percentage climbs to 100: \(Set(seen).count) steps")
                ok(true, "the copy window goes away by itself")
                let same = fm.contentsEqual(atPath: big.path, andPath: b.appendingPathComponent("Big").path)
                ok(same, "the copy is identical")
                let d1 = (try? fm.attributesOfItem(atPath: big.path)[.modificationDate]) as? Date, d2 = (try? fm.attributesOfItem(atPath: b.appendingPathComponent("Big").path)[.modificationDate]) as? Date
                ok(d1 != nil && d1 == d2, "dates are kept")
                stopping(big)
            }
            at(0.2, finished)
        }
        func stopping(_ big: URL) {
            m.dropFiles([big], into: b, copy: true, useDragging: false)
            at(0.5) {
                m.copies.first?.cancel()
                at(2.2) {
                    ok(m.copies.isEmpty && !fm.fileExists(atPath: b.appendingPathComponent("Big 2").path), "Stop removes the half copy")
                    ok(fm.fileExists(atPath: b.appendingPathComponent("Big").path) && fm.fileExists(atPath: big.path), "and leaves everything else")
                    problem()
                }
            }
        }
        func problem() {
            let shut = a.appendingPathComponent("shut.txt")
            try? "x".write(to: shut, atomically: true, encoding: .utf8)
            chmod(shut.path, 0)
            m.copyIn([shut], into: b)
            at(2.2) {
                ok(m.copies.first?.phase == .problem, "a file that can't be read stays on screen as a problem"); shot("copy-problem")
                if let j = m.copies.first { m.closeCopy(j) }
                chmod(shut.path, 0o600); try? fm.removeItem(at: shut)
                m.load()
                at(0.8) { rename(.list) }
            }
        }
        func rename(_ mode: ViewMode) {
            m.setView(mode)
            m.clearSelection()
            at(0.8) { findRow(mode == .list ? 330 : 380, mode == .list ? 256 : 256) { p in
                let u = m.selection.first!
                at(1.0) {
                    click(p)
                    at(0.1) { ok(m.renaming == nil, "\(mode.rawValue): nothing yet, it could be a double-click") }
                    at(wait) {
                        if m.renaming != u || field?.isEditable != true { print("  renaming \(m.renaming?.lastPathComponent ?? "-") selected \(m.selection.map(\.lastPathComponent)) at \(p) wanted \(u.lastPathComponent)") }
                        ok(m.renaming == u && field?.isEditable == true, "\(mode.rawValue): a second click after a pause opens the name")
                        ok((field?.selectedRange().length ?? 0) == (u.deletingPathExtension().lastPathComponent as NSString).length, "the name is selected without its extension")
                        shot("rename-\(mode.rawValue)")
                        field?.insertText("new \(mode.rawValue)", replacementRange: field!.selectedRange())
                        key(36, "\r")
                        at(0.8) {
                            let to = u.deletingLastPathComponent().appendingPathComponent("new \(mode.rawValue)." + u.pathExtension)
                            ok(m.renaming == nil && fm.fileExists(atPath: to.path) && !fm.fileExists(atPath: u.path), "Return keeps the new name")
                            m.selectAndShow(to)
                            escape(mode)
                        }
                    }
                }
            } }
        }
        func escape(_ mode: ViewMode) {
            m.clearSelection()
            findRow(mode == .list ? 330 : 380, mode == .list ? 256 : 256) { p in
                let u = m.selection.first!
                at(1.0) { click(p); at(wait) {
                    field?.insertText("wrong", replacementRange: field!.selectedRange())
                    key(53, "\u{1b}")
                    at(0.5) {
                        if m.renaming != nil { print("  still \(m.renaming!.lastPathComponent), first responder \(String(describing: self.window.firstResponder))") }
                        ok(m.renaming == nil && fm.fileExists(atPath: u.path), "Esc keeps the old name")
                        click(p)
                        at(0.15) {
                            m.setWorkspace(.favorites)
                            at(wait) {
                                ok(m.renaming == nil, "leaving the list first does not start a rename"); m.setWorkspace(.browse)
                                if mode == .list { at(0.5) { rename(.icons) } } else { print("FEATURE-DONE"); fflush(stdout) }
                            }
                        }
                    }
                } }
            }
        }
        at(1.5) { m.dialog = nil; at(0.5, properties) }
    }

    /// --session-test set1 | check1 | … : each step is its own start of the app; between them it quits the normal way.
    func runSessionTest(_ step: String) {
        let m = model!
        func ok(_ c: Bool, _ t: String) { print("\(c ? "PASS" : "FAIL")  \(t)"); fflush(stdout) }
        func at(_ s: Double, _ f: @escaping () -> Void) { DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: f) }
        func quit() { at(0.4) { NSApp.terminate(nil) } }
        guard let root = ProcessInfo.processInfo.environment["NF_ROOT"].map({ URL(fileURLWithPath: $0).standardizedFileURL }) else { return }
        let a = root.appendingPathComponent("Tower A"), big = a.appendingPathComponent("Big"), right = root.appendingPathComponent("Right")
        func name(_ s: Set<URL>) -> [String] { s.map(\.lastPathComponent).sorted() }
        at(1.2) {
            m.dialog = nil
            switch step {
            case "set1":
                m.go(to: root); m.newTab(at: a); m.go(to: big); m.toggleSplit(); m.pane!.go(to: a)
                at(1) {
                    m.selection = Set(m.flat.filter { $0.name == "clip2.mp4" || $0.name == "clip3.mp4" }.map(\.url))
                    let p = m.pane!
                    p.selection = Set(p.flat.filter { $0.name == "note1.txt" }.map(\.url)); p.settings.listSize = 40
                    var l = ListLayout(m.settings, width: 700, searching: false)
                    let was = l
                    l = l.moved(.kind, by: 60)
                    ok(l.kind == was.kind - 60 && l.name == was.name + 60 && l.date == was.date, "dragging the line before Kind gives the room to Name")
                    l = was.moved(.date, by: 30)
                    ok(l.kind == was.kind + 30 && l.date == was.date - 30 && l.name == was.name, "the line between Kind and Date moves only those two")
                    l = was.moved(.kind, by: -5000)
                    ok(l.name >= 109 && l.showKind && l.moved(.size, by: 5000).size == 48, "no column can be dragged away")
                    ok(!ListLayout(m.settings, width: 420, searching: false).showKind, "a narrow panel leaves out the kind")
                    l = ListLayout(m.settings, width: 520, searching: false)
                    let after = l.moved(.date, by: 80)
                    ok(!l.showKind && !after.showKind && after.name == l.name + 80, "narrowing the date gives Name the room; the kind does not come in")
                    p.settings.colDate = 99
                    m.paneActive = true
                    quit()
                }
            case "check1":
                let p = m.pane
                ok(m.tabs.count == 2 && m.currentFolder.path == big.path && m.workspace == .browse, "reopened: the same tabs and folder")
                ok(m.splitView && p?.currentFolder.path == a.path && m.active === p, "Split View, the right folder, and the right side in use")
                ok(name(m.selection) == ["clip2.mp4", "clip3.mp4"] && name(p?.selection ?? []) == ["note1.txt"], "the selection on both sides")
                ok(p?.settings.listSize == 40 && m.settings.listSize != 40 && p?.settings.colDate == 99 && m.settings.colDate == 148, "each side keeps its own size")
                p?.goBack(); m.goBack()
                ok(m.currentFolder.path == a.path && p?.currentFolder.path != a.path, "Back still knows the way on both sides")
                m.toggleSplit(); m.searchText = "clip"
                at(1) { quit() }
            case "check2":
                ok(m.searchText == "clip" && m.isSearchActive && !m.splitView && m.flat.count == 8, "a search is still there; Split View stays off")
                m.clearSearch(); m.addFavorites([a, right]); m.setWorkspace(.favorites); m.selection = [right]
                quit()
            case "check3":
                ok(m.workspace == .favorites && name(m.selection) == ["Right"], "the Favorites page opens again with its selection")
                m.go(to: root); m.setSecond(.detail)
                ok(m.sideBySide && m.pane!.detailIdle, "Detail View waits for a folder to be picked")
                m.useSide(right: true); ok(!m.paneActive, "…and the empty right side cannot be used")
                at(0.6) { m.selection = [a] }
                at(1.4) {
                    let p = m.pane!
                    ok(!p.detailIdle && p.currentFolder.path == a.path && p.flat.count == 2 && m.currentFolder.path == root.path, "a picked folder shows its sub folders and files on the right")
                    ok(!p.canGoUp && p.back.isEmpty, "…and Up stops at the picked folder")
                    m.selection = [right]
                    at(0.6) {
                        ok(p.currentFolder.path == right.path && m.active === m, "picking another folder follows, the left side stays in use")
                        m.selection = [root.appendingPathComponent("plain.txt")]
                        at(0.4) {
                            ok(p.detailIdle, "a picked file: the hint shows")
                            m.selection = Set(m.flat.filter { $0.name == "Tower A" }.map(\.url))
                            at(0.6) {
                                m.paneActive = true; p.go(to: big)
                                ok(p.canGoUp && p.back.map(\.path) == [a.path] && p.detailTrail == "Tower A  ›  Big", "going deeper on the right, with Back")
                                let shot = ProcessInfo.processInfo.environment["NF_SHOT"]
                                at(0.9) { if let shot { self.detailShot(shot) }; quit() }
                            }
                        }
                    }
                }
            case "check4":
                ok(m.secondPanel == .detail && m.pane?.currentFolder.path == big.path && name(m.selection) == ["Tower A"], "Detail View is still there after reopening, on the same folders")
                m.openOnRight(right)
                ok(m.secondPanel == .split && m.pane?.currentFolder.path == right.path, "Open on the Right Side goes to Split View")
                m.selection = []; m.selection = [a]
                ok(m.pane?.currentFolder.path == right.path, "in Split View the right side is on its own")
                m.go(to: big); m.pane!.go(to: a)
                quit()
            default:
                ok(m.currentFolder.path == root.path && m.splitView && m.pane?.currentFolder.path == root.path, "folders gone meanwhile: the nearest ones open")
                quit()
            }
        }
    }

    private func detailShot(_ path: String) {
        guard let v = window.contentView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return }
        v.cacheDisplay(in: v.bounds, to: rep)
        try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))
    }
}
