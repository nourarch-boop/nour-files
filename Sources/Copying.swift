import SwiftUI
import AppKit

// MARK: - Copying with a progress window
//
// Every copy (paste, drag with ⌥, drag to another drive) runs here, file by file, so the window can show a true
// percentage of the bytes, the speed and the time left. It goes away by itself when the copy is finished; it stays only
// if something could not be copied. Stop removes the half-copied item and keeps the ones already complete.

final class CopyJob: ObservableObject, Identifiable {
    enum Phase { case counting, copying, done, stopped, problem }
    let id = UUID()
    let dest: URL
    let sources: [URL]
    @Published var phase = Phase.counting
    @Published var bytes: Int64 = 0
    @Published var total: Int64 = 0
    @Published var files = 0
    @Published var allFiles = 0
    @Published var current = ""
    @Published var speed: Double = 0          // bytes a second, smoothed
    @Published var problem = ""

    // the worker's side
    private(set) var stop = false             // set on the main thread, read by the worker
    private var doneBytes: Int64 = 0, fileBytes: Int64 = 0, doneFiles = 0
    private var name = ""
    private var lastReport = Date.distantPast
    private var mark = (Date(), Int64(0)), smooth = 0.0
    private static let slow = UInt32(ProcessInfo.processInfo.environment["NF_SLOWCOPY"] ?? "") ?? 0       // tests: µs per step

    struct Result { var copied: [URL] = []; var failed: [String] = []; var stopped = false }

    init(_ sources: [URL], to dest: URL) { self.sources = sources; self.dest = dest }

    var fraction: Double {
        if phase == .done { return 1 }
        if phase == .counting { return 0 }
        if total > 0 { return min(1, Double(bytes) / Double(total)) }
        return allFiles > 0 ? Double(files) / Double(allFiles) : 0
    }
    /// 100% is only said when it is really finished.
    var percent: Int { phase == .done ? 100 : min(99, Int(fraction * 100)) }

    func cancel() { stop = true }

