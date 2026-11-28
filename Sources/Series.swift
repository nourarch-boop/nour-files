import Foundation

// MARK: - Rename in a series ("Lobby 1.jpg", "Lobby 2.jpg" … in the order of the list)

extension AppModel {
    /// The new name for each item: one name + a number, each keeping its own type (.jpg, .pdf…).
    func seriesPlan(_ urls: [URL], base raw: String, start: Int, pad: Bool) -> [(from: URL, to: URL)] {
        let base = Self.sanitize(raw)
        guard !base.isEmpty, !urls.isEmpty else { return [] }
        let digits = String(start + urls.count - 1).count
        return urls.enumerated().map { i, u in
            let n = start + i
            let number = pad ? String(repeating: "0", count: max(0, digits - String(n).count)) + String(n) : String(n)
            let ext = isDirectory(u) ? "" : u.pathExtension
            let name = ext.isEmpty ? "\(base) \(number)" : "\(base) \(number).\(ext)"
            return (u, u.deletingLastPathComponent().appendingPathComponent(name))
        }
    }

    /// A name already used by a file that is NOT being renamed (it would be overwritten), if any.
    func seriesClash(_ plan: [(from: URL, to: URL)]) -> String? {
        let moving = Set(plan.map { $0.from.standardizedFileURL.path.lowercased() })
        let targets = plan.map { $0.to.standardizedFileURL.path.lowercased() }
        if Set(targets).count != targets.count { return plan.first?.to.lastPathComponent }
        return plan.first { p in
            FileManager.default.fileExists(atPath: p.to.path) && !moving.contains(p.to.standardizedFileURL.path.lowercased())
        }?.to.lastPathComponent
    }

    /// A good starting name: what the selected names share ("IMG_2034", "IMG_2051" → "IMG"), else the folder's name.
    func suggestedSeriesName(_ urls: [URL]) -> String {
        let stems = urls.map { isDirectory($0) ? $0.lastPathComponent : $0.deletingPathExtension().lastPathComponent }
        guard var prefix = stems.first else { return "Series" }
        for s in stems.dropFirst() {
            while !prefix.isEmpty && !s.lowercased().hasPrefix(prefix.lowercased()) { prefix.removeLast() }
        }
        let trimmed = prefix.trimmingCharacters(in: CharacterSet.decimalDigits.union(CharacterSet(charactersIn: " _-.(#")))
        if trimmed.count >= 2 { return trimmed }
        let folder = urls[0].deletingLastPathComponent().lastPathComponent
        return folder.isEmpty ? "Series" : folder
    }

    /// Renames the items in one go, numbered in the given order. Undo puts every old name back.
    func renameSeries(_ urls: [URL], base: String, start: Int, pad: Bool) {
        let plan = seriesPlan(urls, base: base, start: start, pad: pad)
        guard plan.count == urls.count, !plan.isEmpty else { status = "Type a name for the series"; return }
        if let clash = seriesClash(plan) { status = "“\(clash)” already exists in this folder · choose another name"; return }
        let changes = plan.filter { $0.from.standardizedFileURL.path != $0.to.standardizedFileURL.path }
        guard !changes.isEmpty else { status = "The names are already like that"; return }
        let result = moveTwoPhase(changes)
        if !result.done.isEmpty {
            undoStep = UndoStep(label: "Undo rename", pairs: result.done, twoPhase: true)
        }
        let first = plan.first!.to.lastPathComponent, last = plan.last!.to.lastPathComponent
        status = result.failed.isEmpty
            ? "Renamed \(plan.count) items: “\(first)” … “\(last)”"
            : "Renamed \(result.done.count) of \(changes.count) · \(result.failed.count) could not be renamed: \(result.failed[0])"
        pendingSelect = plan.map(\.to)
        load()
    }

    /// Moves several items to new names at once. Each first goes to a hidden temporary name, so names can be
    /// swapped or shifted (1→2, 2→3…) without one file overwriting another. Favorites and colours follow.
    func moveTwoPhase(_ plan: [(from: URL, to: URL)]) -> (done: [(from: URL, to: URL)], failed: [String]) {
        let fm = FileManager.default
        var staged: [(temp: URL, from: URL, to: URL)] = []
        var failed: [String] = []
        for p in plan {
            let temp = p.from.deletingLastPathComponent()
                .appendingPathComponent(".nour-rename-\(UUID().uuidString.prefix(8))-\(p.from.lastPathComponent)")
            do {
                try fm.moveItem(at: p.from, to: temp)
                followMove(p.from, temp)
                staged.append((temp, p.from, p.to))
            } catch {
                failed.append("\(p.from.lastPathComponent): \(error.localizedDescription)")
            }
        }
        var done: [(from: URL, to: URL)] = []
        for s in staged {
            do {
                try fm.moveItem(at: s.temp, to: s.to)
                followMove(s.temp, s.to)
                done.append((s.from, s.to))
            } catch {
                if (try? fm.moveItem(at: s.temp, to: s.from)) != nil { followMove(s.temp, s.from) }
                failed.append("\(s.from.lastPathComponent): \(error.localizedDescription)")
            }
        }
        return (done, failed)
    }
}
