import SwiftUI
import AppKit

// MARK: - Type to find
//
// Typing letters while the file list has the focus opens a small search box over the list and picks the
// files and folders of the place you are in (the list you see, never subfolders). Matches are ranked:
// 1. the name starts with what you typed, 2. a word in the name starts with it, 3. the name contains it,
// 4. the letters appear in that order ("tpr" → "Technical Progress Report"). The best one is selected;
// the others get a dashed ring. ↑ ↓ (or Tab) go through them, Return opens, Esc or 3 quiet seconds close the box.

extension AppModel {
    static func foldName(_ s: String) -> String {
        s.folding(options: [.caseInsensitive, .diacriticInsensitive, .widthInsensitive], locale: nil)
    }

    /// 0 = starts with, 1 = a word starts with, 2 = contains, 3 = letters in order, nil = no match.
    static func typeRank(_ rawName: String, _ query: String) -> Int? {
        let name = foldName(rawName), q = foldName(query)
        guard !q.isEmpty else { return nil }
        if name.hasPrefix(q) { return 0 }
        var from = name.startIndex
        var contains = false
        while let r = name.range(of: q, range: from..<name.endIndex) {
            contains = true
            let before = name[name.index(before: r.lowerBound)]
            if !(before.isLetter || before.isNumber) { return 1 }
            from = name.index(after: r.lowerBound)
        }
        if contains { return 2 }
        var it = q.makeIterator()
        var want = it.next()
        for ch in name where ch == want { want = it.next(); if want == nil { return 3 } }
        return nil
    }

    func typeFind(_ s: String) {
        typeText += s
        refreshTypeFind()
    }

    func typeFindBackspace() {
        guard !typeText.isEmpty else { return }
        typeText.removeLast()
        if typeText.isEmpty { typeFindClose() } else { refreshTypeFind() }
    }

    func typeFindStep(_ d: Int) {
        guard !typeMatches.isEmpty else { return }
        typeIndex = (typeIndex + d + typeMatches.count) % typeMatches.count
        selectOnly(typeMatches[typeIndex])
        restartTypeTimer()
    }

    func typeFindClose() {
        typeTimer?.invalidate()
        typeTimer = nil
        if !typeText.isEmpty { typeText = "" }
        if !typeMatches.isEmpty { typeMatches = [] }
        typeIndex = 0
    }

    private func refreshTypeFind() {
        openMenu = nil
        let ranked = currentList.enumerated().compactMap { i, u -> (Int, Int, URL)? in
            guard let r = Self.typeRank(u.lastPathComponent, typeText) else { return nil }
            return (r, i, u)
        }
        typeMatches = ranked.sorted { ($0.0, $0.1) < ($1.0, $1.1) }.map(\.2)   // best kind first, then list order
        typeIndex = 0
        if let first = typeMatches.first { selectOnly(first) }
        restartTypeTimer()
    }

    private func selectOnly(_ u: URL) {
        if selection != [u] { selection = [u] }
        anchor = u
        focusURL = u
        scroll(to: u)
    }

    private func restartTypeTimer() {
        typeTimer?.invalidate()
        typeTimer = Timer.scheduledTimer(withTimeInterval: 3.0, repeats: false) { [weak self] _ in
            self?.typeFindClose()
        }
    }
}

/// The small search box that pops up over the list while you type.
struct TypeFindBox: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "magnifyingglass").font(.system(size: 12, weight: .semibold)).foregroundStyle(m.p.muted)
            HStack(spacing: 1) {
                Text(m.typeText).font(NFont.ui(15, .semibold)).foregroundStyle(m.p.text).lineLimit(1)
                Rectangle().fill(m.p.accent).frame(width: 1.5, height: 17)
            }
            Rectangle().fill(m.p.border).frame(width: 1, height: 18)
            Text(m.typeMatches.isEmpty ? "No match here" : "\(m.typeIndex + 1) of \(m.typeMatches.count)")
                .font(NFont.ui(12, .medium).monospacedDigit()).foregroundStyle(m.typeMatches.isEmpty ? m.p.text : m.p.muted)
            if !m.typeMatches.isEmpty {
                Text("↑ ↓ next · Return opens · Esc").font(NFont.ui(11)).foregroundStyle(m.p.muted)
            }
        }
        .padding(.horizontal, 14)
        .frame(height: 38)
        .background(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(12), style: .continuous).strokeBorder(m.p.accentBorder, lineWidth: 1.2))
        .shadow(color: .black.opacity(m.p.dark ? 0.4 : 0.12), radius: 10, y: 4)
        .allowsHitTesting(false)
        .transition(.opacity.combined(with: .scale(scale: 0.96, anchor: .topTrailing)))
    }
}

/// A dashed ring on the other matches while the type-to-find box is open.
struct TypeMatchRing: View {
    @EnvironmentObject var m: AppModel
    let url: URL
    let radius: CGFloat

    var body: some View {
        if !m.typeText.isEmpty && m.typeMatches.contains(url) && !m.selection.contains(url) {
            RoundedRectangle(cornerRadius: radius, style: .continuous)
                .strokeBorder(m.p.accentBorder, style: StrokeStyle(lineWidth: 1.3, dash: [4, 3]))
                .allowsHitTesting(false)
        }
    }
}