    /// On a background thread.
    func run() -> Result {
        let awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated], reason: "Copying files")
        defer { ProcessInfo.processInfo.endActivity(awake) }
        var r = Result()
        var sum: Int64 = 0, count = 0
        for s in sources { Self.walk(s) { _, info, st in if info != FTS_D && info != FTS_DP { count += 1; if info == FTS_F { sum += Int64(st.st_size) } }; return !self.stop } }
        DispatchQueue.main.async { self.total = sum; self.allFiles = count; self.phase = .copying }

        // another drive that is too small: say so before starting
        if let s = sources.first, !AppModel.sameVolume(s, dest),
           let v = try? dest.resourceValues(forKeys: [.volumeAvailableCapacityKey, .volumeAvailableCapacityForImportantUsageKey]) {
            let free = max(Int64(v.volumeAvailableCapacity ?? 0), v.volumeAvailableCapacityForImportantUsage ?? 0)
            if free > 0 && sum > free {
                r.failed = ["Not enough room: \(Fmt.size(sum)) to copy, \(Fmt.size(free)) free on that drive"]
                return r
            }
        }
        mark = (Date(), 0)
        for s in sources {
            if stop { break }
            if (dest.path + "/").hasPrefix(s.standardizedFileURL.path + "/") { r.failed.append("“\(s.lastPathComponent)” can't go inside itself"); continue }
            let target = AppModel.uniqueURL(in: dest, name: s.lastPathComponent)
            let before = r.failed.count
            copy(s, target, &r.failed)
            if stop { try? FileManager.default.removeItem(at: target); break }        // only our own, half-made copy
            if r.failed.count == before || FileManager.default.fileExists(atPath: target.path) { r.copied.append(target) }
        }
        r.stopped = stop
        return r
    }

    private func copy(_ source: URL, _ target: URL, _ failed: inout [String]) {
        let state = copyfile_state_alloc()
        defer { copyfile_state_free(state) }
        let callback: copyfile_callback_t = { what, stage, state, _, _, ctx in
            guard let ctx else { return 0 }
            let job = Unmanaged<CopyJob>.fromOpaque(ctx).takeUnretainedValue()
            if job.stop { return 2 }                                  // COPYFILE_QUIT
            if what == 4, stage == 4 {                                // COPYFILE_COPY_DATA, COPYFILE_PROGRESS
                var n: off_t = 0
                copyfile_state_get(state, 8, &n)                      // COPYFILE_STATE_COPIED
                job.fileBytes = Int64(n)
                if CopyJob.slow > 0 { usleep(CopyJob.slow) }
                job.tell()
            }
            return 0
        }
        copyfile_state_set(state, 6, unsafeBitCast(callback, to: UnsafeRawPointer.self))
        copyfile_state_set(state, 7, UnsafeRawPointer(Unmanaged.passUnretained(self).toOpaque()))
        let everything: copyfile_flags_t = 1 | 2 | 4 | 8              // ACL, STAT, XATTR, DATA
        let flags = everything | (1 << 17) | (1 << 18) | (Self.slow > 0 ? 0 : 1 << 24)    // never overwrite, copy links as links, clone when possible

        var problems: [String] = []
        let root = source.path
        Self.walk(source) { path, info, st in
            if self.stop { return false }
            let to = target.path + path.dropFirst(root.count)
            func fail() { problems.append("“\((path as NSString).lastPathComponent)”: \(String(cString: strerror(errno)))") }
            switch info {
            case FTS_D:
                if mkdir(to, 0o700) != 0 { fail() }
            case FTS_DP:
                copyfile(path, to, nil, 1 | 2 | 4)                    // dates, permissions, tags: last, so they stay
            case FTS_F, FTS_SL, FTS_SLNONE:
                self.name = (path as NSString).lastPathComponent
                self.fileBytes = 0
                self.tell()
                if copyfile(path, to, state, flags) != 0 {
                    if self.stop { return false }
                    fail()
                    unlink(to)
                }
                if info == FTS_F { self.doneBytes += Int64(st.st_size) }
                self.fileBytes = 0
                self.doneFiles += 1
                self.tell()
            case FTS_DNR, FTS_ERR, FTS_NS:
                fail()
            default: break                                            // sockets and the like are not files
            }
            return true
        }
        failed += problems
    }

    private func tell() {
        let now = Date()
        guard now.timeIntervalSince(lastReport) > 0.08 else { return }
        lastReport = now
        let b = doneBytes + fileBytes, f = doneFiles, n = name
        let dt = now.timeIntervalSince(mark.0)
        if dt > 0.5 {
            let v = Double(b - mark.1) / dt
            smooth = smooth == 0 ? v : smooth * 0.7 + v * 0.3
            mark = (now, b)
        }
        let v = smooth
        DispatchQueue.main.async { self.bytes = b; self.files = f; self.current = n; self.speed = v }
    }

    private static func walk(_ top: URL, _ each: (String, Int32, stat) -> Bool) {
        let roots = [strdup(top.path), nil]
        defer { free(roots[0]) }
        guard let fts = fts_open(roots, FTS_PHYSICAL | FTS_NOCHDIR, nil) else { return }
        defer { fts_close(fts) }
        while let p = fts_read(fts) {
            let info = Int32(p.pointee.fts_info)
            if info == FTS_DNR || info == FTS_ERR || info == FTS_NS { errno = p.pointee.fts_errno }
            if !each(String(cString: p.pointee.fts_path), info, p.pointee.fts_statp?.pointee ?? stat()) { return }
        }
    }
}

extension AppModel {
    /// Copies with the progress window; `finish` gets the result on the main thread.
    func startCopy(_ sources: [URL], to dest: URL, finish: @escaping (CopyJob.Result) -> Void) {
        let main = host ?? self
        let job = CopyJob(sources, to: dest)
        let began = Date()
        main.copies.append(job)
        DispatchQueue.global(qos: .userInitiated).async {
            let r = job.run()
            DispatchQueue.main.async {
                finish(r)
                if r.stopped { job.phase = .stopped }
                else if let first = r.failed.first {
                    job.problem = (r.failed.count > 1 ? "\(r.failed.count) could not be copied. " : "") + first
                    job.phase = .problem
                    return                                            // stays until it is closed
                } else { job.phase = .done }
                // a very quick copy still shows for a moment, so you see that it happened
                let wait = max(0.7, 1.2 - Date().timeIntervalSince(began))
                DispatchQueue.main.asyncAfter(deadline: .now() + wait) { main.closeCopy(job) }
            }
        }
    }

    func closeCopy(_ job: CopyJob) { withAnimation(.easeIn(duration: 0.25)) { copies.removeAll { $0.id == job.id } } }

    var stillCopying: Bool { copies.contains { $0.phase == .counting || $0.phase == .copying } }
}

// MARK: - The window (you can go on working around it; drag it aside)

