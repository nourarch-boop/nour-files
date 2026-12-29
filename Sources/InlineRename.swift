import SwiftUI
import AppKit

// MARK: - Click, wait, click again: rename in place
//
// As in Finder: a second, separate click on the name of the item that is already selected turns the name into a text
// field. A quick double-click still opens. Return or a click elsewhere keeps the new name, Esc keeps the old one.

extension AppModel {
    /// A click on the name itself. `click` has the usual job; this only adds the slow second click.
    func clickName(_ url: URL) {
        let again = selection == [url] && workspace == .browse && renaming == nil && dialog == nil
            && NSEvent.modifierFlags.isDisjoint(with: [.command, .shift, .option, .control])
            && (NSApp.currentEvent?.clickCount ?? 1) == 1
            && Date().timeIntervalSince((host ?? self).cameHere) > 0.4        // not the click that only brings you to this side
        click(url)
        guard again else { return }
        let w = DispatchWorkItem { [weak self] in
            guard let self, self.selection == [url], self.dialog == nil, self.dragging.isEmpty else { return }
            self.renaming = url
        }
        renameWork = w
        DispatchQueue.main.asyncAfter(deadline: .now() + NSEvent.doubleClickInterval, execute: w)
    }

    func cancelRenameClick() { renameWork?.cancel(); renameWork = nil }
}

/// Takes the keyboard as soon as it is really in the window, with the name (not its extension) ready to type over.
final class NameField: NSTextField {
    var stem = 0
    private var taken = false
    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        guard window != nil, !taken else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self, let w = self.window, !self.taken else { return }
            self.taken = true
            w.makeFirstResponder(self)
            self.currentEditor()?.selectedRange = NSRange(location: 0, length: self.stem)
        }
    }
}

struct RenameField: NSViewRepresentable {
    let url: URL
    let size: CGFloat
    let centered: Bool
    let model: AppModel

    func makeCoordinator() -> Ender { Ender(url: url, model: model) }

    final class Ender: NSObject, NSTextFieldDelegate {
        let url: URL
        weak var model: AppModel?
        private var over = false
        init(url: URL, model: AppModel) { self.url = url; self.model = model }

        func end(_ name: String?) {
            guard !over else { return }
            over = true
            let url = url, model = model
            DispatchQueue.main.async {
                if model?.renaming == url { model?.renaming = nil }
                if let name { model?.rename(url, to: name) }
            }
        }
        func control(_ control: NSControl, textView: NSTextView, doCommandBy s: Selector) -> Bool {
            if s == #selector(NSResponder.cancelOperation(_:)) { end(nil); control.window?.makeFirstResponder(nil); return true }
            if s == #selector(NSResponder.insertNewline(_:)) { end(control.stringValue); control.window?.makeFirstResponder(nil); return true }
            return false
        }
        func controlTextDidEndEditing(_ n: Notification) { end((n.object as? NSTextField)?.stringValue) }
    }

    func makeNSView(context: Context) -> NSTextField {
        let f = NameField(string: url.lastPathComponent)
        f.font = .systemFont(ofSize: size, weight: .medium)
        f.isBordered = false
        f.drawsBackground = false
        f.focusRingType = .none
        f.alignment = centered ? .center : .natural
        f.usesSingleLineMode = true
        f.cell?.isScrollable = true
        f.textColor = NSColor(model.p.text)
        f.delegate = context.coordinator
        f.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        let full = url.lastPathComponent as NSString, ext = full.pathExtension
        f.stem = ext.isEmpty || model.isDirectory(url) ? full.length : full.length - (ext as NSString).length - 1
        return f
    }
    func updateNSView(_ f: NSTextField, context: Context) {}
}

struct RenameBox: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    let size: CGFloat
    var centered = false
    var body: some View {
        RenameField(url: url, size: size, centered: centered, model: m)
            .frame(height: 17).padding(.horizontal, 6).frame(height: 24).frame(maxWidth: .infinity)
            .background(RoundedRectangle(cornerRadius: m.p.r(7)).fill(m.p.surface))
            .overlay(RoundedRectangle(cornerRadius: m.p.r(7)).strokeBorder(m.p.accentBorder, lineWidth: 1.4))
    }
}
