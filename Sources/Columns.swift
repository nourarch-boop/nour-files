import SwiftUI
import AppKit

// MARK: - List columns: drag the line between two headings to resize them
//
// Name takes what is left. Each side of Split View / Detail View keeps its own widths. In a narrow panel the kind is
// left out first, then the date, so names keep their room. A double-click on a line goes back to the standard widths.

enum ListColumn: Int { case name, kind, date, size }

struct ListLayout: Equatable {
    var width: CGFloat, icon: CGFloat
    var kind: CGFloat, date: CGFloat, size: CGFloat
    static let least: [ListColumn: CGFloat] = [.name: 110, .kind: 44, .date: 60, .size: 48]

    init(_ s: Settings, width: CGFloat, searching: Bool) {
        self.width = width
        icon = max(searching ? 28 : 20, CGFloat(s.listSize))
        kind = CGFloat(s.colKind); date = CGFloat(s.colDate); size = CGFloat(s.colSize)
    }

    private func nameRoom(kind k: Bool, date d: Bool) -> CGFloat {
        width - 36 - icon - 10 - (k ? kind + 10 : 0) - (d ? date + 10 : 0) - size - 10
    }
    var showKind: Bool { nameRoom(kind: true, date: true) >= Self.least[.name]! - 0.5 }
    var showDate: Bool { nameRoom(kind: false, date: true) >= Self.least[.name]! - 0.5 }
    var name: CGFloat { nameRoom(kind: showKind, date: showDate) }
    var shown: [ListColumn] { [.name] + (showKind ? [.kind] : []) + (showDate ? [.date] : []) + [.size] }

    subscript(_ c: ListColumn) -> CGFloat {
        get { switch c { case .name: return name; case .kind: return kind; case .date: return date; case .size: return size } }
        set { switch c { case .name: break; case .kind: kind = newValue; case .date: date = newValue; case .size: size = newValue } }
    }

    /// The line on the left of `right` moved by `dx`: the column before it gets what this one gives.
    func moved(_ right: ListColumn, by dx: CGFloat) -> ListLayout {
        guard let i = shown.firstIndex(of: right), i > 0 else { return self }
        let left = shown[i - 1]
        let d = max(min(0, Self.least[left]! - self[left]), min(max(0, self[right] - Self.least[right]!), dx))
        var n = self
        n[left] = self[left] + d
        n[right] = self[right] - d
        // a column that was left out stays out: it must not come in and take the room that Name just got
        if !showDate && n.showDate { n.date += n.nameRoom(kind: false, date: true) - Self.least[.name]! + 2 }
        if !showKind && n.showKind { n.kind += n.nameRoom(kind: true, date: true) - Self.least[.name]! + 2 }
        return n
    }
}

extension AppModel {
    func setColumns(_ l: ListLayout) {
        var s = settings
        s.colKind = Double(l.kind); s.colDate = Double(l.date); s.colSize = Double(l.size)
        settings = s
    }
    func resetColumns() {
        var s = settings
        let d = Settings()
        s.colKind = d.colKind; s.colDate = d.colDate; s.colSize = d.colSize
        settings = s
    }
}

/// The line between two headings; it sits in the 10 points between them.
struct ColumnGrip: View {
    @EnvironmentObject var m: AppModel
    let layout: ListLayout
    let right: ListColumn
    @State private var start: ListLayout?
    @State private var hover = false

    var body: some View {
        Rectangle().fill(hover || start != nil ? m.p.accentBorder : m.p.border)
            .frame(width: hover || start != nil ? 2 : 1, height: 14)
            .frame(width: 10, height: 30)
            .padding(.horizontal, 2).contentShape(Rectangle()).padding(.horizontal, -2)      // a little easier to catch
            .onHover { on in
                guard on != hover else { return }
                hover = on
                if on { NSCursor.resizeLeftRight.push() } else { NSCursor.pop() }
            }
            .onDisappear { if hover { hover = false; NSCursor.pop() } }
            .gesture(DragGesture(minimumDistance: 1, coordinateSpace: .global)
                .onChanged { v in
                    let from = start ?? layout
                    start = from
                    m.setColumns(from.moved(right, by: v.translation.width))
                }
                .onEnded { _ in start = nil })
            .onTapGesture(count: 2) { m.resetColumns() }
            .help("Drag to resize · double-click for the standard widths")
    }
}