struct CopyLayer: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        if !m.copies.isEmpty {
            VStack(spacing: 10) { ForEach(m.copies) { CopyCard(job: $0).transition(.opacity) } }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

struct CopyCard: View {
    @EnvironmentObject var m: AppModel
    @ObservedObject var job: CopyJob
    @State private var offset: CGSize = .zero
    @State private var dragStart: CGSize?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .center) {
                VStack(alignment: .leading, spacing: 5) {
                    SectionLabel(text: "Nour Files  /  Copy", eyebrow: true)
                    Text(title).font(NFont.headline(21)).foregroundStyle(m.p.text).lineLimit(1).truncationMode(.middle)
                    Text("to \(Fmt.shortPath(job.dest))").font(NFont.ui(12)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.middle)
                }
                Spacer(minLength: 14)
                if job.phase != .problem {
                    Text("\(job.percent)%").font(NFont.ui(34, .semibold)).monospacedDigit().foregroundStyle(m.p.text).fixedSize()
                }
            }
            if job.phase == .problem {
                Text(job.problem).font(NFont.ui(12.5)).foregroundStyle(m.p.danger).fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled).padding(.top, 14)
            } else {
                GeometryReader { g in
                    Capsule().fill(m.p.inset)
                    Capsule().fill(LinearGradient(colors: [m.p.accentLight, m.p.accent], startPoint: .top, endPoint: .bottom))
                        .frame(width: max(10, g.size.width * job.fraction))
                        .animation(.linear(duration: 0.12), value: job.fraction)
                }
                .frame(height: 10).padding(.top, 14)
                HStack {
                    Text(left).lineLimit(1)
                    Spacer(minLength: 10)
                    Text(right).lineLimit(1).fixedSize()
                }
                .font(NFont.ui(12)).monospacedDigit().foregroundStyle(m.p.text).padding(.top, 9)
            }
            HStack(spacing: 10) {
                Text(job.phase == .problem ? "Everything else was copied." : job.phase == .copying ? job.current : " ")
                    .font(NFont.ui(11.5)).foregroundStyle(m.p.muted).lineLimit(1).truncationMode(.middle)
                    .opacity(job.phase == .problem && job.files == 0 ? 0 : 1)
                Spacer(minLength: 10)
                if job.phase == .problem {
                    QuietButton(title: "Close", inset: true, compact: true) { m.closeCopy(job) }
                } else {
                    QuietButton(title: "Stop", inset: true, compact: true, enabled: job.phase == .copying || job.phase == .counting) { job.cancel() }
                }
            }
            .padding(.top, 8)
        }
        .padding(.horizontal, 22).padding(.vertical, 18)
        .frame(width: 460)
        .background(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).fill(m.p.surface))
        .overlay(RoundedRectangle(cornerRadius: m.p.r(20), style: .continuous).strokeBorder(m.p.border, lineWidth: 1))
        .shadow(color: .black.opacity(m.p.dark ? 0.5 : 0.16), radius: 24, y: 10)
        .offset(offset)
        .gesture(DragGesture()
            .onChanged { v in
                if dragStart == nil { dragStart = offset }
                offset = CGSize(width: (dragStart?.width ?? 0) + v.translation.width, height: (dragStart?.height ?? 0) + v.translation.height)
            }
            .onEnded { _ in dragStart = nil })
    }

    private var title: String {
        let what = job.sources.count == 1 ? "“\(job.sources[0].lastPathComponent)”" : "\(job.sources.count) items"
        switch job.phase {
        case .done: return "Copied \(what)"
        case .stopped: return "Stopped"
        case .problem: return "Not everything was copied"
        default: return "Copying \(what)"
        }
    }

    private var left: String {
        if job.phase == .counting { return "Counting…" }
        if job.phase == .done { return "\(Fmt.size(job.total))  ·  \(PropModel.n(job.allFiles, "file"))" }
        return "\(Fmt.size(job.bytes)) of \(Fmt.size(job.total))" + (job.allFiles > 1 ? "  ·  file \(PropModel.num(min(job.files + 1, job.allFiles))) of \(PropModel.num(job.allFiles))" : "")
    }

    private var right: String {
        if job.phase == .done { return "Finished" }
        guard job.phase == .copying, job.speed > 0 else { return "" }
        let s = Double(job.total - job.bytes) / job.speed
        let time = s < 60 ? "\(max(1, Int(s.rounded()))) s left" : s < 3600 ? "\(Int((s / 60).rounded())) min left" : String(format: "%.1f h left", s / 3600)
        return "\(Fmt.size(Int64(job.speed)))/s  ·  \(time)"
    }
}
