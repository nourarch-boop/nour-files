import SwiftUI
import AppKit

// MARK: - Detail View: the right panel shows what is inside the folder picked on the left
//
// The same second pane as Split View, but it follows the left side: pick a folder there and its sub folders and files
// are listed on the right, where you can open, drag, rename and go deeper as usual. The sidebar keeps opening on the left.

enum SecondPanel { case off, split, detail }

extension AppModel {
    var secondPanel: SecondPanel {
        let h = host ?? self
        return !h.sideBySide ? .off : h.detailView ? .detail : .split
    }

    /// The buttons in the top row; the one that is on turns the second panel off.
    func pickSecond(_ mode: SecondPanel) { setSecond(secondPanel == mode ? .off : mode) }

    func setSecond(_ mode: SecondPanel) {
        if let host { host.setSecond(mode); return }
        guard mode != secondPanel else { return }
        if mode == .off {
            splitView = false
            detailView = false
            paneActive = false
            pane?.selection = []
            return
        }
        if !sideBySide { openSecond() }
        detailView = mode == .detail
        detailPick = nil
        pane?.detailRoot = nil
        pane?.detailIdle = false
        if detailView {
            paneActive = false
            showPick()
        }
    }

    /// The one folder that is picked on the left.
    private var pickedFolder: URL? {
        guard selection.count == 1, let u = selection.first?.standardizedFileURL, isDirectory(u) else { return nil }
        return u
    }

    /// The selection on the left changed: wait a moment, so going through a list with the arrows stays quick.
    func followPick() {
        guard host == nil, detailView else { return }
        detailWork?.cancel()
        let w = DispatchWorkItem { [weak self] in self?.showPick() }
        detailWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.12, execute: w)
    }

    func showPick() {
        guard detailView, let pane else { return }
        guard let u = pickedFolder else {
            detailPick = nil
            pane.detailRoot = nil
            pane.selection = []
            if !pane.detailIdle { pane.detailIdle = true }
            if paneActive { paneActive = false }
            return
        }
        guard u != detailPick || pane.detailIdle else { return }
        detailPick = u
        pane.detailRoot = u
        pane.detailIdle = false
        let inside = pane.currentFolder.path == u.path || pane.currentFolder.path.hasPrefix(u.path + "/")
        if detailKeep && inside { detailKeep = false; return }      // just reopened: stay where the right side was
        detailKeep = false
        pane.go(to: u, record: false)
        pane.back = []
        pane.forward = []
    }

    /// On the right: the way from the picked folder to here.
    var detailTrail: String {
        guard let root = detailRoot else { return "" }
        let names = currentFolder.path.hasPrefix(root.path + "/") ? currentFolder.path.dropFirst(root.path.count + 1).split(separator: "/").map(String.init) : []
        return ([root.lastPathComponent] + names).joined(separator: "  ›  ")
    }
}

struct SecondPanelButtons: View {
    @EnvironmentObject var m: AppModel
    var iconsOnly = false
    var body: some View {
        HStack(spacing: 6) {
            QuietButton(title: iconsOnly ? "" : "Split View", icon: "rectangle.split.2x1", on: m.secondPanel == .split) { m.pickSecond(.split) }
                .help("Split View: a second folder of its own, next to the first (⌥⌘S)")
            QuietButton(title: iconsOnly ? "" : "Detail View", icon: "rectangle.righthalf.inset.filled", on: m.secondPanel == .detail) { m.pickSecond(.detail) }
                .help("Detail View: what is inside the folder you pick on the left (⇧⌥⌘S)")
        }
        .fixedSize()
    }
}

struct DetailHint: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(spacing: 10) {
            Image(systemName: "folder").font(.system(size: 26, weight: .light)).foregroundStyle(m.p.muted)
                .frame(width: 64, height: 64).background(Circle().fill(m.p.inset))
            Text("Detail View").font(NFont.headline(20)).foregroundStyle(m.p.text)
            Text("Pick a folder on the left to see what is inside it.").font(NFont.ui(12)).foregroundStyle(m.p.muted).multilineTextAlignment(.center)
        }
        .padding(16).frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
