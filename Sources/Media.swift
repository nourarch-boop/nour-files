import SwiftUI
import AVFoundation

// MARK: - Video and sound in the preview, with previous / play / next, auto-play and mute

final class MediaPlayer: ObservableObject {
    /// Kept while Nour Files is open: auto-play the next one, and mute.
    static var autoplay = false
    static var muted = false
    static var playNext = false          // set by Previous / Next while something was playing
    static weak var current: MediaPlayer?

    let player = AVPlayer()
    @Published var playing = false
    @Published var time = 0.0
    @Published var duration = 0.0
    @Published var playable: Bool?
    @Published var autoplayOn = MediaPlayer.autoplay { didSet { Self.autoplay = autoplayOn } }
    @Published var mutedOn = MediaPlayer.muted { didSet { Self.muted = mutedOn; player.isMuted = mutedOn } }
    var ended: (() -> Void)?
    private var ticker: Any?
    private var endObserver: NSObjectProtocol?
    private var closed = false

    func open(_ url: URL) {
        Self.current = self
        let asset = AVURLAsset(url: url)
        Task { @MainActor in
            let ok = (try? await asset.load(.isPlayable)) ?? false
            let d = (try? await asset.load(.duration))?.seconds ?? 0
            guard !closed else { return }
            playable = ok
            guard ok else { return }
            duration = d.isFinite ? d : 0
            let item = AVPlayerItem(asset: asset)
            player.replaceCurrentItem(with: item)
            player.isMuted = mutedOn
            ticker = player.addPeriodicTimeObserver(forInterval: CMTime(seconds: 0.25, preferredTimescale: 600), queue: .main) { [weak self] t in
                self?.time = t.seconds
            }
            endObserver = NotificationCenter.default.addObserver(forName: .AVPlayerItemDidPlayToEndTime, object: item, queue: .main) { [weak self] _ in
                guard let self else { return }
                self.playing = false
                self.ended?()
            }
            if Self.playNext || autoplayOn { play() }
            Self.playNext = false
        }
    }

    func play() {
        if duration > 0 && time >= duration - 0.1 { player.seek(to: .zero) }
        player.play()
        playing = true
    }

    func pause() { player.pause(); playing = false }
    func toggle() { playing ? pause() : play() }

    func seek(_ t: Double) {
        time = t
        player.seek(to: CMTime(seconds: t, preferredTimescale: 600), toleranceBefore: .zero, toleranceAfter: .zero)
    }

    func close() {
        closed = true
        player.pause()
        if let ticker { player.removeTimeObserver(ticker) }
        ticker = nil
        if let endObserver { NotificationCenter.default.removeObserver(endObserver) }
        player.replaceCurrentItem(with: nil)
    }
}

struct PlayerLayerView: NSViewRepresentable {
    let player: AVPlayer
    final class Box: NSView {
        let video = AVPlayerLayer()
        override init(frame: NSRect) {
            super.init(frame: frame)
            wantsLayer = true
            video.videoGravity = .resizeAspect
            layer?.addSublayer(video)
        }
        required init?(coder: NSCoder) { nil }
        override func layout() {
            super.layout()
            CATransaction.begin(); CATransaction.setDisableActions(true)
            video.frame = bounds
            CATransaction.commit()
        }
        override func hitTest(_ point: NSPoint) -> NSView? { nil }
    }
    func makeNSView(context: Context) -> Box { let b = Box(); b.video.player = player; return b }
    func updateNSView(_ v: Box, context: Context) {}
}

struct MediaPreview: View {
    @EnvironmentObject var m: AppModel
    let item: FileItem
    @StateObject private var p = MediaPlayer()

    var body: some View {
        Group {
            if p.playable == false {
                QuickLookView(url: item.url)        // a format macOS can't play here: whatever Quick Look can show
            } else {
                VStack(spacing: 0) {
                    if item.category == .audio {
                        GeometryReader { g in
                            ThumbView(url: item.url, size: max(10, min(g.size.width, g.size.height) - 24))
                                .frame(width: g.size.width, height: g.size.height)
                        }
                    } else {
                        PlayerLayerView(player: p.player).padding([.horizontal, .top], 10)
                    }
                    controls
                }
            }
        }
        .onAppear {
            p.ended = { if p.autoplayOn { step(1, play: true) } }
            p.open(item.url)
        }
        .onDisappear { p.close() }
    }

    private var controls: some View {
        let (prev, next) = m.mediaNeighbours(of: item.url)
        return HStack(spacing: 4) {
            button("backward.end.fill", "Previous video or sound", on: prev != nil) { step(-1, play: p.playing) }
            button(p.playing ? "pause.fill" : "play.fill", p.playing ? "Pause" : "Play", on: p.playable == true) { p.toggle() }
            button("forward.end.fill", "Next video or sound", on: next != nil) { step(1, play: p.playing) }
            Slider(value: Binding(get: { min(p.time, max(p.duration, 0.01)) }, set: { p.seek($0) }), in: 0...max(p.duration, 0.01))
                .controlSize(.mini).tint(m.p.accent).padding(.horizontal, 4)
            Text(Fmt.clock(p.time)).font(NFont.ui(11).monospacedDigit()).foregroundStyle(m.p.muted).fixedSize()
            button("repeat", p.autoplayOn ? "Auto-play next: on" : "Auto-play next: off", lit: p.autoplayOn) { p.autoplayOn.toggle() }
            button(p.mutedOn ? "speaker.slash.fill" : "speaker.wave.2.fill", p.mutedOn ? "Sound on" : "Mute", lit: p.mutedOn) { p.mutedOn.toggle() }
        }
        .padding(.horizontal, 10).frame(height: 40)
    }

    private func button(_ icon: String, _ help: String, on: Bool = true, lit: Bool = false, _ action: @escaping () -> Void) -> some View {
        QuietButton(title: "", icon: icon, inset: true, on: lit, compact: true, enabled: on, action: action).help(help)
    }

    private func step(_ d: Int, play: Bool) {
        let n = m.mediaNeighbours(of: item.url)
        guard let u = d > 0 ? n.next : n.previous else { return }
        MediaPlayer.playNext = play
        m.selectAndShow(u)
    }
}

extension Fmt {
    static func clock(_ t: Double) -> String {
        let s = t.isFinite ? max(0, Int(t)) : 0
        return s >= 3600 ? String(format: "%d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60) : String(format: "%d:%02d", s / 60, s % 60)
    }
}

extension AppModel {
    /// The video or sound before and after this one in the list.
    func mediaNeighbours(of url: URL) -> (previous: URL?, next: URL?) {
        guard workspace == .browse else { return (nil, nil) }
        let media = flat.filter { $0.category == .video || $0.category == .audio }.map(\.url)
        guard let i = media.firstIndex(of: url) else { return (nil, nil) }
        return (i > 0 ? media[i - 1] : nil, i + 1 < media.count ? media[i + 1] : nil)
    }

    func selectAndShow(_ u: URL) {
        selection = [u]
        anchor = u
        focusURL = u
        scroll(to: u)
    }
}
